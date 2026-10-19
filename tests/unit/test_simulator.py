"""仿真器单元测试:reset/step、确定性复现、非法动作拒绝。"""

import pytest

from simulator import DeviceAction, InvalidActionError, SmartHomeEnv, get_scenario


@pytest.fixture()
def env() -> SmartHomeEnv:
    env = SmartHomeEnv(scenario=get_scenario("sudden_occupancy"), max_steps=10)
    env.reset(seed=42)
    return env


def _joint(light: int = 0, fan: bool = False) -> dict[str, DeviceAction]:
    return {"living_room": DeviceAction(light, fan), "bedroom": DeviceAction(light, fan)}


class TestResetStep:
    def test_reset_returns_both_rooms(self, env: SmartHomeEnv) -> None:
        obs = env.reset(seed=1)
        assert set(obs) == {"living_room", "bedroom"}
        for room in obs.values():
            assert room.room_id in ("living_room", "bedroom")
            assert 0 <= room.illuminance_lux
            assert room.step_index == 0

    def test_step_returns_gymnasium_style_tuple(self, env: SmartHomeEnv) -> None:
        result = env.step(_joint(1, False))
        assert len(result) == 5
        observations, rewards, terminated, truncated, info = result
        assert set(observations) == {"living_room", "bedroom"}
        assert set(rewards) == {"living_room", "bedroom"}
        assert isinstance(terminated, bool) and isinstance(truncated, bool)
        assert info["step"] == 1 and "metrics" in info and "power_w" in info

    def test_step_before_reset_raises(self) -> None:
        env = SmartHomeEnv(scenario=get_scenario("normal_day"))
        with pytest.raises(RuntimeError, match="reset"):
            env.step(_joint())

    def test_truncated_after_max_steps(self) -> None:
        env = SmartHomeEnv(scenario=get_scenario("sudden_occupancy"), max_steps=3)
        env.reset(seed=7)
        for _ in range(2):
            _, _, _, truncated, _ = env.step(_joint())
            assert not truncated
        _, _, _, truncated, _ = env.step(_joint())
        assert truncated


class TestDeterminism:
    def test_same_seed_same_trajectory(self) -> None:
        actions = [_joint(0, False), _joint(2, True), _joint(1, False)]
        trajectories = []
        for _ in range(2):
            env = SmartHomeEnv(scenario=get_scenario("sudden_occupancy"), max_steps=10)
            obs = env.reset(seed=123)
            trace = [obs]
            for action in actions:
                obs, rewards, _, _, _ = env.step(action)
                trace.append((obs, rewards))
            trajectories.append(trace)
        assert trajectories[0] == trajectories[1]

    def test_different_seed_different_temperature(self) -> None:
        temps = []
        for seed in (1, 2):
            env = SmartHomeEnv(scenario=get_scenario("normal_day"))
            obs = env.reset(seed=seed)
            temps.append(obs["living_room"].temperature_c)
        assert temps[0] != temps[1]


class TestValidation:
    def test_unknown_room_rejected(self, env: SmartHomeEnv) -> None:
        with pytest.raises(InvalidActionError, match="未知房间"):
            env.step({"kitchen": DeviceAction(1, False)})

    def test_missing_room_rejected(self, env: SmartHomeEnv) -> None:
        with pytest.raises(InvalidActionError, match="缺少房间"):
            env.step({"living_room": DeviceAction(1, False)})

    @pytest.mark.parametrize("light", [4, -1, 9])
    def test_invalid_light_level_rejected(self, env: SmartHomeEnv, light: int) -> None:
        with pytest.raises(InvalidActionError, match="light_level"):
            env.step(
                {"living_room": DeviceAction(light, False), "bedroom": DeviceAction(0, False)}
            )

    def test_bool_light_level_rejected(self, env: SmartHomeEnv) -> None:
        with pytest.raises(InvalidActionError, match="light_level"):
            env.step({"living_room": DeviceAction(True, False), "bedroom": DeviceAction(0, False)})  # type: ignore[arg-type]

    def test_non_bool_fan_rejected(self, env: SmartHomeEnv) -> None:
        with pytest.raises(InvalidActionError, match="fan_on"):
            env.step(
                {
                    "living_room": DeviceAction(1, "on"),  # type: ignore[arg-type]
                    "bedroom": DeviceAction(0, False),
                }
            )

    def test_mapping_actions_accepted(self, env: SmartHomeEnv) -> None:
        observations, rewards, _, _, _ = env.step(
            {
                "living_room": {"light_level": 2, "fan_on": True},
                "bedroom": {"light_level": 0, "fan_on": False},
            }
        )
        assert set(observations) == {"living_room", "bedroom"}


class TestMetrics:
    def test_metrics_accumulate(self, env: SmartHomeEnv) -> None:
        env.step(_joint(3, True))
        env.step(_joint(3, True))
        metrics = env.metrics()
        # 两房间、两步:0.017W·h × 2 步 × 2 房间(17W × 1/60h × 2 × 2)
        assert metrics["total"]["energy_wh"] == pytest.approx(17 * 2 * 2 / 60, rel=0.01)
        assert metrics["total"]["device_switches"] == 4  # 2 房间 × (灯光 0→3 + 风扇 关→开)
