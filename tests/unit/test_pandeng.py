from dataclasses import replace

import pytest

from algorithms import RuleBasedPolicy
from backend.app.safety import SafetyContext, SafetySupervisor
from simulator import DeviceAction, SmartHomeEnv, get_scenario
from simulator.environment import EnvConfig

FULL = DeviceAction(3, True)
OFF = DeviceAction(0, False)


def test_keep_previous_on_rejection():
    s = SafetySupervisor()
    for room in ["living_room", "bedroom"]:
        other = "bedroom" if room == "living_room" else "living_room"
        previous = {room: FULL, other: OFF}
        ctx = SafetyContext(current=previous)
        assert not s.evaluate({other: FULL}, ctx)[other].approved
        assert not s.evaluate({room: FULL, other: FULL}, ctx)[other].approved
        assert all(d.approved for d in s.evaluate({room: OFF, other: FULL}, ctx).values())


def test_metrics_by_hand():
    cfg = replace(
        EnvConfig(),
        temperature_noise_c=0,
        illuminance_noise_lux=0,
        occupant_heat_w=0,
        wall_exchange_rate_per_hour=dict.fromkeys(["living_room", "bedroom"], 0),
    )
    env = SmartHomeEnv(config=cfg, scenario=get_scenario("hot_afternoon"))
    obs = env.reset(1)
    assert env.metrics()["total"]["comfort_violation_rate"] is None
    targets = {r: (20, o.temperature_c) for r, o in obs.items()}
    env.config = replace(cfg, comfort_c=targets)
    env.step(dict.fromkeys(obs, OFF))
    assert env.metrics()["total"]["comfort_violation_steps"] == 0
    env.step({"bedroom": FULL, "living_room": DeviceAction(2, False)})
    m = env.metrics()["total"]
    assert m["energy_wh"] == pytest.approx(25 / 60, abs=2e-6)
    assert m["occupied_steps"] == 4
    assert m["device_switches"] == 3
    assert m["comfort_violation_rate"] == 0.25
    assert m["illuminance_deficit_steps"] == 0


def test_dark_room_no_flicker():
    env = SmartHomeEnv(scenario=get_scenario("sudden_occupancy"))
    obs = env.reset(42)
    policy = RuleBasedPolicy()
    for _ in range(240):
        obs, *_ = env.step({r: policy.act(o).action for r, o in obs.items()})
    assert env.metrics()["total"]["device_switches"] <= 2
    assert env.metrics()["total"]["illuminance_deficit_steps"] == 0


def test_frozen():
    import hashlib

    from simulator.scenarios import MANIFEST, get_scenario, list_scenarios

    frozen = "f1a06b6b64015671399bebca17eaef482200e6b0115fb9132dfbca717bfd205b"
    assert hashlib.sha256(MANIFEST.read_text("utf8").encode()).hexdigest() == frozen
    assert len(list_scenarios()) == 22
    assert {get_scenario(k).split for k in list_scenarios()} == {"train", "validation", "test"}


def test_occupied_deficit():
    from simulator.episode import Episode

    ep = Episode("evening")
    row = ep.step()
    m = ep.metrics()
    assert row["demand"] == 34 and row["load"] == 30
    assert m["light_deficit_rate"] == 0.5
    assert m["adjusted"] == m["conflicts"] == 1


def test_all_scenarios():
    from simulator.episode import Episode
    from simulator.scenarios import list_scenarios

    for key in list_scenarios():
        e = Episode(key, limit=20)
        for _ in range(e.scene.duration):
            step = e.step()
            assert step["load"] <= 20
            if step["fault"] in ("missing", "stale", "abnormal"):
                assert step["rooms"][1]["temp"] is None
                assert step["rooms"][1]["decision"] == "STALE_DATA"
            if step["fault"] == "manual":
                assert step["rooms"][1]["level"] == 1


def test_duplicate():
    from simulator.episode import Episode

    e = Episode("duplicate")
    e.step()
    assert e.duplicates == 1
    old = e.actions["bedroom"]
    e.deliver("bedroom", "0-bedroom", FULL)
    assert e.actions["bedroom"] == old != FULL


@pytest.mark.parametrize("key", ["normal_day", "sudden_occupancy", "hot_afternoon"])
def test_off_is_not_rewarded(key):
    from algorithms.interfaces import ActionWithReason
    from simulator.episode import Episode

    a, b = Episode(key), Episode(key)
    for _ in range(a.scene.duration):
        a.step()
        b.step({r: ActionWithReason(r, OFF, "OFF") for r in b.obs})
    assert a.reward > b.reward
