"""预定义场景:初始状态、占用调度与室外扰动序列。

每个场景有唯一 `scenario_id`;场景集合的扩充需要升版本并在
`docs/experiment_protocol.md` 登记。当前为首批 3 个示例场景,
完整 20 组场景集见实验协议(G1 任务)。
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field


def _daily_sun(t_minutes: int) -> float:
    """白天 6-18 点正弦日照系数(峰值 1.0),夜间 0。"""
    hour = (t_minutes / 60.0) % 24.0
    if 6.0 <= hour <= 18.0:
        return math.sin(math.pi * (hour - 6.0) / 12.0)
    return 0.0


@dataclass(frozen=True)
class Scenario:
    """一个可复现的仿真场景。

    - initial: 每房间初始温度/湿度/设备档位;
    - occupancy_schedule: 每房间的占用序列(按步索引,越界取末值);
    - outdoor_temperature_c / outdoor_humidity_pct / ambient_illuminance_lux:
      室外/环境扰动,均为步索引的确定函数(不含随机性)。
    """

    scenario_id: str
    description: str
    initial: Mapping[str, Mapping[str, float | int | bool]]
    occupancy_schedule: Mapping[str, Sequence[bool]]
    outdoor_temperature_c: Callable[[int], float]
    outdoor_humidity_pct: Callable[[int], float]
    ambient_illuminance_lux: Callable[[int], float]
    scenario_set_version: str = "v0"
    notes: tuple[str, ...] = field(default_factory=tuple)

    def occupancy(self, room_id: str, step: int) -> bool:
        schedule = self.occupancy_schedule[room_id]
        return bool(schedule[min(step, len(schedule) - 1)])


def _normal_day() -> Scenario:
    steps = 1440  # 24h, 每步 60s
    living = [8 * 60 <= t < 22 * 60 for t in range(steps)]
    bedroom = [not occupied for occupied in living]
    return Scenario(
        scenario_id="normal_day",
        description="正常一天:白天客厅有人,夜间卧室有人,日间自然光照变化",
        initial={
            "living_room": {"temperature_c": 25.0, "relative_humidity_pct": 50.0},
            "bedroom": {"temperature_c": 24.0, "relative_humidity_pct": 55.0},
        },
        occupancy_schedule={"living_room": living, "bedroom": bedroom},
        outdoor_temperature_c=lambda t: 22.0 + 6.0 * _daily_sun(t),
        outdoor_humidity_pct=lambda t: 60.0,
        ambient_illuminance_lux=lambda t: 20.0 + 480.0 * _daily_sun(t),
    )


def _sudden_occupancy() -> Scenario:
    steps = 240  # 4h 傍晚片段
    living = [t >= 10 for t in range(steps)]  # 第 10 步起有人进入
    bedroom = [False] * steps
    return Scenario(
        scenario_id="sudden_occupancy",
        description="傍晚低照度下,客厅从无人突变为有人(考察照明响应)",
        initial={
            "living_room": {"temperature_c": 25.5, "relative_humidity_pct": 52.0},
            "bedroom": {"temperature_c": 25.0, "relative_humidity_pct": 54.0},
        },
        occupancy_schedule={"living_room": living, "bedroom": bedroom},
        outdoor_temperature_c=lambda t: 26.0,
        outdoor_humidity_pct=lambda t: 65.0,
        ambient_illuminance_lux=lambda t: 15.0,
        notes=("评价重点:占用变化后的开灯延迟与档位合理性",),
    )


def _hot_afternoon() -> Scenario:
    steps = 360  # 6h 午后高温
    occupied = [True] * steps
    return Scenario(
        scenario_id="hot_afternoon",
        description="午后高温,两房间均有人(考察风扇降温与舒适度违约)",
        initial={
            "living_room": {"temperature_c": 29.0, "relative_humidity_pct": 58.0},
            "bedroom": {"temperature_c": 28.5, "relative_humidity_pct": 60.0},
        },
        occupancy_schedule={"living_room": occupied, "bedroom": occupied},
        outdoor_temperature_c=lambda t: 33.0,
        outdoor_humidity_pct=lambda t: 70.0,
        ambient_illuminance_lux=lambda t: 400.0,
        notes=("评价重点:高温下的舒适度违约步数与能耗权衡",),
    )


_REGISTRY: dict[str, Scenario] = {
    scenario.scenario_id: scenario
    for scenario in (_normal_day(), _sudden_occupancy(), _hot_afternoon())
}


def get_scenario(scenario_id: str) -> Scenario:
    """按 ID 取场景;未知 ID 报错并列出可用场景。"""
    try:
        return _REGISTRY[scenario_id]
    except KeyError as exc:
        raise KeyError(
            f"未知场景 ID: {scenario_id};可用场景: {sorted(_REGISTRY)}"
        ) from exc


def list_scenarios() -> list[str]:
    return sorted(_REGISTRY)
