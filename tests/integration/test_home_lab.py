from fastapi.testclient import TestClient

from backend.app.main import create_app
from simulator.home import template


def test_home_lab_api():
    home = template(6).model_dump()
    home["policy"] = "fair"
    with TestClient(create_app()) as client:
        url = "/api/v2/lab/compare"
        data = client.post("/api/v2/plan", json=home).json()
        assert not any(r["deficit"] for r in data["home"]["rooms"])
        data = client.post("/api/v2/plan?step=true", json=home).json()
        assert any(r["deficit"] for r in data["home"]["rooms"])
        result = client.post(url + "?minutes=3", json=home).json()
        assert set(result["runs"]) == {"rule", "vdn", "temporal", "fair"}
        assert client.post(url + "?minutes=61", json=home).status_code == 422
        assert client.post(url + "?extra=-1", json=home).status_code == 422
        home["rooms"][0]["node"] = "living_room"
        assert client.post(url, json=home).status_code == 409
        assert client.get("/api/v2/lab/shift?deadline=1").status_code == 422
        assert client.get("/api/v2/lab/shift?cap=1000").json()["best"] is None
