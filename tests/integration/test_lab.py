from fastapi.testclient import TestClient

from backend.app.main import app


def test_session():
    client = TestClient(app)
    url = "/api/v1/lab"
    a = client.post(url + "/start", json={}).json()
    assert a["frames"][0]["demand"] == 34
    path = url + "/" + a["id"] + "/step"
    cmd = dict(room="living_room", minutes=2, level=1, fan=False)
    frames = client.post(path, json=dict(count=3, override=cmd)).json()["frames"]
    assert [f["rooms"][0]["manual"] for f in frames] == [True, True, False]
    assert client.get("/api/v1/events").json()["events"]
    p = dict(living_room=250, bedroom=200, enabled=True)
    assert client.put("/api/v1/preferences", json=p).json() == p
    assert client.get("/api/v1/preferences").json() == p
    assert client.post(url + "/start", json={"limit": 31}).status_code == 422
