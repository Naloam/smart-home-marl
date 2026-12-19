"""仿真域模型:动作、观测与非法动作异常。

动作语义与真实硬件一致:
- 灯光 light_level ∈ {0, 1, 2, 3}(0 为关闭,3 为最亮);
- 风扇 fan_on ∈ {True, False}。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

LIGHT_LEVELS = (0, 1, 2, 3)
ROOM_IDS = ("living_room", "bedroom")


class InvalidActionError(ValueError):
    """动作非法:未知房间、缺字段、档位/状态超出范围等。"""


@dataclass(frozen=True)
class DeviceAction:
    """一个房间的设备动作(不包含原因,原因由策略层附带)。"""

    light_level: int
    fan_on: bool

    @classmethod
    def from_mapping(cls, value: Mapping[str, object]) -> DeviceAction:
        if not isinstance(value, Mapping):
            raise InvalidActionError(f"动作必须是 DeviceAction 或映射,得到 {type(value).__name__}")
        try:
            light_level = value["light_level"]
            fan_on = value["fan_on"]
        except KeyError as exc:  # 缺字段
            raise InvalidActionError(f"动作缺少字段: {exc}") from exc
        return cls(light_level=light_level, fan_on=fan_on)

    def validate(self) -> None:
        # bool 是 int 的子类,必须先排除,防止 True 被当作合法档位
        if isinstance(self.light_level, bool) or not isinstance(self.light_level, int):
            raise InvalidActionError(f"light_level 必须是整数,得到 {self.light_level!r}")
        if self.light_level not in LIGHT_LEVELS:
            raise InvalidActionError(
                f"light_level 必须是 {LIGHT_LEVELS} 之一,得到 {self.light_level}"
            )
        if not isinstance(self.fan_on, bool):
            raise InvalidActionError(f"fan_on 必须是布尔值,得到 {self.fan_on!r}")


@dataclass(frozen=True)
class RoomObservation:
    """一个房间的局部观测(区域智能体可见的信息)。"""

    room_id: str
    temperature_c: float
    relative_humidity_pct: float
    illuminance_lux: float
    occupancy: bool
    step_index: int = 0
    light_level: int = 0
    fan_on: bool = False
    target_lux: float | None = None
    quiet: bool = False
    lux_per_level: float = 120

    @property
    def ambient(self) -> float:
        return max(0, self.illuminance_lux - self.light_level * self.lux_per_level)


@dataclass
class RoomSimState:
    """仿真内部物理状态(含设备实际档位与合成照度)。"""

    temperature_c: float
    relative_humidity_pct: float
    light_level: int
    fan_on: bool
    illuminance_lux: float = 0.0
