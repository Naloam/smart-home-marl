"""统一策略接口。

所有控制方法(规则基线、独立 Q 学习、QMIX)必须实现 `Policy`,
输出的是**候选动作**:仍需经过 `backend.app.safety` 安全监督器检查后
才能下发执行。策略不得直接操作硬件或 MQTT。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from simulator.state import DeviceAction, RoomObservation


@dataclass(frozen=True)
class ActionWithReason:
    """带解释的候选动作:策略必须说明"为什么"。"""

    room_id: str
    action: DeviceAction
    reason_code: str  # 主原因,取值见 docs/mqtt_protocol.md §8
    reasons: dict[str, str] = field(default_factory=dict)  # 分设备原因

    @property
    def light_level(self) -> int:
        return self.action.light_level

    @property
    def fan_on(self) -> bool:
        return self.action.fan_on


class Policy(ABC):
    """区域智能体策略接口。

    一个 Policy 实例负责一个房间(与 PettingZoo Parallel 语义中的
    "每个智能体一个策略"一致);无状态策略可以被两个房间共享。
    """

    #: 策略版本标识,写入命令与实验 metadata
    version: str

    @property
    @abstractmethod
    def name(self) -> str:
        """策略名称,如 rule_based / independent_q / qmix。"""

    @abstractmethod
    def act(self, observation: RoomObservation) -> ActionWithReason:
        """根据局部观测产生候选动作(必须携带 reason_code)。"""
