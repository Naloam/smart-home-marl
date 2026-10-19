"""后端运行配置:从环境变量读取,真实设备接入必须显式开启。"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    data_source: str  # "mock" 或 "device"
    backend_host: str
    backend_port: int
    mqtt_enabled: bool
    mqtt_host: str
    mqtt_port: int


def get_settings() -> Settings:
    """读取环境变量;未设置时使用保守默认值(全 Mock、不连 MQTT)。"""
    return Settings(
        data_source=os.environ.get("SMARTHOME_DATA_SOURCE", "mock").lower(),
        backend_host=os.environ.get("SMARTHOME_BACKEND_HOST", "127.0.0.1"),
        backend_port=int(os.environ.get("SMARTHOME_BACKEND_PORT", "8000")),
        mqtt_enabled=os.environ.get("SMARTHOME_MQTT_ENABLED", "false").lower() == "true",
        mqtt_host=os.environ.get("SMARTHOME_MQTT_HOST", "127.0.0.1"),
        mqtt_port=int(os.environ.get("SMARTHOME_MQTT_PORT", "1883")),
    )
