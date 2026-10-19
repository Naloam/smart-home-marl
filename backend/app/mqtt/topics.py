"""MQTT Topic 常量与校验(docs/mqtt_protocol.md 的唯一代码出处)。"""

from __future__ import annotations

SCHEMA_VERSION = "1.0"

TELEMETRY = "home/v1/{room}/telemetry"
STATE = "home/v1/{room}/state"
CMD = "home/v1/{room}/cmd"
ACK = "home/v1/{room}/ack"
SYSTEM_HEARTBEAT = "home/v1/system/heartbeat"
SYSTEM_EVENT = "home/v1/system/event"

ALLOWED_ROOMS = ("living_room", "bedroom")


def validate_room(room: str) -> str:
    if room not in ALLOWED_ROOMS:
        raise ValueError(f"非法房间 {room!r};第一版仅支持 {list(ALLOWED_ROOMS)}")
    return room


def topic_for(template: str, room: str) -> str:
    return template.format(room=validate_room(room))
