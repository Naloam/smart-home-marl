"""规则控制基线(第一条正式实验路线)。

这是**确定性的可解释规则控制器,不是强化学习**:
不维护 Q 表、不更新参数、不含探索。所有触发条件与档位映射在本文档
与 `RuleBasedConfig` 中显式声明,输出必须携带 `reason_code`。

规则(按房间独立评估):

1. 无人(`occupancy=False`):灯 0 档、风机关 — `ROOM_UNOCCUPIED`;
2. 有人且照度不足:按缺口开灯 — `LOW_ILLUMINANCE`;
   缺口 = 目标照度 - 估计自然光;档位 = 1(缺口 ≤120)/ 2(≤240)/ 3(>240);
3. 有人且照度足够:灯 0 档 — `ILLUMINANCE_SUFFICIENT`;
4. 有人且温度 > 舒适上限:风扇开 — `HIGH_TEMPERATURE`,否则关 — `TEMPERATURE_OK`。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from algorithms.interfaces import ActionWithReason, Policy
from simulator.state import LIGHT_LEVELS, DeviceAction, RoomObservation


@dataclass(frozen=True)
class RuleBasedConfig:
    """规则基线参数(默认与 config/rooms.yaml 的舒适目标一致)。"""

    target_illuminance_lux: dict[str, float] = field(
        default_factory=lambda: {"living_room": 300.0, "bedroom": 200.0}
    )
    comfort_temperature_max_c: float = 28.0


class RuleBasedPolicy(Policy):
    """固定规则基线策略,无状态,可被多个房间共享。"""

    version = "baseline-rule-v2"

    def __init__(self, config: RuleBasedConfig | None = None) -> None:
        self.config = config if config is not None else RuleBasedConfig()

    @property
    def name(self) -> str:
        return "rule_based"

    def act(self, observation: RoomObservation) -> ActionWithReason:
        cfg = self.config
        target_lux = cfg.target_illuminance_lux.get(
            observation.room_id, cfg.target_illuminance_lux["living_room"]
        )

        if not observation.occupancy:
            reasons = {"light": "ROOM_UNOCCUPIED", "fan": "ROOM_UNOCCUPIED"}
            return ActionWithReason(
                room_id=observation.room_id,
                action=DeviceAction(light_level=0, fan_on=False),
                reason_code="ROOM_UNOCCUPIED",
                reasons=reasons,
            )

        # 灯光:按照度缺口升档
        target_lux = observation.target_lux or target_lux
        gap = target_lux - observation.ambient
        if gap > 0:
            if gap > 2 * observation.lux_per_level:
                light_level = 3
            elif gap > observation.lux_per_level:
                light_level = 2
            else:
                light_level = 1
            light_reason = "LOW_ILLUMINANCE"
        else:
            light_level = 0
            light_reason = "ILLUMINANCE_SUFFICIENT"

        # 风扇:温度超过舒适上限
        # 降档后留出噪声裕量，避免在阈值附近反复切换
        if (
            light_level < observation.light_level
            and gap > light_level * observation.lux_per_level - 16
        ):
            light_level = min(observation.light_level, light_level + 1)
        limit = cfg.comfort_temperature_max_c - (0.6 if observation.fan_on else 0)
        fan_on = not observation.quiet and observation.temperature_c > limit
        fan_reason = "HIGH_TEMPERATURE" if fan_on else "TEMPERATURE_OK"

        # 主原因:照明优先于通风(与 reason_code 清单顺序一致)
        primary = light_reason if light_reason == "LOW_ILLUMINANCE" else fan_reason
        if primary == "TEMPERATURE_OK":
            primary = light_reason

        assert light_level in LIGHT_LEVELS  # 规则映射必须落在合法档位内
        return ActionWithReason(
            room_id=observation.room_id,
            action=DeviceAction(light_level=light_level, fan_on=fan_on),
            reason_code=primary,
            reasons={"light": light_reason, "fan": fan_reason},
        )
