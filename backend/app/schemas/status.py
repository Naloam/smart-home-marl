"""状态与健康检查的对外 schema(字段与前端 TypeScript 类型一一对应)。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

RoomId = Literal["living_room", "bedroom"]
DataSource = Literal["mock", "device"]


class HealthResponse(BaseModel):
    status: str = Field(description="健康状态,正常时为 ok")
    version: str
    data_source: DataSource


class RoomStatusResponse(BaseModel):
    room_id: RoomId
    temperature_c: float
    relative_humidity_pct: float
    illuminance_lux: float
    occupancy: bool
    light_level: int = Field(ge=0, le=3)
    fan_on: bool
    data_source: DataSource
    measured_power_w: float | None = None
    last_updated: str = Field(description="ISO 8601 UTC 时间戳")


class SystemStatusResponse(BaseModel):
    system_mode: str = Field(description="automatic / manual / fallback")
    policy_mode: str = Field(description="当前控制策略,如 rule_based(演示)或 none")
    data_source: DataSource
    rooms: list[RoomStatusResponse]


class EventResponse(BaseModel):
    event_id: str
    timestamp: str
    room_id: RoomId | None = None
    type: str
    reason_code: str | None = None
    message: str
    source: DataSource | Literal["system", "simulator"]
