"""V2 household previews are stateless. This router never publishes a command."""

from fastapi import APIRouter, HTTPException, Request

from algorithms.adaptive import OverBudget, plan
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
        for room, row in zip(home.rooms, active["results"], strict=True):
            room.previous = None if room.node else row["action"]
        return dict(home=home, measured=measured, comparison=comparison, **active)
    except OverBudget as exc:
        raise HTTPException(409, str(exc)) from exc
