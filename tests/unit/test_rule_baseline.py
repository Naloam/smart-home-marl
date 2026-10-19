"""规则基线单元测试:动作合法性、可解释 reason_code。"""

import pytest

from algorithms import RuleBasedPolicy
from simulator.state import LIGHT_LEVELS, RoomObservation


@pytest.fixture()
def policy() -> RuleBasedPolicy:
    return RuleBasedPolicy()


def obs(
    temperature: float = 24.0,
    lux: float = 400.0,
    occupancy: bool = True,
    room: str = "living_room",
) -> RoomObservation:
    return RoomObservation(
        room_id=room,
        temperature_c=temperature,
        relative_humidity_pct=50.0,
        illuminance_lux=lux,
        occupancy=occupancy,
    )


class TestLegality:
    @pytest.mark.parametrize(
        ("temperature", "lux", "occupancy"),
        [
            (18.0, 0.0, True),
            (24.0, 100.0, True),
            (30.0, 250.0, True),
            (27.9, 1200.0, True),
            (25.0, 10.0, False),
            (31.0, 999.0, False),
        ],
    )
    def test_always_returns_legal_action(
        self, policy: RuleBasedPolicy, temperature: float, lux: float, occupancy: bool
    ) -> None:
        decision = policy.act(obs(temperature, lux, occupancy))
        assert decision.light_level in LIGHT_LEVELS
        assert isinstance(decision.fan_on, bool)
        assert decision.reason_code  # 必须携带原因
        assert decision.reasons  # 分设备原因也必须存在


class TestBehaviour:
    def test_unoccupied_turns_everything_off(self, policy: RuleBasedPolicy) -> None:
        decision = policy.act(obs(occupancy=False, lux=5.0))
        assert decision.light_level == 0
        assert decision.fan_on is False
        assert decision.reason_code == "ROOM_UNOCCUPIED"

    def test_dark_occupied_raises_light(self, policy: RuleBasedPolicy) -> None:
        decision = policy.act(obs(lux=80.0))
        assert decision.light_level >= 1
        assert decision.reasons["light"] == "LOW_ILLUMINANCE"
        assert decision.reason_code == "LOW_ILLUMINANCE"

    @pytest.mark.parametrize(
        ("lux", "expected_level"),
        [(280.0, 1), (150.0, 2), (20.0, 3)],  # 客厅目标 300lux 的缺口分档
    )
    def test_light_level_scales_with_gap(
        self, policy: RuleBasedPolicy, lux: float, expected_level: int
    ) -> None:
        decision = policy.act(obs(lux=lux))
        assert decision.light_level == expected_level

    def test_bright_enough_keeps_light_off(self, policy: RuleBasedPolicy) -> None:
        decision = policy.act(obs(lux=500.0))
        assert decision.light_level == 0
        assert decision.reasons["light"] == "ILLUMINANCE_SUFFICIENT"

    def test_hot_occupied_turns_fan_on(self, policy: RuleBasedPolicy) -> None:
        decision = policy.act(obs(temperature=29.5, lux=500.0))
        assert decision.fan_on is True
        assert decision.reasons["fan"] == "HIGH_TEMPERATURE"

    def test_cool_room_keeps_fan_off(self, policy: RuleBasedPolicy) -> None:
        decision = policy.act(obs(temperature=24.0, lux=500.0))
        assert decision.fan_on is False

    def test_bedroom_target_differs_from_living_room(self, policy: RuleBasedPolicy) -> None:
        # 卧室目标 200lux:250lux 已足够;客厅目标 300lux:250lux 仍需开灯
        bedroom = policy.act(obs(lux=250.0, room="bedroom"))
        living = policy.act(obs(lux=250.0, room="living_room"))
        assert bedroom.light_level == 0
        assert living.light_level >= 1

    def test_policy_is_stateless_and_deterministic(self, policy: RuleBasedPolicy) -> None:
        observation = obs(temperature=26.0, lux=100.0)
        assert policy.act(observation) == policy.act(observation)
