"""共享局部决策和全屋离散功率分配。"""

import json
from functools import lru_cache
from math import ceil
from pathlib import Path

from algorithms.fairness import minimum_service, service
from algorithms.temporal import scores
from simulator.home import Action, Home
from simulator.scenes import resolve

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


def explain(home, room, requested, action):
    if room.node:
        return "只读设备按回报档位预留功率，不参与自动调整。"
    if room.manual:
        return "已锁定手动设置。切换场景时仍保留该负载，解除接管后才恢复自动。"
    if not room.occupied:
        return f"{home.scene}场景下此区无人，照明和通风关闭。"
    notes = []
    if room.member:
        member = next(p for p in home.members if p.id == room.member)
        notes.append(f"已应用{member.name}的偏好")
    if home.scene == "睡眠":
        notes.append("睡眠时禁止自动开灯")
    elif room.light_w:
        delta = room.target - room.ambient
        notes.append(f"自然光距目标还差 {delta:g} lx" if delta > 0 else "自然光已达标")
    if room.fan_w:
        notes.append("室温超过通风阈值" if room.temp > room.threshold else "室温未超过通风阈值")
    if not room.light_w and not room.fan_w:
        notes.append("未安装可控设备")
    if requested != action:
        freed = room.watts(requested) - room.watts(action)
        notes.append(f"全屋预算 {home.budget} W，综合调度后调低 {freed} W")
    if home.policy == "fair":
        notes.append(f"先保障最低满足率，再按优先级与历史缺口 {room.deficit:.2f} 分配")
    if home.policy == "temporal":
        old = room.previous or Action(level=0, fan=False)
        status = "开" if old.fan else "关"
        notes.append(f"上轮灯 {old.level} 档、风扇{status}，综合舒适度、电耗与切换代价选档")
    return "，".join(notes) + "。"


class OverBudget(ValueError):
    pass


def allocate(rooms, requests, budget, locked, values=None, *, fair=False, sleep=False):
    """每个功率点只保存当前最优前缀，固定负载不可降档。"""
    fixed = sum(r.watts(requests[r.id]) for r in rooms if r.id in locked)
    if fixed > budget:
        raise OverBudget(f"手动与实物负载共 {fixed} W，超过预算，请提高预算或解除接管")
    if not fair and sum(r.watts(requests[r.id]) for r in rooms) <= budget:
        return requests
    active = sorted((r for r in rooms if r.id not in locked), key=lambda r: r.id)
    choices = {
        r.id: [
            a
            for a in candidates(r)
            if a.level <= requests[r.id].level and a.fan <= requests[r.id].fan
        ]
        for r in active
    }
    ratings = {}
    if fair:
        for r in active:
            ratings[r.id] = {}
            for a in choices[r.id]:
                score = service(r, a, sleep)
                ratings[r.id][a.level, a.fan, r.watts(a)] = 1.0 if score is None else score
    floor = minimum_service(ratings, budget - fixed)
    frontier = {0: (0.0, ())}
    for r in active:
        old = r.previous or Action(level=0, fan=False)
        options = []
        for a in choices[r.id]:
            watts = r.watts(a)
            gain = values[r.id][a.level, a.fan] if values and r.id in values else utility(r, a)
            if fair:
                score = ratings[r.id][a.level, a.fan, watts]
                if score < floor:
                    continue
                gain += 0.6 * r.deficit * score
                gain -= 0.12 * ((old.level != a.level) + (old.fan != a.fan))
            options.append((watts, gain, a))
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


def plan(home: Home, devices=None, *, table=None):
    home = resolve(home)
    devices = devices or {}
    values = {}
    requests = {}
    locked = set()
    for r in home.rooms:
        if r.node:
            requests[r.id] = devices[r.node]
        elif r.manual:
            requests[r.id] = r.manual
        else:
            if home.policy == "temporal" and r.occupied:
                q = values[r.id] = scores(r, table)
                requests[r.id] = max(candidates(r), key=lambda a: (q[a.level, a.fan], -r.watts(a)))
            else:
                requests[r.id] = propose(r, home.policy)
            if home.scene == "睡眠":
                requests[r.id].level = 0
            continue
        locked.add(r.id)
    actions = allocate(
        home.rooms,
        requests,
        home.budget,
        locked,
        values,
        fair=home.policy == "fair",
        sleep=home.scene == "睡眠",
    )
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
            else "协同降档"
            if a != want and home.policy == "fair"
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
                occupied=r.occupied,
                target=r.target,
                threshold=r.threshold,
                priority=r.priority,
                reason=reason,
                service=service(r, a, home.scene == "睡眠"),
                explanation=explain(home, r, want, a),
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
