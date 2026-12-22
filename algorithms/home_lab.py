"""Matched, independent v2 policy rollouts and one-step budget counterfactuals."""

from collections.abc import Iterable
from statistics import mean

from algorithms.adaptive import plan
from algorithms.fairness import feedback
from simulator.home import Home, advance


def summary(
    history: dict[str, list[float]], watt_minutes: int, switches: int, peak: int, trace: list[int]
) -> dict:
    averages = [mean(values) for values in history.values() if values]
    squares = sum(v * v for v in averages)
    return {
        "wh": round(watt_minutes / 60, 4),
        "average": mean(averages) if averages else None,
        "worst": min(averages, default=None),
        "jain": sum(averages) ** 2 / (len(averages) * squares) if squares else None,
        "switches": switches,
        "peak": peak,
        "rooms": {k: mean(v) if v else None for k, v in history.items()},
        "trace": trace,
    }


def rollout(source: Home, policy: str, minutes: int, stress: bool) -> dict:
    home = source.model_copy(deep=True)
    home.policy = policy
    for room in home.rooms:
        room.deficit = 0

    def frames():
        for minute in range(minutes):
            advance(home)
            reduced = stress and minutes // 3 <= minute < 2 * minutes // 3
            home.budget = max(1, source.budget // 2) if reduced else source.budget
            yield home

    return evaluate(frames())


def evaluate(frames: Iterable[Home], *, compensate: bool = True) -> dict:
    """Frames update one persistent home in place, including action and deficit feedback."""
    history = {}
    energy = switches = peak = 0
    trace = []
    for home in frames:
        if not compensate:
            for room in home.rooms:
                room.deficit = 0
        result = plan(home)
        if result["load"] > home.budget:
            raise RuntimeError("实际分配超过本轮预算")
        energy += result["load"]
        peak = max(peak, result["load"])
        trace.append(result["load"])
        for room, row in zip(home.rooms, result["results"], strict=True):
            history.setdefault(room.id, [])
            if row["service"] is not None:
                history[room.id].append(row["service"])
            old, new = room.previous, row["action"]
            switches += (old.level if old else 0) != new.level
            switches += (old.fan if old else False) != new.fan
        feedback(home, result, True)
    return summary(history, energy, switches, peak, trace)


def compare(home: Home, minutes: int = 30, extra: int = 5, stress: bool = False) -> dict:
    if any(r.node for r in home.rooms):
        raise ValueError("实验仅接受纯仿真户型，请先解除实物映射")
    if home.budget + extra > 600:
        raise ValueError("追加后的预算不能超过 600 W")
    locked = sum(r.watts(r.manual) for r in home.rooms if r.manual)
    if stress and locked > max(1, home.budget // 2):
        raise ValueError(f"手动负载 {locked} W 超过减半后的预算，请取消中段减半或解除接管")
    snapshot = home.model_copy(deep=True)
    snapshot.policy = "fair"
    for room in snapshot.rooms:
        room.deficit = 0
    before = plan(snapshot)
    snapshot.budget += extra
    after = plan(snapshot)
    changes = []
    for room, a, b in zip(home.rooms, before["results"], after["results"], strict=True):
        changes.append(
            dict(
                id=room.id,
                name=room.name,
                before=a["watts"],
                after=b["watts"],
                old_lux=a["lux"],
                new_lux=b["lux"],
                old_fan=a["action"].fan,
                new_fan=b["action"].fan,
            )
        )
    return {
        "minutes": minutes,
        "stress": stress,
        "budget": home.budget,
        "extra": extra,
        "before": before["load"],
        "after": after["load"],
        "changes": changes,
        "runs": {
            policy: rollout(home, policy, minutes, stress)
            for policy in ("rule", "vdn", "temporal", "fair")
        },
    }
