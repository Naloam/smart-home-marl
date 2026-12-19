"""Train from sequential rollouts and compare matched trajectories on unseen seeds."""

import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algorithms.adaptive import losses, plan
from algorithms.temporal import GAMMA, PATH, PRICE, SWITCH, bucket, load_table, signals
from experiments.adaptive import sample
from simulator.home import Action

ZERO = {k: [0.0] * 41 for k in ("light", "fan")}


def episode(n, seed, steps=60):
    rng = random.Random(seed)
    home = sample(rng, n)
    for r in home.rooms:
        r.temp = r.threshold + rng.uniform(-1.5, 1.5)
    for _ in range(steps):
        for r in home.rooms:
            if rng.random() < 0.05:
                r.occupied = not r.occupied
            r.ambient = round(min(650, max(0, r.ambient + rng.gauss(0, 24))), 1)
            r.temp = round(min(36, max(16, r.temp + rng.gauss(0, 0.4))), 2)
        yield home


def fit():
    # Sample transitions once. Exogenous occupancy, temperature and daylight are
    # independent of the switch position, so both counterfactual actions are valid.
    bins = defaultdict(list)
    for seed in range(120):
        prev = {}
        for home in episode((2, 4, 6)[seed % 3], seed, 90):
            for r in home.rooms:
                for k, i, gain in signals(r):
                    key = (r.id, k, i)
                    if key in prev:
                        bins[k, prev[key]].append((gain, bucket(gain), r.occupied))
                    if r.occupied:
                        prev[key] = bucket(gain)
                    else:
                        prev.pop(key, None)
    table = ZERO
    # V(s,previous=on)-V(s,previous=off) is the clipped advantage.
    for _ in range(100):
        nxt = {k: list(v) for k, v in ZERO.items()}
        for (kind, b), samples in bins.items():
            total = 0.0
            for gain, j, occupied in samples:
                delta = gain - PRICE + table[kind][j]
                total += max(-SWITCH, min(SWITCH, delta)) if occupied else -SWITCH
            nxt[kind][b] = GAMMA * total / len(samples)
        err = max(abs(x - y) for k in nxt for x, y in zip(nxt[k], table[k], strict=True))
        table = nxt
        if err < 1e-8:
            break
    return dict(
        gamma=GAMMA,
        price=PRICE,
        switch=SWITCH,
        table=table,
        transitions=sum(map(len, bins.values())),
    )


def rollout(n, seed, policy):
    totals = defaultdict(float)
    previous = {}
    occupied = 0
    for h in episode(n, seed):
        h.policy = "temporal" if policy == "myopic" else policy
        for r in h.rooms:
            r.previous = previous.get(r.id, Action(level=0, fan=False))
        output = plan(h, table=ZERO if policy == "myopic" else None)
        assert output["load"] <= h.budget
        totals["wh"] += output["load"] / 60
        for r, row in zip(h.rooms, output["results"], strict=True):
            old, a = r.previous, row["action"]
            changes = abs(a.level - old.level) * r.light_w + (a.fan != old.fan) * r.fan_w
            totals["switches"] += (a.level != old.level) + (a.fan != old.fan)
            previous[r.id] = a
            occupied += r.occupied
            deficit = sum(losses(r, a))
            totals["gap"] += deficit
            totals["cost"] += r.priority * deficit + PRICE * r.watts(a) + SWITCH * changes
    totals["gap"] /= max(1, occupied)
    return totals


def benchmark():
    result = {}
    for policy in ("rule", "vdn", "myopic", "temporal"):
        groups = {}
        for n in (1, 2, 4, 6, 8, 12):
            groups[n] = [rollout(n, seed, policy) for seed in range(9100 + n * 10, 9110 + n * 10)]

        def summary(rows):
            return {k: round(mean(r[k] for r in rows), 5) for k in rows[0]}

        result[policy] = dict(
            mean=summary(sum(groups.values(), [])),
            by_size={k: summary(rows) for k, rows in groups.items()},
        )
    return result


if __name__ == "__main__":
    if "--train" in sys.argv:
        PATH.write_text(json.dumps(fit(), indent=2) + "\n", encoding="utf8")
        load_table.cache_clear()
    print(json.dumps(benchmark(), indent=2))
