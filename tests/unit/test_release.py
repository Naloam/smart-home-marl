import json
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.mqtt import topics
from backend.app.services.execution import Gateway, delivery_stats, iso, utc
from simulator import DeviceAction, SmartHomeEnv, get_scenario
from simulator.environment import EnvConfig
from simulator.episode import Episode
from tests.integration.test_gateway import MockBroker


def test_exact_lux_and_gap():
    env = SmartHomeEnv(
        replace(
            EnvConfig(),
            illuminance_noise_lux=0,
            target_illuminance_lux={"living_room": 145, "bedroom": 200},
        ),
        get_scenario("reading"),
    )
    env.reset(41)
    env.step(dict.fromkeys(env.room_ids, DeviceAction(1, False)))
    result = env.metrics()["total"]
    assert result["illuminance_deficit_steps"] == 1
    assert result["light_gap_lux"] == 55
    assert result["light_deficit_rate"] == 0.5


def test_p95_and_denominator():
    assert delivery_stats([])["p95_ms"] is None
    assert delivery_stats([*range(1, 21), None]) == dict(
        commands=21, confirmed=20, p95_ms=19, success_rate=20 / 21
    )


def test_energy_integrates_contiguous_telemetry_only():
    g = Gateway(MockBroker())
    room = "bedroom"

    def sample(age, w):
        data = dict(
            schema_version="1.0",
            device_id=room + "_node",
            room_id=room,
            timestamp=iso(now - timedelta(seconds=age)),
            quality={"valid": True, "stale": False},
            sensors=dict(
                temperature_c=20,
                relative_humidity_pct=50,
                illuminance_lux=200,
                measured_power_w=w,
                occupancy="occupied",
            ),
        )
        g.message(
            None,
            None,
            SimpleNamespace(
                retain=False,
                payload=json.dumps(data),
                topic=topics.topic_for(topics.TELEMETRY, room),
            ),
        )

    now = utc()
    assert g.metrics()["measured_wh"][room] is None
    sample(20, 8)
    sample(15, 10)
    sample(12, None)
    sample(10, 20)
    sample(9, -10)
    sample(0, 15)
    assert g.metrics()["measured_wh"][room] == pytest.approx(9 * 5 / 3600)
    assert g.metrics()["seconds"][room] == 5


def test_manual_and_quiet():
    e = Episode("evening", fan_mode="occupied", quiet_window=(1438, 2))
    assert not any(r["fan"] for r in e.step()["rooms"])
    e.manual["bedroom"] = (DeviceAction(0, True), 2)
    assert e.step()["rooms"][1]["fan"]
    assert e.metrics()["manual_rate"] == 0.25
    assert all(r["fan"] for r in e.step()["rooms"])


def test_offline_override_and_event():
    with TestClient(app) as c:
        url = "/api/v1/lab"
        assert not c.get(url).json()["hardware"]
        info = c.post(url + "/start", json={"scenario": "offline"}).json()
        path = f"{url}/{info['id']}/step"
        c.post(path, json={"count": 9}).raise_for_status()
        req = {"override": dict(room="bedroom", fan=True, level=3, minutes=10)}
        assert c.post(path, json=req).status_code == 409
        assert c.get("/api/v1/events").json()["events"][0]["type"] == "安全拦截"
        assert c.post("/api/v1/commands/cycle", json={"policy": "qmix"}).status_code == 503
        assert c.get("/api/v1/device/metrics").status_code == 503


def test_two_learning_objectives(tmp_path):
    torch = pytest.importorskip("torch")
    from algorithms.qmix import Learner

    for local in (True, False):
        p = Learner(1, local_only=local)
        e = Episode("evening")
        before = [v.detach().clone() for v in p.mix.parameters()]
        for _ in range(128):
            p.update(e.obs, dict.fromkeys(e.obs, 0), dict.fromkeys(e.obs, -2.0), e.obs, False)
        assert (
            all(torch.equal(a, b) for a, b in zip(before, p.mix.parameters(), strict=True)) == local
        )
