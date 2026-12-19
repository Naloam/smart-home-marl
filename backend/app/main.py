"""FastAPI 应用入口。

启动::

    uv run uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000

按设计,启动时**不**连接 MQTT Broker、不要求硬件在线;真实接入必须
显式配置(见 backend/app/config.py 与 .env.example)。
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.app import APP_VERSION
from backend.app.api.homes import router as home_router
from backend.app.api.lab import router
from backend.app.api.routes import api_router, health_router
from backend.app.config import get_settings
from backend.app.services.execution import Gateway


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    gateway = None
    if settings.data_source == "device" and settings.mqtt_enabled:
        gateway = Gateway()
        gateway.start(settings)
    app.state.gateway = gateway
    try:
        yield
    finally:
        if gateway:
            gateway.stop()


def create_app() -> FastAPI:
    app = FastAPI(
        lifespan=lifespan,
        title="smart-home-marl backend",
        version=APP_VERSION,
        description="栖衡多户型智能家居仿真与双区域设备实验",
    )
    app.include_router(health_router)
    app.include_router(api_router)
    app.include_router(router)
    app.include_router(home_router)
    dist = Path(__file__).resolve().parents[2] / "frontend/dist"
    if (dist / "index.html").exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="console")
    return app


app = create_app()
