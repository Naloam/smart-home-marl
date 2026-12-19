import pytest
from fastapi.testclient import TestClient

from algorithms.adaptive import plan
from algorithms.temporal import GAMMA, SWITCH, load_table
from backend.app.main import create_app
from simulator.home import Action, Home, Member, template


def test_future_values_and_memory():
    values = load_table()
    assert all(abs(x) <= GAMMA * SWITCH + 1e-8 for seq in values.values() for x in seq)
    h = template(1)
    h.policy = "temporal"
    r = h.rooms[0]
    r.temp = r.threshold + 0.1
    r.priority = 2
    assert not plan(h)["results"][0]["action"].fan
    r.previous = Action(level=0, fan=True)
    assert plan(h)["results"][0]["action"].fan
    r.occupied = False
    assert plan(h)["load"] == 0


@pytest.mark.parametrize("policy", ["rule", "temporal", "vdn"])
def test_scene_restoration_and_locks(policy):
    h = template(6)
    h.policy = policy
    h.rooms[0].manual = Action(level=1, fan=True)
    h.rooms[1].node = "bedroom"
    mirrors = {"bedroom": Action(level=2, fan=False)}
    original = h.model_dump()
    h.scene = "离家"
    assert plan(h, mirrors)["load"] == 15
    h.scene = "阅读"
    study = plan(h, mirrors)["results"][2]
    assert study["target"] == 450 and study["priority"] == 5 and study["occupied"]
    h.scene = "睡眠"
    rows = plan(h, mirrors)["results"]
    assert rows[4]["occupied"] and rows[4]["action"].level == 0
    assert rows[0]["action"] == h.rooms[0].manual
    assert rows[1]["action"] == mirrors["bedroom"]
    h.scene = "日常"
    assert original == h.model_dump()


def test_person_and_constraints():
    h = template(2)
    person = Member(id="m_1", name="小林", heat_bias=-3, lux_bias=100)
    h.members = [person]
    h.rooms[0].member = person.id
    h.policy = "temporal"
    h.budget = 5
    with TestClient(create_app()) as c:
        data = c.post("/api/v2/plan", json=h.model_dump()).json()
        row = data["results"][0]
        assert row["target"] == 400 and row["threshold"] == 25
        assert "小林" in row["explanation"]
        assert row["requested"] != row["action"] == data["home"]["rooms"][0]["previous"]
        assert data["comparison"]["policy"] == "rule"
        h.rooms[1].member = person.id
        assert c.post("/api/v2/plan", json=h.model_dump()).status_code == 422
        h.members = []
        assert c.post("/api/v2/plan", json=h.model_dump()).status_code == 422


def test_legacy_snapshot():
    data = template(1).model_dump(exclude_defaults=True)
    home = Home.model_validate(data)
    assert home.scene == "日常" and not home.members
    home.scene = "观影"
    assert plan(home)["results"][0]["target"] == 60
