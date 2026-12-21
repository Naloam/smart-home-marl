"""多户型仿真快照。环境值只表示室外光进入后的室内底照度和室温。"""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Action(Strict):
    level: int = Field(ge=0, le=3)
    fan: bool


class Member(Strict):
    id: str = Field(pattern=r"^m_[a-z0-9]{1,24}$")
    name: str = Field(min_length=1, max_length=12)
    lux_bias: int = Field(ge=-150, le=150)
    heat_bias: int = Field(ge=-5, le=5)


class Room(Strict):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")
    name: str = Field(min_length=1, max_length=16)
    kind: Literal["客厅", "卧室", "书房", "厨房", "餐厅", "走廊", "其他"]
    area: int = Field(ge=3, le=100)
    target: int = Field(ge=30, le=600)
    threshold: int = Field(ge=16, le=35)
    priority: int = Field(ge=1, le=5)
    light_w: int = Field(ge=0, le=10, description="每档功率，0 表示无灯")
    fan_w: int = Field(ge=0, le=20)
    occupied: bool
    ambient: float = Field(ge=0, le=200000)
    temp: float = Field(ge=-40, le=85)
    manual: Action | None = None
    node: Literal["living_room", "bedroom"] | None = None
    member: str | None = None
    deficit: float = Field(default=0, ge=0, le=10, allow_inf_nan=False)
    previous: Action | None = None

    @model_validator(mode="after")
    def compatible(self) -> Self:
        if self.node and (self.manual or not self.light_w or not self.fan_w):
            raise ValueError("实物镜像需要灯和风扇且不允许手动控制")
        if self.manual and (
            (not self.light_w and self.manual.level) or (not self.fan_w and self.manual.fan)
        ):
            raise ValueError("接管动作与设备不匹配")
        return self

    @property
    def lux_step(self):
        # 简化均匀照明模型，实际演示需标定。
        return 450 * self.light_w / self.area

    def watts(self, action: Action):
        return action.level * self.light_w + self.fan_w * action.fan

    def lux(self, level):
        return self.ambient + self.lux_step * level


class Home(Strict):
    rooms: list[Room] = Field(min_length=1, max_length=12)
    budget: int = Field(ge=1, le=600)
    policy: Literal["rule", "vdn", "temporal", "fair"] = "rule"
    scene: Literal["日常", "回家", "阅读", "观影", "睡眠", "离家"] = "日常"
    members: list[Member] = Field(default_factory=list, max_length=8)
    minute: int = Field(ge=0, lt=1440, default=1080)
    daylight: bool = False

    @model_validator(mode="after")
    def unique(self) -> Self:
        ids = {p.id for p in self.members}
        if len(ids) != len(self.members) or len({p.name for p in self.members}) != len(ids):
            raise ValueError("成员名称和标识必须唯一")
        if any(r.member is not None and r.member not in ids for r in self.rooms):
            raise ValueError("成员不存在")
        assigned = [r.member for r in self.rooms if r.member]
        if len(assigned) != len(set(assigned)):
            raise ValueError("同一位成员只能在一个房间")
        for field in ("id", "name", "node"):
            values = [v for r in self.rooms if (v := getattr(r, field)) is not None]
            if len(set(values)) != len(values):
                raise ValueError("房间标识、名称及实物映射必须分别唯一")
        return self


# 面积、照度、通风阈值、优先级、每档灯功率、风扇功率
PROFILES = {
    "客厅": (20, 300, 28, 3, 4, 5),
    "卧室": (14, 150, 27, 2, 3, 5),
    "书房": (12, 400, 27, 5, 4, 5),
    "厨房": (9, 280, 26, 4, 3, 8),
    "餐厅": (12, 200, 28, 2, 3, 5),
    "走廊": (6, 80, 28, 1, 2, 0),
    "其他": (10, 200, 28, 2, 3, 5),
}


def example(kind, name, index):
    area, target, threshold, priority, light, fan = PROFILES[kind]
    return Room(
        id=f"room_{index}",
        name=name,
        kind=kind,
        area=area,
        target=target,
        threshold=threshold,
        priority=priority,
        light_w=light,
        fan_w=fan,
        occupied=index % 5 != 4,
        temp=30 - index % 4,
        ambient=40 + 20 * (index % 3),
    )


def template(size):
    layout = [
        ("客厅", "客厅"),
        ("卧室", "主卧"),
        ("书房", "书房"),
        ("厨房", "厨房"),
        ("卧室", "次卧"),
        ("餐厅", "餐厅"),
        ("走廊", "走廊"),
        ("卧室", "客房"),
    ]
    if size == 1:
        layout = [("卧室", "公寓")]
    return Home(
        rooms=[example(k, n, i) for i, (k, n) in enumerate(layout[:size])],
        budget=15 if size == 1 else 8 * size,
    )


def advance(home: Home, step: bool = True):
    """按模拟时钟更新日照。通风只提供体感改善。"""
    if step:
        home.minute = (home.minute + 1) % 1440
    if home.daylight:
        for r in home.rooms:
            if not r.node:
                r.ambient = round(
                    max(0, 1 - abs(home.minute - 720) / 420) * min(600, r.area * 28), 1
                )
