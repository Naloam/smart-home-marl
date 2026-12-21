"""Paired synthetic episodes with an ablation of the deficit term."""

import json
import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algorithms.home_lab import evaluate
from experiments.temporal import episode

POLICIES = ("rule", "floor_only", "fair")


def trial(size, seed, policy):
    def frames():
        for home in episode(size, seed):
            home.policy = "rule" if policy == "rule" else "fair"
            yield home

    return evaluate(frames(), compensate=policy != "floor_only")


def study():
    rows = []
    for n in (2, 4, 6, 8, 12):
        for seed in range(12000 + n * 10, 12010 + n * 10):
            rows.append({
                "size": n, "seed": seed,
                "runs": {p: trial(n, seed, p) for p in POLICIES},
            })
    averages = {}
    for policy in POLICIES:
        averages[policy] = {}
        for key in ("worst", "average", "jain", "wh", "switches"):
            values = [r["runs"][policy][key] for r in rows]
            valid = [v for v in values if v is not None]
            averages[policy][key] = {
                "mean": round(mean(valid), 6) if valid else None, "n": len(valid),
            }
    return {"means": averages, "episodes": rows}


if __name__ == "__main__":
    print(json.dumps(study(), indent=2, allow_nan=False))
