"""局域网单进程串行执行器。显式打开设备模式后才由 lifespan 启动。"""

import json
import threading
import time
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException
from paho.mqtt import client as mqtt
from pydantic import BaseModel, ConfigDict, Field

from backend.app.mqtt import topics
from backend.app.safety import SafetyContext, SafetySupervisor
from backend.app.schemas.status import RoomId
from backend.app.services.history import record
from simulator.state import ROOM_IDS, DeviceAction


class Command(BaseModel):
    model_config = ConfigDict(strict=True)
    room_id: RoomId
    light_level: int = Field(ge=0, le=3)
    fan_on: bool


def utc():
    return datetime.now(UTC).replace(microsecond=0)


def iso(value):
    return value.isoformat().replace("+00:00", "Z")


class Gateway:
    def __init__(self, client=None):
        self.client = client or mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.safety = SafetySupervisor()
        self.states = {}
        self.telemetry = {}
        self.pending = None
        self.pending_room = None
        self.ack = None
        self.received = threading.Event()
        self.serial = threading.Lock()
        self.lock = threading.RLock()
        self.blocked_until = 0
        self.client.on_connect = self.connect
        self.client.on_message = self.message

    def start(self, settings):
        self.client.connect_async(settings.mqtt_host, settings.mqtt_port, 30)
        self.client.loop_start()

    def stop(self):
        self.client.disconnect()
        self.client.loop_stop()

    def connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            with self.lock:
                self.states.clear()
                self.telemetry.clear()
            for r in ROOM_IDS:
                for template in (topics.ACK, topics.STATE, topics.TELEMETRY):
                    client.subscribe(topics.topic_for(template, r), qos=1)

    def message(self, client, userdata, msg):
        try:
            obj = json.loads(msg.payload)
            room = obj["room_id"]
            if room not in ROOM_IDS or obj["schema_version"] != "1.0" or msg.retain:
                return
            if obj["device_id"] != room + "_node":
                return
            stamp = datetime.fromisoformat(obj["timestamp"])
            if not -2 <= (utc() - stamp).total_seconds() <= 30:
                return
            with self.lock:
                if msg.topic == topics.topic_for(topics.ACK, room):
                    if (
                        self.pending
                        and obj["command_id"] == self.pending
                        and room == self.pending_room
                    ):
                        a = DeviceAction.from_mapping(obj["actual_state"])
                        a.validate()
                        self.ack = (obj["result"], a)
                        self.received.set()
                elif msg.topic == topics.topic_for(topics.STATE, room):
                    a = DeviceAction.from_mapping(obj)
                    a.validate()
                    if room not in self.states or stamp >= self.states[room][0]:
                        self.states[room] = (stamp, a)
                elif msg.topic == topics.topic_for(topics.TELEMETRY, room):
                    values = obj["sensors"]
                    quality = obj["quality"]
                    if not isinstance(quality, dict) or not isinstance(values, dict):
                        return
                    valid = (
                        quality.get("valid") is True
                        and quality.get("stale") is False
                        and values.get("occupancy") in ("occupied", "unoccupied")
                        and all(
                            type(values.get(k)) in (int, float) and lo <= values[k] <= hi
                            for k, lo, hi in (
                                ("temperature_c", -40, 125),
                                ("relative_humidity_pct", 0, 100),
                                ("illuminance_lux", 0, 65535),
                            )
                        )
                    )
                    if not valid:
                        obj["quality"] = {"valid": False}
                    if room not in self.telemetry or stamp >= self.telemetry[room][0]:
                        self.telemetry[room] = (stamp, obj)
        except (ValueError, KeyError, TypeError):
            return

    def snapshot(self):
        with self.lock:
            if not self.client.is_connected() or any(
                r not in self.states or (utc() - self.states[r][0]).total_seconds() > 30
                for r in ROOM_IDS
            ):
                raise HTTPException(503, "等待两个房间的新鲜状态")
            return {r: self.states[r][1] for r in ROOM_IDS}

    def status(self):
        with self.lock:
            current = self.snapshot()
            rooms = []
            for r, a in current.items():
                stamp, obj = self.telemetry.get(r, (None, None))
                if (
                    not obj
                    or (utc() - stamp).total_seconds() > 30
                    or not obj.get("quality", {}).get("valid")
                    or obj["quality"].get("stale")
                ):
                    raise HTTPException(503, "等待有效遥测")
                sensors = obj["sensors"]
                if sensors["occupancy"] not in ("occupied", "unoccupied"):
                    raise HTTPException(503, "占用状态未知")
                rooms.append(
                    dict(
                        room_id=r,
                        data_source="device",
                        last_updated=iso(stamp),
                        temperature_c=sensors["temperature_c"],
                        illuminance_lux=sensors["illuminance_lux"],
                        relative_humidity_pct=sensors["relative_humidity_pct"],
                        occupancy=sensors["occupancy"] == "occupied",
                        **asdict(a),
                    )
                )
            return dict(
                data_source="device", system_mode="manual", policy_mode="manual", rooms=rooms
            )

    def event(self, room, kind, message):
        record(kind, message, "device", room)
        self.client.publish(
            topics.SYSTEM_EVENT,
            json.dumps(
                dict(
                    schema_version="1.0",
                    room_id=room,
                    event_type=kind,
                    reason_code=kind,
                    message=message,
                    timestamp=iso(utc()),
                )
            ),
            qos=1,
        )

    def execute(self, cmd):
        with self.serial:
            if time.monotonic() < self.blocked_until:
                raise HTTPException(503, "上一条命令未确认，等待状态同步")
            room = cmd.room_id
            target = DeviceAction(cmd.light_level, cmd.fan_on)
            decision = self.safety.evaluate({room: target}, SafetyContext(current=self.snapshot()))[
                room
            ]
            if not decision.approved:
                self.event(room, decision.reason_code, decision.message)
                raise HTTPException(409, decision.message)
            issued = utc()
            key = str(uuid4())
            payload = json.dumps(
                dict(
                    schema_version="1.0",
                    command_id=key,
                    room_id=room,
                    issued_at=iso(issued),
                    expires_at=iso(issued + timedelta(seconds=4)),
                    target_state=asdict(target),
                    policy_version="manual-v1",
                    mode="manual",
                    reason_code="MANUAL_OVERRIDE",
                )
            )
            with self.lock:
                self.pending, self.pending_room = key, room
                self.ack = None
                self.received.clear()
            start = time.perf_counter()
            try:
                for _ in range(2):
                    self.client.publish(topics.topic_for(topics.CMD, room), payload, qos=1)
                    if self.received.wait(1.5):
                        break
                with self.lock:
                    if self.ack != ("executed", target):
                        self.states.pop(room, None)
                        self.blocked_until = time.monotonic() + 5
                        reason = "ACK_TIMEOUT" if self.ack is None else "ACK_MISMATCH"
                        self.event(room, reason, key)
                        raise HTTPException(504 if self.ack is None else 409, reason)
                    self.states[room] = (utc(), target)
                elapsed = round((time.perf_counter() - start) * 1000, 2)
                self.event(room, "EXECUTED", f"{key} · {elapsed} ms")
                return dict(
                    command_id=key,
                    room_id=room,
                    result="executed",
                    latency_ms=elapsed,
                    actual_state=asdict(target),
                )
            finally:
                with self.lock:
                    self.pending = None
