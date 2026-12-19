"""Shared one-step value decomposition. No hardware writes or historical data."""

import json
import random
import sys
from pathlib import Path
from statistics import mean
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algorithms.adaptive import WEIGHTS, candidates, features, losses, plan, utility, weights
from simulator.home import PROFILES, Home, example


def sample(rng, n):
    rooms = []
    for i in range(n):
        room = example(rng.choice(list(PROFILES)), f"区域{i}", i)
        room.target = rng.randint(50, 550)
        room.area = rng.randint(5, 35)
        room.temp = rng.uniform(22, 32)
        room.ambient = rng.uniform(0, room.target * 1.2)
        room.occupied = rng.random() < 0.8
        room.priority = rng.randint(1, 5)
        room.light_w = rng.choice([0, 2, 3, 4, 5])
        room.fan_w = rng.choice([0, 4, 5, 8])
        rooms.append(room)
    return Home(rooms=rooms, budget=n * 6)


def train():
    import torch
    from torch import nn

    torch.manual_seed(42)
    torch.set_num_threads(2)
    rng = random.Random(42)
    net = nn.Sequential(nn.Linear(9, 32), nn.ReLU(), nn.Linear(32, 16), nn.ReLU(), nn.Linear(16, 1))
    optimizer = torch.optim.Adam(net.parameters(), lr=0.004)
    pools = {}
    for n in (2, 4, 6):
        x, y = [], []
        for _ in range(4000):
            rooms = sample(rng, n).rooms
            pairs = [(r, rng.choice(candidates(r))) for r in rooms]
            x.append([features(*pair) for pair in pairs])
            y.append([utility(*pair) for pair in pairs])
        pools[n] = torch.tensor(x), torch.tensor(y)
    for _i in range(3600):
        x, y = pools[rng.choice(list(pools))]
        idx = torch.randint(len(x), (128,))
        delta = net(x[idx]).squeeze(-1) - y[idx]
        # Terminal team reward plus auxiliary local supervision.
        loss = delta.sum(1).square().mean() + delta.square().mean()
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
    WEIGHTS.write_text(
        json.dumps([[m.weight.tolist(), m.bias.tolist()] for m in net if isinstance(m, nn.Linear)]),
        encoding="utf8",
    )
    weights.cache_clear()


def benchmark(count=100):
    report = []
    for n in (1, 2, 4, 6, 8, 12):
        rng = random.Random(2027 + n)
        cases = [sample(rng, n) for _ in range(count)]
        for policy in ("rule", "vdn"):
            times, load, deficit, scores = [], [], [], []
            for h in cases:
                h.policy = policy
                start = perf_counter()
                result = plan(h)
                times.append((perf_counter() - start) * 1000)
                assert result["load"] <= h.budget
                load.append(result["load"])
                for r, row in zip(h.rooms, result["results"], strict=True):
                    scores.append(utility(r, row["action"]))
                    if r.occupied:
                        deficit.append(sum(losses(r, row["action"])))
            report.append(
                dict(
                    rooms=n,
                    policy=policy,
                    samples=count,
                    mean_w=round(mean(load), 3),
                    mean_deficit=round(mean(deficit), 4),
                    mean_utility=round(mean(scores), 4),
                    p95_ms=round(sorted(times)[(95 * count - 1) // 100], 3),
                )
            )
    return report


if __name__ == "__main__":
    if "--train" in sys.argv:
        train()
    print(json.dumps(benchmark(), indent=2))
