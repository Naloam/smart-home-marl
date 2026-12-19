"""HTTP 路由:/health 与 /api/v1/*。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from backend.app import APP_VERSION
from backend.app.config import Settings, get_settings
from backend.app.schemas.status import (
    EventResponse,
    HealthResponse,
    SystemStatusResponse,
)
from backend.app.services.execution import Command, Cycle
from backend.app.services.history import recent
from backend.app.services.status_service import StatusService

health_router = APIRouter(tags=["health"])
api_router = APIRouter(prefix="/api/v1", tags=["api"])


class EventsResponse(BaseModel):
    events: list[EventResponse]
    note: str


def _status_service(settings: Settings = Depends(get_settings)) -> StatusService:
    return StatusService(settings)


@health_router.get("/health", response_model=HealthResponse)
def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=APP_VERSION,
        data_source="mock" if settings.data_source == "mock" else "device",
    )


@api_router.get("/status", response_model=SystemStatusResponse)
def system_status(
    request: Request, service: StatusService = Depends(_status_service)
) -> SystemStatusResponse:
    gateway = getattr(request.app.state, "gateway", None)
    if gateway:
        return gateway.status()
    return service.get_system_status()


@api_router.post("/commands")
def command(request: Request, cmd: Command):
    gateway = getattr(request.app.state, "gateway", None)
    if not gateway:
        raise HTTPException(503, "未启用硬件控制")
    return gateway.execute(cmd)


@api_router.get("/events", response_model=EventsResponse)
def events(settings: Settings = Depends(get_settings)) -> EventsResponse:
    return EventsResponse(events=recent(), note="仅展示最近 100 条本地事件")


@api_router.post("/commands/cycle")
def cycle(request: Request, data: Cycle):
    gateway = getattr(request.app.state, "gateway", None)
    if not gateway:
        raise HTTPException(503, "未启用硬件控制")
    return gateway.cycle(data.policy)


@api_router.get("/device/metrics")
def metrics(request: Request):
    gateway = getattr(request.app.state, "gateway", None)
    if not gateway:
        raise HTTPException(503, "未启用硬件控制")
    return gateway.metrics()
