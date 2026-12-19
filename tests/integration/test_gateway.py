import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.mqtt import topics
from backend.app.services.execution import Command, Gateway, iso, utc
from simulator.state import ROOM_IDS, DeviceAction


class MockBroker:
    def __init__(self):
        self.commands = []

    def is_connected(self):
        return True

    def publish(self, topic, data, qos):
        if not topic.endswith("/cmd"):
            return
        cmd = json.loads(data)
        self.commands.append(cmd)
        if len(self.commands) == 2:
            room = cmd["room_id"]
            ack = {
                **cmd,
                "result": "executed",
                "actual_state": cmd["target_state"],
                "device_id": room + "_node",
                "timestamp": iso(utc()),
            }
            msg = SimpleNamespace(
                payload=json.dumps(ack), topic=topics.topic_for(topics.ACK, room), retain=False
            )
            self.on_message(self, None, msg)


def test_gateway(monkeypatch):
    broker = MockBroker()
    gw = Gateway(broker)
    cmd = Command(room_id="living_room", light_level=3, fan_on=True)
    with pytest.raises(HTTPException, match="503"):
        gw.execute(cmd)
    gw.states = {r: (utc(), DeviceAction(0, False)) for r in ROOM_IDS}
    monkeypatch.setattr(gw.received, "wait", lambda _: gw.received.is_set())
    assert gw.execute(cmd)["result"] == "executed"
    assert broker.commands[0] == broker.commands[1]
    with pytest.raises(HTTPException, match="409"):
        gw.execute(Command(room_id="bedroom", light_level=3, fan_on=True))
    with pytest.raises(HTTPException, match="504"):
        gw.execute(cmd)
    assert len(broker.commands) == 4


def test_mock_cannot_control_hardware():
    with TestClient(app) as c:
        res = c.post("/api/v1/commands", json=dict(room_id="bedroom", light_level=1, fan_on=False))
        assert res.status_code == 503
