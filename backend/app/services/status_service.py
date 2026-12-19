"""Mock 状态与未启用 MQTT 的设备模式。"""

from __future__ import annotations

from fastapi import HTTPException

from backend.app.config import Settings
from backend.app.schemas.status import SystemStatusResponse
from backend.app.state.mock_provider import build_mock_status


class StatusService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def get_system_status(self) -> SystemStatusResponse:
        if self._settings.data_source == "device":
            raise HTTPException(
                status_code=501,
                detail="设备模式还需启用 SMARTHOME_MQTT_ENABLED",
            )
        return build_mock_status()
