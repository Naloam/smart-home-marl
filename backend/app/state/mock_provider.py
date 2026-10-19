"""Mock 状态提供者:固定演示数据,`data_source` 一律标记为 mock。"""

from __future__ import annotations

from datetime import datetime, timezone

from backend.app.schemas.status import RoomStatusResponse, SystemStatusResponse

_MOCK_ROOMS = [
    RoomStatusResponse(
        room_id="living_room",
        temperature_c=24.6,
        relative_humidity_pct=47.0,
        illuminance_lux=320.0,
        occupancy=True,
        light_level=1,
        fan_on=False,
        data_source="mock",
        last_updated="",
    ),
    RoomStatusResponse(
        room_id="bedroom",
        temperature_c=23.8,
        relative_humidity_pct=51.0,
        illuminance_lux=15.0,
        occupancy=False,
        light_level=0,
        fan_on=False,
        data_source="mock",
        last_updated="",
    ),
]


def build_mock_status() -> SystemStatusResponse:
    now = datetime.now(timezone.utc).isoformat()
    rooms = [room.model_copy(update={"last_updated": now}) for room in _MOCK_ROOMS]
    return SystemStatusResponse(
        system_mode="automatic",
        policy_mode="rule_based",
        data_source="mock",
        rooms=rooms,
    )
