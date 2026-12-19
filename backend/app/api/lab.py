from collections import OrderedDict
from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from algorithms.registry import available
from backend.app.schemas.status import RoomId
from backend.app.services.history import prefs, record
from simulator.episode import FAULTS, NAMES, POLICIES, Episode
from simulator.scenarios import get_scenario, list_scenarios
from simulator.state import DeviceAction

router = APIRouter(prefix="/api/v1")
runs = OrderedDict()
lock = Lock()


class Preferences(BaseModel):
    fan_mode: Literal["auto", "off", "occupied"] = "auto"
    quiet_start: int = Field(default=0, ge=0, le=1439)
    quiet_end: int = Field(default=0, ge=0, le=1440)
    enabled: bool
    living_room: int = Field(ge=100, le=400)
    bedroom: int = Field(ge=100, le=400)


@router.get("/preferences")
def preferences():
    return prefs()


@router.put("/preferences")
def save_preferences(data: Preferences):
    result = prefs(data.model_dump(exclude_unset=True))
    record("偏好更新", "已保存照度、通风与静音设置")
    return result


class Setup(BaseModel):
    scenario: str = "evening"
    seed: int = Field(default=42, ge=0, le=99999)
    mode: Literal["cooperative", "rule_based", "timer", "independent_q", "qmix"] = "cooperative"
    limit: int = Field(default=30, ge=17, le=30)
    targets: Preferences | None = None

    def build(self, mode=None):
        if self.scenario not in list_scenarios():
            raise HTTPException(422, "未知场景")
        if (mode or self.mode) not in POLICIES | available():
            raise HTTPException(422, "请先训练此策略")
        p = self.targets
        return Episode(
            self.scenario,
            self.seed,
            mode or self.mode,
            self.limit,
            fan_mode=p.fan_mode if p else "auto",
            quiet_window=(p.quiet_start, p.quiet_end) if p else (0, 0),
            targets=(p.living_room, p.bedroom) if p and p.enabled else None,
        )


class Override(BaseModel):
    model_config = ConfigDict(strict=True)
    room: RoomId
    level: int = Field(ge=0, le=3)
    fan: bool
    minutes: int = Field(ge=0, le=120)


class Advance(BaseModel):
    count: int = Field(default=1, ge=1, le=60)
    override: Override | None = None


@router.get("/lab")
def catalog(request: Request):
    return dict(
        scenarios=[
            dict(id=k, title=s.title, focus=s.notes[0], duration=s.duration, split=s.split)
            for k in list_scenarios()
            if (s := get_scenario(k))
        ],
        modes=POLICIES | available(),
        hardware=getattr(request.app.state, "gateway", None) is not None,
        preferences=prefs(),
    )


def advance(key, ep, request):
    if ep.t >= ep.scene.duration:
        raise HTTPException(409, "已完成，请重新运行")
    cmd = request.override
    if cmd:
        fault, start, end = ep.scene.fault
        if (
            cmd.room == "bedroom"
            and cmd.minutes
            and start <= ep.t < end
            and fault in ("missing", "stale", "offline", "disconnect", "timeout", "abnormal")
        ):
            record("安全拦截", "卧室故障期间不可接管", room=cmd.room)
            raise HTTPException(409, "卧室状态不可确认，请等待故障恢复")
        if cmd.minutes:
            a = DeviceAction(cmd.level, cmd.fan)
            fixed = sum(
                ep.safety.power_of(old)
                for r, (old, end) in ep.manual.items()
                if end > ep.t and r != cmd.room
            )
            if fixed + ep.safety.power_of(a) > ep.limit:
                record("安全拦截", "手动设置超过共享预算", room=cmd.room)
                raise HTTPException(409, "两项手动设置超过预算，请先解除另一房间接管")
            ep.manual[cmd.room] = (a, ep.t + cmd.minutes)
        else:
            ep.manual.pop(cmd.room, None)
        record("手动", NAMES[cmd.room] + ("接管" if cmd.minutes else "恢复自动"))
    frames = []
    for _ in range(min(request.count, ep.scene.duration - ep.t)):
        frame = ep.step()
        signature = (
            frame["fault"],
            frame["conflict"],
            tuple((r["level"], r["fan"], r["reason"]) for r in frame["rooms"]),
        )
        if getattr(ep, "last", None) != signature:
            kind = FAULTS.get(frame["fault"]) or ("功率冲突" if frame["conflict"] else "状态变更")
            record(
                kind,
                f"{ep.scene.title} · 第 {ep.t} 分钟 · "
                + " / ".join(f"{r['name']}{r['reason']} {r['power']:g} W" for r in frame["rooms"]),
            )
            for row in frame["rooms"]:
                if row["decision"] != "APPROVED":
                    record("安全拦截", row["name"] + " · " + row["decision"], room=row["id"])
        ep.last = signature
        frames.append(frame)
    return dict(id=key, frames=frames, metrics=ep.metrics())


@router.post("/lab/start")
def start(data: Setup):
    with lock:
        key = uuid4().hex
        ep = data.build()
        runs[key] = ep
        if len(runs) > 32:
            runs.popitem(last=False)
        record("场景启动", ep.scene.title + " · " + (POLICIES | available())[ep.mode])
        return advance(key, ep, Advance())


@router.post("/lab/{key}/step")
def step(key: str, data: Advance):
    with lock:
        if key not in runs:
            raise HTTPException(404, "会话已过期，请重新运行")
        runs.move_to_end(key)
        return advance(key, runs[key], data)


@router.post("/lab/compare")
def compare(data: Setup):
    results = []
    for mode, name in (POLICIES | available()).items():
        ep = data.build(mode)
        for _ in range(ep.scene.duration):
            ep.step()
        results.append(dict(mode=mode, name=name, **ep.metrics()))
    return results
