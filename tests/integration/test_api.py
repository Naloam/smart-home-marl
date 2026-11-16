"""API 集成测试:/health、/api/v1/status(Mock 标记)、/api/v1/events。"""

from fastapi.testclient import TestClient

from backend.app.main import app


def client() -> TestClient:
    return TestClient(app)





class TestHealth:
    def test_health_returns_ok_and_version(self) -> None:
        response = client().get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["version"]  # 版本号非空
        assert data["data_source"] == "mock"


class TestStatus:
    def test_status_returns_both_rooms_marked_mock(self) -> None:
        response = client().get("/api/v1/status")
        assert response.status_code == 200
        data = response.json()
        assert {room["room_id"] for room in data["rooms"]} == {"living_room", "bedroom"}
        for room in data["rooms"]:
            assert room["data_source"] == "mock"  # Mock 必须显式标记
            assert 0 <= room["light_level"] <= 3
            assert isinstance(room["fan_on"], bool)
            assert room["last_updated"]

    def test_status_schema_validated(self) -> None:
        # Pydantic 响应模型会剥掉多余字段;字段齐全说明 schema 与提供者一致
        data = client().get("/api/v1/status").json()
        assert data["system_mode"] in ("automatic", "manual", "fallback")
        assert data["policy_mode"]


class TestEvents:
    def test_events_returns_list(self) -> None:
        response = client().get("/api/v1/events")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data["events"], list)
        assert data["events"] == []  # 当前无历史事件


class TestEndToEnd:
    def test_policy_to_safety_pipeline_on_mock_loop(self) -> None:
        """端到端最小闭环:状态接口 → 规则基线 → 安全监督器 → 合法动作。"""
        from algorithms import RuleBasedPolicy
        from backend.app.safety import SafetyContext, SafetySupervisor
        from simulator.state import LIGHT_LEVELS

        status = client().get("/api/v1/status").json()
        policy = RuleBasedPolicy()
        supervisor = SafetySupervisor()

        from simulator.state import RoomObservation

        candidates = {}
        for room in status["rooms"]:
            observation = RoomObservation(
                room_id=room["room_id"],
                temperature_c=room["temperature_c"],
                relative_humidity_pct=room["relative_humidity_pct"],
                illuminance_lux=room["illuminance_lux"],
                occupancy=room["occupancy"],
            )
            candidates[room["room_id"]] = policy.act(observation)

        decisions = supervisor.evaluate(candidates, SafetyContext())
        assert set(decisions) == {"living_room", "bedroom"}
        for room_id, decision in decisions.items():
            candidate = candidates[room_id]
            if decision.approved:
                assert candidate.light_level in LIGHT_LEVELS
                assert isinstance(candidate.fan_on, bool)
            else:
                assert decision.reason_code != "APPROVED"
