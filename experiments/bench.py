"""只使用隔离的进程内回环 Broker 和两个合成节点，绝不连接用户的硬件 Broker。"""

import asyncio
import json
import math
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient
from paho.mqtt import client as mqtt

from algorithms.registry import available
from backend.app.main import create_app
from backend.app.mqtt import topics
from backend.app.services import history
from backend.app.services.execution import iso, utc


class Node:
    def __init__(self, room, port):
        self.room = room
        self.ids = set()
        self.state = dict(light_level=0, fan_on=False)
        self.sequence = 0
        self.duplicates = 0
        self.drop_once = False
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_message = self.receive
        self.client.connect("127.0.0.1", port)
        self.client.loop_start()
        self.client.subscribe(topics.topic_for(topics.CMD, room), qos=1)

    def stop(self):
        self.client.disconnect()
        self.client.loop_stop()

    def publish(self, template, **payload):
        self.sequence += 1
        msg = dict(
            schema_version="1.0",
            device_id=self.room + "_node",
            room_id=self.room,
            timestamp=iso(utc()),
            sequence=self.sequence,
            **payload,
        )
        self.client.publish(
            topics.topic_for(template, self.room),
            json.dumps(msg),
            qos=1,
            retain=template == topics.STATE,
        )

    def report(self):
        self.publish(topics.STATE, **self.state)
        self.publish(
            topics.TELEMETRY,
            quality=dict(valid=True, stale=False),
            sensors=dict(
                temperature_c=29.4,
                relative_humidity_pct=60,
                illuminance_lux=25 + 120 * self.state["light_level"],
                occupancy="occupied",
            ),
        )

    def receive(self, client, userdata, msg):
        obj = json.loads(msg.payload)
        key = obj["command_id"]
        if key in self.ids:
            self.duplicates += 1
        elif obj["expires_at"] > iso(utc()):
            self.ids.add(key)
            self.state = obj["target_state"]
        if self.drop_once:
            self.drop_once = False
            return
        self.publish(
            topics.ACK,
            command_id=key,
            result="executed" if key in self.ids else "expired",
            actual_state=self.state,
        )
        self.report()


def measure(port):
    with ExitStack() as stack:
        temp = stack.enter_context(tempfile.TemporaryDirectory())
        stack.enter_context(patch.object(history, "DB", Path(temp) / "bench.db"))
        stack.enter_context(
            patch.dict(
                "os.environ",
                dict(
                    SMARTHOME_DATA_SOURCE="device",
                    SMARTHOME_MQTT_ENABLED="true",
                    SMARTHOME_MQTT_HOST="127.0.0.1",
                    SMARTHOME_MQTT_PORT=str(port),
                ),
            )
        )
        api = stack.enter_context(TestClient(create_app()))
        nodes = []
        for r in topics.ALLOWED_ROOMS:
            node = Node(r, port)
            stack.callback(node.stop)
            nodes.append(node)
        for _ in range(40):
            for n in nodes:
                n.report()
            time.sleep(0.1)
            if api.get("/api/v1/status").is_success:
                break
        else:
            raise RuntimeError("节点未就绪")
        policies = ["cooperative", *available()]
        for m in policies:
            result = api.post("/api/v1/commands/cycle", json={"policy": m})
            result.raise_for_status()
            assert result.json()["receipts"]

        def send(r, level):
            return api.post(
                "/api/v1/commands",
                json=dict(room_id=r, light_level=level, fan_on=bool(level), hold_seconds=30),
            )

        durations = []
        for i in range(100):
            start = time.perf_counter()
            res = send(nodes[i % 2].room, (i // 2) % 3)
            if res.is_success:
                durations.append((time.perf_counter() - start) * 1000)
            else:
                raise RuntimeError(res.text)
        held = api.post("/api/v1/commands/cycle", json={"policy": "cooperative"}).json()
        assert len(held["held"]) == 2 and not held["receipts"]
        send("living_room", 3).raise_for_status()
        assert send("bedroom", 3).status_code == 409
        nodes[0].drop_once = True
        send("living_room", 0).raise_for_status()
        assert nodes[0].duplicates == 1
        return dict(
            source="loopback_synthetic",
            sent=100,
            confirmed=len(durations),
            p95_ms=round(sorted(durations)[math.ceil(0.95 * len(durations)) - 1], 2),
            policies=policies,
            retry_duplicates=nodes[0].duplicates,
            both_held=True,
            overload_rejected=True,
        )


async def main():
    from amqtt.broker import Broker

    broker = Broker(
        {
            "listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
            "plugins": {
                "amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}
            },
        }
    )
    await broker.start()
    try:
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        report = await asyncio.to_thread(measure, port)
        print(json.dumps(report, indent=2))
    finally:
        await broker.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
