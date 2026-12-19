from itertools import product
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from algorithms.adaptive import allocate, candidates, plan, utility
from backend.app.main import create_app
from simulator.home import Action, Home, example, template


@pytest.fixture
def client():
    with TestClient(create_app()) as c:
        yield c


def test_edit_and_run(client):
    home = client.get("/api/v2/homes").json()["templates"]["6"]
    home["rooms"].append(example("书房", "新书房", 8).model_dump())
    home.update(daylight=True, minute=1439)
    response = client.post("/api/v2/plan?step=true", json=home).json()
    assert response["home"]["minute"] == 0
    assert response["home"]["rooms"][0]["ambient"] == 0
    assert len(response["results"]) == 7
    assert response["load"] <= home["budget"]
    assert response["results"][-1]["id"] == "room_8"
    alternate = client.post("/api/v2/plan", json={**response["home"], "policy": "vdn"}).json()
    assert response["comparison"]["load"] == alternate["load"]
    assert response["comparison"]["changed"] == alternate["comparison"]["changed"]
    assert client.get("/api/v1/lab").status_code == 200


@pytest.mark.parametrize("policy", ["rule", "vdn"])
@pytest.mark.parametrize("n", [1, 2, 4, 6, 8, 12])
def test_invariants(policy, n):
    h = Home(rooms=[example("书房", str(i), i) for i in range(n)], budget=7 * n, policy=policy)
    h.rooms[0].light_w = 0
    h.rooms[-1].fan_w = 0
    p = plan(h)
    assert p["load"] <= h.budget
    assert not p["results"][0]["action"].level
    assert not p["results"][-1]["action"].fan
    h.rooms.reverse()
    assert plan(h)["results"] == p["results"][::-1]


def test_planner_matches_exhaustive():
    rooms = template(4).rooms
    requests = {r.id: Action(level=3, fan=True) for r in rooms}
    for limit in (17, 24, 38):
        chosen = allocate(rooms, requests, limit, {"room_0"})
        assert chosen["room_0"] == requests["room_0"]
        options = [[requests["room_0"]]] + [candidates(r) for r in rooms[1:]]
        best = max(
            sum(utility(r, a) for r, a in zip(rooms, acts, strict=True))
            for acts in product(*options)
            if sum(r.watts(a) for r, a in zip(rooms, acts, strict=True)) <= limit
        )
        assert sum(utility(r, chosen[r.id]) for r in rooms) == pytest.approx(best)


def test_invalid_inputs(client):
    h = template(2).model_dump()
    for rooms in ([], h["rooms"] * 7, h["rooms"] * 2):
        assert client.post("/api/v2/plan", json={**h, "rooms": rooms}).status_code == 422
    r = h["rooms"][0]
    for bad in (
        {"id": "a/b"},
        {"name": " "},
        {"name": "主卧"},
        {"area": 0},
        {"target": 0},
        {"light_w": 0, "manual": {"level": 1, "fan": False}},
        {"priority": True},
    ):
        rooms = [{**r, **bad}, h["rooms"][1]]
        assert client.post("/api/v2/plan", json={**h, "rooms": rooms}).status_code == 422
    r["manual"] = {"level": 3, "fan": True}
    assert client.post("/api/v2/plan", json=h).status_code == 409


def test_real_read_only(client):
    h = template(2).model_dump()
    h["rooms"][0]["node"] = "living_room"
    assert client.post("/api/v2/plan", json=h).status_code == 409
    row = dict(
        room_id="living_room",
        light_level=2,
        fan_on=True,
        temperature_c=30,
        illuminance_lux=125,
        occupancy=True,
        measured_power_w=7.5,
    )
    client.app.state.gateway = SimpleNamespace(status=lambda: {"rooms": [row]})
    data = client.post("/api/v2/plan", json=h).json()
    assert data["results"][0]["watts"] == 13 and data["results"][0]["lux"] == 125
    assert data["measured"] == {"room_0": 7.5}
    assert data["load"] <= 16
    row["room_id"] = "bedroom"
    assert client.post("/api/v2/plan", json=h).status_code == 503
