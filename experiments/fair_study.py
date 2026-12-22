"""Paired synthetic episodes with an ablation of the deficit term."""

import json
import platform
import subprocess
import sys
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algorithms.home_lab import evaluate
from experiments.temporal import episode

POLICIES = ("rule", "floor_only", "fair")


def trial(size: int, seed: int, policy: str) -> dict:
    def frames():
        for home in episode(size, seed):
            home.policy = "rule" if policy == "rule" else "fair"
            yield home

    return evaluate(frames(), compensate=policy != "floor_only")


def study() -> dict:
    rows = []
    for n in (2, 4, 6, 8, 12):
        for seed in range(12000 + n * 10, 12010 + n * 10):
            rows.append(
                {
                    "size": n,
                    "seed": seed,
                    "runs": {p: trial(n, seed, p) for p in POLICIES},
                }
            )
    averages = {}
    for policy in POLICIES:
        averages[policy] = {}
        for key in ("worst", "average", "jain", "wh", "switches"):
            values = [r["runs"][policy][key] for r in rows]
            valid = [v for v in values if v is not None]
            averages[policy][key] = {
                "mean": round(mean(valid), 6) if valid else None,
                "n": len(valid),
            }
    return {"means": averages, "episodes": rows}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    start = datetime.now(UTC)
    result = study()
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=root))
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = None, None
    out = root / "experiments/results" / start.strftime("fair-%Y%m%dT%H%M%S%fZ")
    out.mkdir(parents=True, exist_ok=False)
    metadata = dict(
        commit=commit,
        dirty=dirty,
        started=start.isoformat(),
        finished=datetime.now(UTC).isoformat(),
        policies=POLICIES,
        version="fair-v1.1",
        mode="evaluation",
        scenario="temporal-v1",
        python=platform.python_version(),
        pydantic=version("pydantic"),
        machine=[platform.system(), platform.machine()],
        seeds=[r["seed"] for r in result["episodes"]],
    )
    config = dict(minutes=60, watts_per_room=6, sizes=[2, 4, 6, 8, 12], seeds_per_size=10)
    for key, data in (("config", config), ("metadata", metadata), ("metrics", result)):
        (out / f"{key}.json").write_text(
            json.dumps(data, indent=2, allow_nan=False), encoding="utf8"
        )
    print(out, file=sys.stderr)
    print(json.dumps(result, indent=2, allow_nan=False))
