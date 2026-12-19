"""局域网单进程串行执行器。显式打开设备模式后才由 lifespan 启动。"""

import json
import threading
import time
from collections import deque
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from math import ceil
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from paho.mqtt import client as mqtt
from pydantic import BaseModel, ConfigDict, Field

from algorithms.dispatch import allocate
from algorithms.registry import available, frozen
from algorithms.rule_based import RuleBasedPolicy
from backend.app.mqtt import topics
from backend.app.safety import SafetyContext, SafetySupervisor
from backend.app.schemas.status import RoomId
from backend.app.services.history import prefs, record
from simulator.state import ROOM_IDS, DeviceAction, RoomObservation


def delivery_stats(samples):
    """按命令 ID 统计，重传不另算。P95 使用成功确认的最近秩。"""
    times = sorted(t for t in samples if t is not None)
    return dict(
        commands=len(samples),
        confirmed=len(times),
        success_rate=len(times) / len(samples) if samples else None,
        p95_ms=times[ceil(0.95 * len(times)) - 1] if times else None,
    )


class Command(BaseModel):
    model_config = ConfigDict(strict=True)
    room_id: RoomId
    light_level: int = Field(ge=0, le=3)
    fan_on: bool
    hold_seconds: int = Field(default=30, ge=1, le=30)


class Cycle(BaseModel):
    policy: Literal["rule_based", "cooperative", "qmix", "independent_q"]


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
        self.serial = threading.RLock()
        self.overrides = {}
        self.last_sequence = {}
        self.uncertain = {}
        self.pending_states = {}
        self.last_policy = "manual"
        self.latencies = deque(maxlen=1000)
        self.watt_hours = dict.fromkeys(ROOM_IDS, 0.0)
        self.coverage = dict.fromkeys(ROOM_IDS, 0.0)
        self.power_samples = {}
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
                self.last_sequence.clear()
                self.power_samples.clear()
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
                    if room in self.uncertain and stamp <= self.uncertain[room]:
                        return
                    a = DeviceAction.from_mapping(obj)
                    a.validate()
                    seq = obj.get("sequence", 0)
                    if type(seq) is not int:
                        return
                    if (
                        room in self.states
                        and stamp == self.states[room][0]
                        and (
                            seq <= self.last_sequence.get(room, -1)
                            or (room in self.pending_states and self.pending_states[room] != a)
                        )
                    ):
                        return
                    if room not in self.states or stamp >= self.states[room][0]:
                        self.last_sequence[room] = seq
                        self.pending_states.pop(room, None)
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
                        watts = values.get("measured_power_w")
                        if not valid or type(watts) not in (float, int) or not 0 <= watts < 1000:
                            values.pop("measured_power_w", None)
                            self.power_samples.pop(room, None)
                        else:
                            previous = self.power_samples.get(room)
                            if previous:
                                dt = (stamp - previous[0]).total_seconds()
                                if 0 < dt <= 10:
                                    self.watt_hours[room] += (watts + previous[1]) * 0.5 * dt / 3600
                                    self.coverage[room] += dt
                            self.power_samples[room] = (stamp, watts)
                        self.telemetry[room] = (stamp, obj)
        except (ValueError, KeyError, TypeError):
            return

    def metrics(self):
        with self.lock:
            return dict(
                **delivery_stats(self.latencies),
                measured_wh={
                    r: round(self.watt_hours[r], 5) if self.coverage[r] else None for r in ROOM_IDS
                },
                seconds=self.coverage.copy(),
            )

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
                        measured_power_w=sensors.get("measured_power_w"),
                        illuminance_lux=sensors["illuminance_lux"],
                        relative_humidity_pct=sensors["relative_humidity_pct"],
                        occupancy=sensors["occupancy"] == "occupied",
                        **asdict(a),
                    )
                )
            return dict(
                data_source="device",
                system_mode="manual"
                if self.last_policy == "manual" or self.held()
                else "automatic",
                policy_mode=self.last_policy,
                rooms=rooms,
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

    def held(self):
        with self.lock:
            return {r for r, end in self.overrides.items() if end > time.monotonic()}

    def cycle(self, policy):
        """只执行一次冻结推理。每个降载回执确认后再发增载。"""
        with self.serial:
            if policy in ("rule_based", "cooperative"):
                agent = RuleBasedPolicy()
            elif policy in available():
                agent = frozen(policy)
            else:
                raise HTTPException(409, "未找到冻结策略")
            preferences = prefs()
            with self.lock:
                rows = self.status()["rooms"]
                current = self.snapshot()
                held = self.held()
            obs = {}
            for row in rows:
                r = row["room_id"]
                target = (
                    preferences[r]
                    if preferences["enabled"]
                    else (300 if r == "living_room" else 200)
                )
                obs[r] = RoomObservation(
                    r,
                    row["temperature_c"],
                    row["relative_humidity_pct"],
                    row["illuminance_lux"],
                    row["occupancy"],
                    light_level=current[r].light_level,
                    fan_on=current[r].fan_on,
                    target_lux=target,
                )
            hints = {r: agent.act(o) for r, o in obs.items()}
            proposals = {r: current[r] if r in held else c.action for r, c in hints.items()}
            fan_mode = preferences.get("fan_mode", "auto")
            if fan_mode != "auto":
                for r in proposals.keys() - held:
                    proposals[r] = DeviceAction(
                        proposals[r].light_level, fan_mode == "occupied" and obs[r].occupancy
                    )
            if policy == "cooperative":
                proposals = allocate(proposals, obs, held, self.safety, 2.0)
            decisions = self.safety.evaluate(
                proposals, SafetyContext(current=current, manual_override_rooms=frozenset(held))
            )
            receipts = []
            power = self.safety.power_of
            for r in sorted(current, key=lambda k: power(proposals[k]) - power(current[k])):
                decision = decisions[r]
                if not decision.approved:
                    self.event(r, decision.reason_code, decision.message)
                    continue
                self.status()
                target = proposals[r]
                reason = "COORDINATED" if target != hints[r].action else hints[r].reason_code
                receipts.append(self._issue(Command(room_id=r, **asdict(target)), policy, reason))
            return dict(
                policy=policy,
                held=sorted(held),
                receipts=receipts,
                decisions={r: d.reason_code for r, d in decisions.items()},
            )

    def execute(self, cmd):
        return self._issue(cmd, "manual", "MANUAL_OVERRIDE")

    def _issue(self, cmd, policy, reason):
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
                    policy_version=policy,
                    mode="manual" if policy == "manual" else "automatic",
                    reason_code=reason,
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
                        self.latencies.append(None)
                        self.uncertain[room] = issued + timedelta(seconds=4)
                        self.blocked_until = time.monotonic() + 5
                        reason = "ACK_TIMEOUT" if self.ack is None else "ACK_MISMATCH"
                        self.event(room, reason, key)
                        raise HTTPException(504 if self.ack is None else 409, reason)
                    self.states[room] = (utc(), target)
                    self.pending_states[room] = target
                    if policy == "manual":
                        self.overrides[room] = time.monotonic() + cmd.hold_seconds
                    if policy != self.last_policy:
                        self.event(room, "MODE_CHANGED", policy)
                    self.last_policy = policy
                elapsed = round((time.perf_counter() - start) * 1000, 2)
                with self.lock:
                    self.latencies.append(elapsed)
                self.event(room, "EXECUTED", f"{policy} · {key} · {elapsed} ms")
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
