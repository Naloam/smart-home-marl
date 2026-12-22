"""V2 household previews are stateless. This router never publishes a command."""

from fastapi import APIRouter, HTTPException, Query, Request

from algorithms.adaptive import OverBudget, plan
from algorithms.fairness import feedback
from algorithms.home_lab import compare
from algorithms.shift import schedule
from simulator.home import PROFILES, Action, Home, advance, example, template

router = APIRouter(prefix="/api/v2")


@router.get("/homes")
def catalog(request: Request):
    return {
        "templates": {n: template(n) for n in (1, 2, 4, 6, 8)},
        "profiles": {k: example(k, k, 0) for k in PROFILES},
        "hardware": request.app.state.gateway is not None,
    }


@router.post("/plan")
def preview(home: Home, request: Request, step: bool = False):
    advance(home, step)
    devices = {}
    measured = {}
    if any(r.node for r in home.rooms):
        gateway = request.app.state.gateway
        if gateway is None:
            raise HTTPException(409, "未启用实物网关，请取消实物映射")
        snapshot = {row["room_id"]: row for row in gateway.status()["rooms"]}
        for r in home.rooms:
            if r.node:
                if r.node not in snapshot:
                    raise HTTPException(503, "等待实物节点上线")
                row = snapshot[r.node]
                devices[r.node] = Action(level=row["light_level"], fan=row["fan_on"])
                r.temp = row["temperature_c"]
                r.ambient = row["illuminance_lux"]
                r.occupied = row["occupancy"]
                measured[r.id] = row.get("measured_power_w")
    try:
        active = plan(home, devices)
        other = "vdn" if home.policy == "rule" else "rule"
        baseline = plan(home.model_copy(update={"policy": other}), devices)
        comparison = {
            "policy": other,
            "load": baseline["load"],
            "changed": [
                a["id"]
                for a, b in zip(active["results"], baseline["results"], strict=True)
                if a["action"] != b["action"]
            ],
        }
        # Feed back the action actually allocated, never the unconstrained request.
        feedback(home, active, step)
        return dict(home=home, measured=measured, comparison=comparison, **active)
    except OverBudget as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/lab/compare")
def compare_policies(
    home: Home,
    minutes: int = Query(30, ge=3, le=60),
    extra: int = Query(5, ge=0, le=100),
    stress: bool = False,
):
    try:
        return compare(home, minutes, extra, stress)
    except (ValueError, OverBudget) as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/lab/shift")
def plan_shift(
    cap: int = Query(3000, ge=1000, le=6000),
    deadline: int = Query(6, ge=2, le=26),
    seed: int = Query(42, ge=0, le=9999),
    valley: int = Query(30, ge=0, le=100),
):
    return schedule(cap, deadline, seed, valley)
