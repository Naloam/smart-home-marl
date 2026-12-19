"""共享局部决策和全屋离散功率分配。"""

import json
from functools import lru_cache
from math import ceil
from pathlib import Path

from simulator.home import Action, Home

WEIGHTS = Path(__file__).with_name("adaptive_weights.json")


def candidates(room):
    return [
        Action(level=level, fan=fan)
        for level in range(4 if room.light_w else 1)
        for fan in ([False, True] if room.fan_w else [False])
    ]


def losses(r, a):
    if not r.occupied:
        return 0.0, 0.0
    light = max(0, 1 - r.lux(a.level) / r.target) if r.light_w else 0.0
    heat = min(1, max(0, (r.temp - r.threshold) / 2)) if r.fan_w and not a.fan else 0.0
    return light, heat


def utility(r, a):
    light, heat = losses(r, a)
    return -r.priority * (light + heat) - 0.003 * r.watts(a)


def features(r, a):
    return [
        float(r.occupied),
        min(2, r.ambient / r.target),
        min(2, r.lux_step * a.level / r.target),
        max(-1, min(2, (r.temp - r.threshold) / 2)),
        float(a.fan),
        float(bool(r.fan_w)),
        float(bool(r.light_w)),
        r.priority / 5,
        r.watts(a) / 50,
    ]


@lru_cache(maxsize=1)
def weights():
    return json.loads(WEIGHTS.read_text(encoding="utf8"))


def value(room, action):
    x = features(room, action)
    for matrix, bias in weights():
        x = [
            b + sum(v * w for v, w in zip(x, row, strict=True))
            for row, b in zip(matrix, bias, strict=True)
        ]
        if len(x) > 1:
            x = [max(0, y) for y in x]
    return x[0]


def propose(r, policy):
    if not r.occupied:
        return Action(level=0, fan=False)
    if policy == "vdn":
        return max(candidates(r), key=lambda a: (value(r, a), -r.watts(a)))
    return Action(
        level=min(3, max(0, ceil((r.target - r.ambient) / r.lux_step))) if r.light_w else 0,
        fan=bool(r.fan_w and r.temp > r.threshold),
    )


class OverBudget(ValueError):
    pass


def allocate(rooms, requests, budget, locked):
    """每个功率点只保存当前最优前缀，固定负载不可降档。"""
    fixed = sum(r.watts(requests[r.id]) for r in rooms if r.id in locked)
    if fixed > budget:
        raise OverBudget(f"手动与实物负载共 {fixed} W，超过预算，请提高预算或解除接管")
    if sum(r.watts(requests[r.id]) for r in rooms) <= budget:
        return requests
    frontier = {0: (0.0, ())}
    for r in sorted((r for r in rooms if r.id not in locked), key=lambda r: r.id):
        want = requests[r.id]
        options = [
            (r.watts(a), utility(r, a), a)
            for a in candidates(r)
            if a.level <= want.level and a.fan <= want.fan
        ]
        nxt = {}
        for used, (score, path) in frontier.items():
            for watts, gain, act in options:
                total = used + watts
                if total + fixed > budget:
                    continue
                if total not in nxt or score + gain > nxt[total][0]:
                    nxt[total] = (score + gain, (*path, (r.id, act)))
        frontier = nxt
    best = max(frontier, key=lambda w: (frontier[w][0], -w))
    return {**requests, **dict(frontier[best][1])}


def plan(home: Home, devices=None):
    devices = devices or {}
    requests = {}
    locked = set()
    for r in home.rooms:
        if r.node:
            requests[r.id] = devices[r.node]
        elif r.manual:
            requests[r.id] = r.manual
        else:
            requests[r.id] = propose(r, home.policy)
            continue
        locked.add(r.id)
    actions = allocate(home.rooms, requests, home.budget, locked)
    results = []
    for r in home.rooms:
        a, want = actions[r.id], requests[r.id]
        if a not in candidates(r) or (r.id in locked and a != want):
            raise RuntimeError("设备能力或接管约束失效")
        reason = (
            "实物只读"
            if r.node
            else "手动锁定"
            if r.manual
            else "预算降档"
            if a != want
            else "无人待机"
            if not r.occupied
            else "照明与通风"
            if a.level and a.fan
            else "补充照明"
            if a.level
            else "开启通风"
            if a.fan
            else "保持关闭"
        )
        results.append(
            dict(
                id=r.id,
                reason=reason,
                requested=want,
                action=a,
                lux=round(r.ambient if r.node else r.lux(a.level), 1),
                watts=r.watts(a),
                demand=r.watts(want),
            )
        )
    load = sum(row["watts"] for row in results)
    if load > home.budget:
        raise RuntimeError("功率校验失败")
    return dict(results=results, load=load, demand=sum(row["demand"] for row in results))
