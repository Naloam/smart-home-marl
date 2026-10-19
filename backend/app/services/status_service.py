"""状态服务:当前唯一实现是 Mock 提供者。

`data_source == "device"` 的真实接入是 G3 任务;在此之前请求 device 模式
会显式报 501,而不是悄悄退回 Mock(不得把模拟数据伪装成真实硬件数据)。
"""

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
                detail="真实设备接入尚未实现(阶段 G3);请使用 SMARTHOME_DATA_SOURCE=mock",
            )
        return build_mock_status()
