"""安全监督器(最小可运行版本)。

对候选动作执行强制检查,优先级从高到低(与 PROJECT_WORKFLOW §8.1 一致,
电气安全由硬件层保证,不在本模块范围):

1. 人工接管:`manual_override_rooms` 中的房间拒绝一切自动动作;
2. 数据有效性:观测年龄超过 `data_max_age_seconds` 的房间拒绝自动动作;
3. 动作合法性:灯光档位 ∈ allowed_light_levels;fan_on 必须是布尔;
4. 共享功率:从已执行功率开始，先处理降载，再按房间顺序批准增载,超出
   `shared_power_limit_w` 的房间被拒绝(先到先得,顺序固定保证可复现)。

每次拒绝都返回明确的 `reason_code` 与说明;本模块不做"降级修改动作",
只做批准/拒绝——降级策略属于后续的仲裁器(G2)。
人工命令不经本接口下发(见 docs/architecture.md 数据流)。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from simulator.state import ROOM_IDS, DeviceAction, InvalidActionError

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SAFETY_CONFIG = REPO_ROOT / "config" / "safety.yaml"

APPROVED = "APPROVED"
REASON_MANUAL_OVERRIDE = "MANUAL_OVERRIDE_ACTIVE"
REASON_STALE_DATA = "STALE_DATA"
REASON_INVALID_LIGHT = "INVALID_LIGHT_LEVEL"
REASON_INVALID_FAN = "INVALID_FAN_STATE"
REASON_SHARED_POWER = "SHARED_POWER_EXCEEDED"


@dataclass(frozen=True)
class SafetyConfig:
    """安全参数,默认从 config/safety.yaml 加载。"""

    room_ids: tuple[str, ...] = ROOM_IDS
    allowed_light_levels: tuple[int, ...] = (0, 1, 2, 3)
    data_max_age_seconds: float = 120.0
    shared_power_limit_w: float = 30.0
    light_power_w: Mapping[int, float] = field(
        default_factory=lambda: {0: 0.0, 1: 4.0, 2: 8.0, 3: 12.0}
    )
    fan_power_w: float = 5.0

    @classmethod
    def from_file(cls, path: Path | str = DEFAULT_SAFETY_CONFIG) -> SafetyConfig:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))["safety"]
        device_power = raw["device_power_w"]
        return cls(
            allowed_light_levels=tuple(int(level) for level in raw["allowed_light_levels"]),
            data_max_age_seconds=float(raw["data_max_age_seconds"]),
            shared_power_limit_w=float(raw["shared_power_limit_w"]),
            light_power_w={int(level): float(w) for level, w in device_power["light"].items()},
            fan_power_w=float(device_power["fan_on"]),
        )


@dataclass(frozen=True)
class SafetyContext:
    """一次联合评估的运行时上下文。"""

    current: Mapping[str, DeviceAction] = field(default_factory=dict)
    manual_override_rooms: frozenset[str] = frozenset()
    data_age_seconds: Mapping[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class SafetyDecision:
    """单房间的裁决结果。"""

    room_id: str
    approved: bool
    reason_code: str
    message: str
    power_w: float


class SafetySupervisor:
    """对联合候选动作做逐房间裁决。"""

    def __init__(self, config: SafetyConfig | None = None) -> None:
        self.config = config if config is not None else SafetyConfig.from_file()

    def power_of(self, action: DeviceAction) -> float:
        return self.config.light_power_w.get(action.light_level, 0.0) + (
            self.config.fan_power_w if action.fan_on else 0.0
        )

    def evaluate(
        self,
        actions: Mapping[str, DeviceAction | Mapping[str, object]],
        context: SafetyContext | None = None,
    ) -> dict[str, SafetyDecision]:
        """按固定顺序检查每个房间的动作,再执行共享功率核算。"""
        context = context if context is not None else SafetyContext()
        unknown = set(actions) - set(self.config.room_ids)
        if unknown:
            raise InvalidActionError(
                f"未知房间: {sorted(unknown)};合法房间: {list(self.config.room_ids)}"
            )

        decisions: dict[str, SafetyDecision] = {}
        current = context.current
        if current and set(current) != set(self.config.room_ids):
            raise InvalidActionError("运行中必须提供全部房间的已执行状态")
        for old in current.values():
            old.validate()
        power = {r: self.power_of(current[r]) if current else 0 for r in self.config.room_ids}
        total = sum(power.values())
        increases = {}
        for room in self.config.room_ids:
            if room not in actions:
                continue
            decision = self._check_single(room, self._coerce(room, actions[room]), context)
            decisions[room] = decision
            if decision.approved:
                delta = decision.power_w - power[room]
                if delta <= 0:
                    total += delta
                else:
                    increases[room] = delta
        for room, delta in increases.items():
            if total + delta > self.config.shared_power_limit_w + 1e-9:
                decisions[room] = SafetyDecision(
                    room,
                    False,
                    REASON_SHARED_POWER,
                    f"总计 {total + delta:g} W，超过 {self.config.shared_power_limit_w:g} W",
                    decisions[room].power_w,
                )
            else:
                total += delta
        return decisions

    # ------------------------------------------------------------- 内部实现

    def _check_single(
        self, room_id: str, action: DeviceAction, context: SafetyContext
    ) -> SafetyDecision:
        if room_id in context.manual_override_rooms:
            return SafetyDecision(
                room_id=room_id,
                approved=False,
                reason_code=REASON_MANUAL_OVERRIDE,
                message="人工接管中,自动动作被拒绝",
                power_w=self.power_of(action),
            )
        age = context.data_age_seconds.get(room_id, 0.0)
        if age > self.config.data_max_age_seconds:
            return SafetyDecision(
                room_id=room_id,
                approved=False,
                reason_code=REASON_STALE_DATA,
                message=f"观测数据年龄 {age:.0f}s 超过阈值 "
                f"{self.config.data_max_age_seconds:.0f}s,禁止依赖过期状态自动动作",
                power_w=self.power_of(action),
            )
        light_valid = (
            type(action.light_level) is int
            and action.light_level in self.config.allowed_light_levels
        )
        if not light_valid:
            return SafetyDecision(
                room_id=room_id,
                approved=False,
                reason_code=REASON_INVALID_LIGHT,
                message=f"灯光档位 {action.light_level!r} 不在 "
                f"{list(self.config.allowed_light_levels)} 内",
                power_w=0.0,
            )
        if not isinstance(action.fan_on, bool):
            return SafetyDecision(
                room_id=room_id,
                approved=False,
                reason_code=REASON_INVALID_FAN,
                message=f"风扇状态 {action.fan_on!r} 必须是布尔值",
                power_w=0.0,
            )
        return SafetyDecision(
            room_id=room_id,
            approved=True,
            reason_code=APPROVED,
            message="通过全部安全检查",
            power_w=self.power_of(action),
        )

    @staticmethod
    def _coerce(room_id: str, value: DeviceAction | Mapping[str, object]) -> DeviceAction:
        if isinstance(value, DeviceAction):
            return value
        # ActionWithReason 等带 .action 字段的对象
        action = getattr(value, "action", None)
        if isinstance(action, DeviceAction):
            return action
        return DeviceAction.from_mapping(value)
