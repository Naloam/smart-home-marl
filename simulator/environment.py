"""确定性两区域仿真环境。

模型假设(教学级简化,不声称精确模拟真实建筑热过程):

- 每步 dt=60s;温度按一阶 RC 思想向室外温度松弛,叠加设备发热、人体发热与
  小幅高斯扰动(来自以 seed 初始化的随机数发生器);
- 湿度向室外湿度缓慢收敛并叠加小扰动;
- 照度 = 场景环境照度 + 灯光档位贡献 + 测量噪声,上限 1000 lux;
- 人体占用由场景调度决定,不受动作影响;
- 能耗按设备功率对时间积分;舒适度违约 = 有人且体感温度超出舒适区间的时间步;
- 奖励计入能耗、体感越界幅度、照度缺口、静音和切换代价。

确定性:相同 (配置, 场景, seed) 得到完全相同的轨迹;所有扰动均取自同一个
以 reset(seed) 初始化的 random.Random 实例,且遍历房间的顺序固定。
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import yaml

from simulator.scenarios import Scenario, get_scenario
from simulator.state import (
    ROOM_IDS,
    DeviceAction,
    InvalidActionError,
    RoomObservation,
    RoomSimState,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROOMS_CONFIG = REPO_ROOT / "config" / "rooms.yaml"
DEFAULT_REWARD_CONFIG = REPO_ROOT / "config" / "reward.yaml"


@dataclass(frozen=True)
class EnvConfig:
    """环境配置,默认从 config/rooms.yaml 与 config/reward.yaml 加载。"""

    room_ids: tuple[str, ...] = ROOM_IDS
    dt_seconds: int = 60
    light_power_w: Mapping[int, float] = field(
        default_factory=lambda: {0: 0.0, 1: 4.0, 2: 8.0, 3: 12.0}
    )
    fan_power_w: float = 5.0
    comfort_c: Mapping[str, tuple[float, float]] = field(
        default_factory=lambda: {"living_room": (20.0, 28.0), "bedroom": (20.0, 28.0)}
    )
    target_illuminance_lux: Mapping[str, float] = field(
        default_factory=lambda: {"living_room": 300.0, "bedroom": 200.0}
    )
    wall_exchange_rate_per_hour: Mapping[str, float] = field(
        default_factory=lambda: {"living_room": 0.03, "bedroom": 0.04}
    )
    thermal_capacity_wh_per_k: Mapping[str, float] = field(
        default_factory=lambda: {"living_room": 600.0, "bedroom": 360.0}
    )
    occupant_heat_w: float = 90.0
    fan_heat_fraction: float = 0.8
    fan_relief_c: float = 2.0
    illuminance_lux_per_level: float = 120.0
    illuminance_noise_lux: float = 5.0
    max_lux: float = 1000.0
    temperature_noise_c: float = 0.01
    humidity_noise_pct: float = 0.05
    reward_weights: Mapping[str, float] = field(
        default_factory=lambda: {"energy": 1.0, "comfort": 5.0, "switch": 0.5, "light": 6.0}
    )

    @classmethod
    def from_files(
        cls,
        rooms_path: Path | str = DEFAULT_ROOMS_CONFIG,
        reward_path: Path | str = DEFAULT_REWARD_CONFIG,
    ) -> EnvConfig:
        rooms = yaml.safe_load(Path(rooms_path).read_text(encoding="utf-8"))
        reward = yaml.safe_load(Path(reward_path).read_text(encoding="utf-8"))
        thermal = rooms["thermal_model"]
        illu = rooms["illuminance_model"]
        weights = reward["reward"]["weights"]
        first_room = next(iter(rooms["rooms"].values()))
        return cls(
            room_ids=tuple(rooms["rooms"].keys()),
            dt_seconds=int(thermal["dt_seconds"]),
            light_power_w={
                int(level): float(w)
                for level, w in first_room["devices"]["light"]["power_w"].items()
            },
            fan_power_w=float(first_room["devices"]["fan"]["power_w"]["on"]),
            comfort_c={
                room_id: (
                    float(spec["comfort"]["temperature_min_c"]),
                    float(spec["comfort"]["temperature_max_c"]),
                )
                for room_id, spec in rooms["rooms"].items()
            },
            target_illuminance_lux={
                room_id: float(spec["comfort"]["target_illuminance_lux"])
                for room_id, spec in rooms["rooms"].items()
            },
            wall_exchange_rate_per_hour={
                k: float(v) for k, v in thermal["wall_exchange_rate_per_hour"].items()
            },
            thermal_capacity_wh_per_k={
                k: float(v) for k, v in thermal["thermal_capacity_wh_per_k"].items()
            },
            occupant_heat_w=float(thermal["occupant_heat_w"]),
            fan_relief_c=float(thermal["fan_relief_c"]),
            fan_heat_fraction=float(thermal["fan_heat_fraction"]),
            illuminance_lux_per_level=float(illu["light_contribution_lux_per_level"]),
            illuminance_noise_lux=float(illu["measurement_noise_lux"]),
            max_lux=float(illu["max_lux"]),
            reward_weights={
                "energy": float(weights["energy"]),
                "comfort": float(weights["comfort"]),
                "switch": float(weights["switch"]),
                "light": float(weights["light"]),
            },
        )


@dataclass
class RoomMetrics:
    """单房间累计指标。"""

    occupied_steps: int = 0
    comfort_gap_c: float = 0
    light_gap_lux: float = 0
    energy_wh: float = 0.0
    comfort_violation_steps: int = 0
    illuminance_deficit_steps: int = 0
    device_switches: int = 0

    def as_dict(self) -> dict[str, float]:
        return {
            "occupied_steps": self.occupied_steps,
            "comfort_gap_c": round(self.comfort_gap_c, 6),
            "light_gap_lux": round(self.light_gap_lux, 6),
            "energy_wh": round(self.energy_wh, 6),
            "comfort_violation_steps": self.comfort_violation_steps,
            "illuminance_deficit_steps": self.illuminance_deficit_steps,
            "device_switches": self.device_switches,
        }


class SmartHomeEnv:
    """Gymnasium 风格的两区域并行环境。

    用法::

        env = SmartHomeEnv(scenario=get_scenario("normal_day"))
        obs = env.reset(seed=42)
        actions = {"living_room": DeviceAction(1, False), "bedroom": DeviceAction(0, False)}
        obs, rewards, terminated, truncated, info = env.step(actions)
    """

    def __init__(
        self,
        config: EnvConfig | None = None,
        scenario: Scenario | None = None,
        max_steps: int = 1440,
    ) -> None:
        self.config = config if config is not None else EnvConfig.from_files()
        self.scenario = scenario if scenario is not None else get_scenario("normal_day")
        if config is None:
            self.config = replace(
                self.config,
                target_illuminance_lux=dict(
                    zip(self.config.room_ids, self.scenario.target, strict=True)
                ),
            )
        self.max_steps = max_steps
        self.quiet = False
        self._rng = random.Random()
        self._step_index = 0
        self._states: dict[str, RoomSimState] = {}
        self._last_actions: dict[str, DeviceAction] = {}
        self._metrics: dict[str, RoomMetrics] = {room: RoomMetrics() for room in self.room_ids}

    @property
    def room_ids(self) -> tuple[str, ...]:
        return tuple(self.config.room_ids)

    # ------------------------------------------------------------------ API

    def reset(self, seed: int | None = None) -> dict[str, RoomObservation]:
        """重置环境。传入相同 seed 时,后续轨迹完全可复现。"""
        if seed is None:
            seed = random.SystemRandom().randrange(2**32)
        self._rng = random.Random(seed)
        self._step_index = 0
        self._metrics = {room: RoomMetrics() for room in self.room_ids}
        self._states = {}
        self._last_actions = {}
        for room_id in self.room_ids:
            init = self.scenario.initial[room_id]
            # 初始状态叠加微小扰动:不同 seed 有差异,相同 seed 一致
            state = RoomSimState(
                temperature_c=float(init["temperature_c"]) + self._rng.gauss(0, 0.05),
                relative_humidity_pct=float(init["relative_humidity_pct"])
                + self._rng.gauss(0, 0.1),
                light_level=int(init.get("light_level", 0)),
                fan_on=bool(init.get("fan_on", False)),
            )
            state.illuminance_lux = self._compose_illuminance(room_id, state, noise=False)
            self._states[room_id] = state
            self._last_actions[room_id] = DeviceAction(state.light_level, state.fan_on)
        return self._observations()

    def step(
        self, actions: Mapping[str, DeviceAction | Mapping[str, object]]
    ) -> tuple[dict[str, RoomObservation], dict[str, float], bool, bool, dict[str, Any]]:
        """执行一步联合动作,返回 (观测, 奖励, terminated, truncated, info)。"""
        if not self._states:
            raise RuntimeError("必须先调用 reset() 才能执行 step()")
        validated = self._validate_actions(actions)

        dt_h = self.config.dt_seconds / 3600.0
        t = self._step_index
        t_out = self.scenario.outdoor_temperature_c(t)
        h_out = self.scenario.outdoor_humidity_pct(t)
        ambient_lux = self.scenario.ambient_illuminance_lux(t)
        w = self.config.reward_weights

        rewards: dict[str, float] = {}
        step_power_w: dict[str, float] = {}

        for room_id in self.room_ids:
            action = validated[room_id]
            state = self._states[room_id]
            metrics = self._metrics[room_id]
            occupancy = self.scenario.occupancy(room_id, t)
            prev_action = self._last_actions[room_id]

            # --- 切换次数(相对上一步动作) ---
            switches = (prev_action.light_level != action.light_level) + (
                prev_action.fan_on != action.fan_on
            )

            # --- 设备状态与功率 ---
            state.light_level = action.light_level
            state.fan_on = action.fan_on
            power_w = self.config.light_power_w[action.light_level]
            if action.fan_on:
                power_w += self.config.fan_power_w
            step_power_w[room_id] = power_w

            # --- 温度:向室外松弛 + 内部发热 + 噪声 ---
            device_heat_w = self.config.light_power_w[action.light_level]
            if action.fan_on:
                device_heat_w += self.config.fan_power_w * self.config.fan_heat_fraction
            if occupancy:
                device_heat_w += self.config.occupant_heat_w
            state.temperature_c += (
                self.config.wall_exchange_rate_per_hour[room_id]
                * (t_out - state.temperature_c)
                * dt_h
                + device_heat_w * dt_h / self.config.thermal_capacity_wh_per_k[room_id]
                + self._rng.gauss(0, self.config.temperature_noise_c)
            )

            # --- 湿度:向室外缓慢收敛 + 噪声 ---
            state.relative_humidity_pct += 0.6 * (
                h_out - state.relative_humidity_pct
            ) * dt_h + self._rng.gauss(0, self.config.humidity_noise_pct)
            state.relative_humidity_pct = min(100.0, max(0.0, state.relative_humidity_pct))

            # --- 照度:环境光 + 灯光贡献 + 测量噪声 ---
            state.illuminance_lux = self._compose_illuminance(
                room_id, state, noise=True, ambient=ambient_lux
            )

            # --- 指标与奖励 ---
            metrics.energy_wh += power_w * dt_h
            metrics.device_switches += switches
            t_min, t_max = self.config.comfort_c[room_id]
            felt = state.temperature_c - self.config.fan_relief_c * action.fan_on
            gap = max(0, felt - t_max, t_min - felt) if occupancy else 0
            target = self.config.target_illuminance_lux[room_id]
            deficit = max(0, target - state.illuminance_lux) if occupancy else 0
            metrics.occupied_steps += int(occupancy)
            metrics.comfort_gap_c += gap
            metrics.light_gap_lux += deficit
            comfort_violation = gap > 0
            if comfort_violation:
                metrics.comfort_violation_steps += 1
            if deficit:
                metrics.illuminance_deficit_steps += 1
            rewards[room_id] = (
                -w["energy"] * (power_w / 10.0)
                - w["comfort"] * gap
                - w["light"] * deficit / target
                - 3 * (action.fan_on and self.quiet)
                - w["switch"] * switches
            )

        self._last_actions = validated
        self._step_index += 1
        truncated = self._step_index >= self.max_steps
        info: dict[str, Any] = {
            "step": self._step_index,
            "scenario_id": self.scenario.scenario_id,
            "power_w": step_power_w,
            "metrics": {room: m.as_dict() for room, m in self._metrics.items()},
        }
        return self._observations(), rewards, False, truncated, info

    def metrics(self) -> dict[str, Any]:
        """累计指标汇总(含两房间合计)。"""
        per_room = {room: m.as_dict() for room, m in self._metrics.items()}
        total = {
            key: round(sum(room[key] for room in per_room.values()), 6)
            for key in next(iter(per_room.values()))
        }
        for row in [total, *per_room.values()]:
            n = row["occupied_steps"]
            row["comfort_violation_rate"] = row["comfort_violation_steps"] / n if n else None
            row["light_deficit_rate"] = row["illuminance_deficit_steps"] / n if n else None
        return {
            "scenario_id": self.scenario.scenario_id,
            "steps": self._step_index,
            "per_room": per_room,
            "total": total,
        }

    # ------------------------------------------------------------- 内部实现

    def _validate_actions(
        self, actions: Mapping[str, DeviceAction | Mapping[str, object]]
    ) -> dict[str, DeviceAction]:
        if not isinstance(actions, Mapping):
            raise InvalidActionError(f"actions 必须是映射,得到 {type(actions).__name__}")
        unknown = set(actions) - set(self.room_ids)
        if unknown:
            raise InvalidActionError(f"未知房间: {sorted(unknown)};合法房间: {list(self.room_ids)}")
        missing = set(self.room_ids) - set(actions)
        if missing:
            raise InvalidActionError(f"缺少房间动作: {sorted(missing)}")
        validated: dict[str, DeviceAction] = {}
        for room_id, value in actions.items():
            action = value if isinstance(value, DeviceAction) else DeviceAction.from_mapping(value)
            try:
                action.validate()
            except InvalidActionError as exc:
                raise InvalidActionError(f"房间 {room_id}: {exc}") from exc
            validated[room_id] = action
        return validated

    def _compose_illuminance(
        self,
        room_id: str,
        state: RoomSimState,
        *,
        noise: bool,
        ambient: float | None = None,
    ) -> float:
        if ambient is None:
            ambient = self.scenario.ambient_illuminance_lux(self._step_index)
        value = ambient + state.light_level * self.config.illuminance_lux_per_level
        if noise:
            value += self._rng.gauss(0, self.config.illuminance_noise_lux)
        return min(self.config.max_lux, max(0.0, value))

    def _observations(self) -> dict[str, RoomObservation]:
        observations: dict[str, RoomObservation] = {}
        t = self._step_index
        for room_id in self.room_ids:
            state = self._states[room_id]
            observations[room_id] = RoomObservation(
                room_id=room_id,
                temperature_c=state.temperature_c,
                relative_humidity_pct=round(state.relative_humidity_pct, 4),
                illuminance_lux=round(state.illuminance_lux, 2),
                occupancy=self.scenario.occupancy(room_id, t),
                step_index=t,
                light_level=state.light_level,
                fan_on=state.fan_on,
                target_lux=self.config.target_illuminance_lux[room_id],
                quiet=self.quiet,
                lux_per_level=self.config.illuminance_lux_per_level,
            )
        return observations
