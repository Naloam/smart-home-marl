"""安全监督器单元测试:档位/状态校验、人工接管、过期数据、共享功率、拒绝原因。"""

import pytest

from backend.app.safety import SafetyContext, SafetySupervisor
from simulator.state import DeviceAction


@pytest.fixture()
def supervisor() -> SafetySupervisor:
    return SafetySupervisor()


def ctx(
    manual: frozenset[str] = frozenset(),
    ages: dict[str, float] | None = None,
) -> SafetyContext:
    return SafetyContext(manual_override_rooms=manual, data_age_seconds=ages or {})


class TestLegality:
    def test_legal_action_approved(self, supervisor: SafetySupervisor) -> None:
        decision = supervisor.evaluate({"living_room": DeviceAction(2, True)}, ctx())
        assert decision["living_room"].approved
        assert decision["living_room"].reason_code == "APPROVED"

    def test_out_of_range_light_rejected_with_reason(
        self, supervisor: SafetySupervisor
    ) -> None:
        decision = supervisor.evaluate(
            {"living_room": {"light_level": 5, "fan_on": False}}, ctx()
        )["living_room"]
        assert not decision.approved
        assert decision.reason_code == "INVALID_LIGHT_LEVEL"
        assert decision.message  # 拒绝必须给出明确说明

    def test_bool_light_rejected(self, supervisor: SafetySupervisor) -> None:
        decision = supervisor.evaluate(
            {"living_room": DeviceAction(True, False)}, ctx()  # type: ignore[arg-type]
        )["living_room"]
        assert not decision.approved
        assert decision.reason_code == "INVALID_LIGHT_LEVEL"

    def test_non_bool_fan_rejected(self, supervisor: SafetySupervisor) -> None:
        decision = supervisor.evaluate(
            {"bedroom": {"light_level": 1, "fan_on": "on"}}, ctx()
        )["bedroom"]
        assert not decision.approved
        assert decision.reason_code == "INVALID_FAN_STATE"


class TestManualOverride:
    def test_manual_override_rejects_auto_action(self, supervisor: SafetySupervisor) -> None:
        decision = supervisor.evaluate(
            {"living_room": DeviceAction(1, False)},
            ctx(manual=frozenset({"living_room"})),
        )["living_room"]
        assert not decision.approved
        assert decision.reason_code == "MANUAL_OVERRIDE_ACTIVE"

    def test_override_in_one_room_does_not_block_other(
        self, supervisor: SafetySupervisor
    ) -> None:
        decisions = supervisor.evaluate(
            {"living_room": DeviceAction(1, False), "bedroom": DeviceAction(1, False)},
            ctx(manual=frozenset({"living_room"})),
        )
        assert not decisions["living_room"].approved
        assert decisions["bedroom"].approved


class TestStaleData:
    def test_stale_observation_blocks_auto_action(self, supervisor: SafetySupervisor) -> None:
        threshold = supervisor.config.data_max_age_seconds
        decision = supervisor.evaluate(
            {"living_room": DeviceAction(1, False)},
            ctx(ages={"living_room": threshold + 1}),
        )["living_room"]
        assert not decision.approved
        assert decision.reason_code == "STALE_DATA"

    def test_fresh_observation_allows_auto_action(self, supervisor: SafetySupervisor) -> None:
        threshold = supervisor.config.data_max_age_seconds
        decision = supervisor.evaluate(
            {"living_room": DeviceAction(1, False)},
            ctx(ages={"living_room": threshold - 1}),
        )["living_room"]
        assert decision.approved


class TestSharedPower:
    def test_joint_power_within_limit_approved(self, supervisor: SafetySupervisor) -> None:
        decisions = supervisor.evaluate(
            {"living_room": DeviceAction(3, True), "bedroom": DeviceAction(0, True)},
            ctx(),
        )
        # 12+5 + 0+5 = 22W ≤ 30W
        assert all(d.approved for d in decisions.values())

    def test_joint_power_exceeded_rejects_later_room(self, supervisor: SafetySupervisor) -> None:
        decisions = supervisor.evaluate(
            {"living_room": DeviceAction(3, True), "bedroom": DeviceAction(3, True)},
            ctx(),
        )
        # 17W + 17W = 34W > 30W:固定顺序下卧室(后评估)被拒
        assert decisions["living_room"].approved
        assert not decisions["bedroom"].approved
        assert decisions["bedroom"].reason_code == "SHARED_POWER_EXCEEDED"

    def test_power_accounting_matches_config(self, supervisor: SafetySupervisor) -> None:
        assert supervisor.power_of(DeviceAction(3, True)) == pytest.approx(17.0)
        assert supervisor.power_of(DeviceAction(0, False)) == pytest.approx(0.0)


class TestUnknownRoom:
    def test_unknown_room_raises(self, supervisor: SafetySupervisor) -> None:
        from simulator.state import InvalidActionError

        with pytest.raises(InvalidActionError, match="未知房间"):
            supervisor.evaluate({"kitchen": DeviceAction(1, False)}, ctx())
