"""固定训练日程和评估扰动，比较训练种子间差异及两组消融。"""

import argparse
import csv
import gzip
import json
import shutil
import statistics
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from algorithms.independent_q import IndependentQ
from experiments.train import train
from simulator.episode import POLICIES, Episode
from simulator.scenarios import MANIFEST, get_scenario, list_scenarios

LEARNED = ("independent_q", "qmix", "local_only", "no_switch")
FIELDS = (
    "energy_wh",
    "comfort_violation_rate",
    "light_deficit_rate",
    "device_switches",
    "reward",
    "conflicts",
    "rejected",
    "adjusted",
    "peak",
)
SEEDS = (41, 42, 43, 44, 45)
EVAL_SEEDS = tuple(range(5))


def run(task):
    base, mode, seed, config = task
    path = base / f"{mode}-{seed}"
    policy = None
    if mode in LEARNED:
        algo = "independent_q" if mode == "independent_q" else "qmix"
        train(
            algo,
            config["episodes"],
            seed,
            path,
            variant=mode if mode != algo else "standard",
            matched=True,
            commit=config["commit"],
        )
        if algo == "qmix":
            from algorithms.qmix import QMix

            policy = QMix.load(path / "policy.pt")
        else:
            policy = IndependentQ.load(path / "policy.json")
    else:
        path.mkdir()
    rows = []
    with gzip.open(path / "events.jsonl.gz", "wt", encoding="utf8", compresslevel=1) as stream:
        for key in list_scenarios():
            scene = get_scenario(key)
            for env_seed in EVAL_SEEDS:
                e = Episode(key, env_seed, mode, policy=policy)
                tag = dict(
                    mode=mode, train_seed=seed, scenario=key, split=scene.split, seed=env_seed
                )
                for _ in range(scene.duration):
                    frame = e.step()
                    stream.write(json.dumps({**tag, **frame}, ensure_ascii=False) + "\n")
                rows.append({**tag, **e.metrics()})
    print(path.name, len(rows), flush=True)
    return rows


def summarize(rows):
    summary = []
    for mode in (*POLICIES, *LEARNED):
        samples = [r for r in rows if r["mode"] == mode and r["split"] == "test"]
        seeds = SEEDS if mode in LEARNED else (None,)
        if not samples:
            continue
        item = dict(mode=mode, n=len(samples), models=len(seeds) if mode in LEARNED else 0)
        for key in FIELDS:
            # 相同权重汇总每个训练种子，再估算训练重复间波动。
            means = [
                statistics.mean(
                    r[key] for r in samples if r["train_seed"] == seed and r[key] is not None
                )
                for seed in seeds
            ]
            sd = statistics.stdev(means) if len(means) > 1 else None
            item[key] = dict(
                mean=statistics.mean(means),
                sd=sd,
                half95=2.776 * sd / len(means) ** 0.5 if sd is not None else None,
                by_model=means,
            )
        summary.append(item)
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=4)
    p.add_argument(
        "--out",
        type=Path,
        default=ROOT / "experiments/results" / datetime.now(UTC).strftime("study-%Y%m%d-%H%M%S"),
    )
    args = p.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    config = dict(
        episodes=96,
        training_seeds=SEEDS,
        environment_seeds=EVAL_SEEDS,
        version="v1",
        limit_w=30,
        torch=version("torch"),
        python=sys.version,
        commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
    )
    (out / "metadata.json").write_text(json.dumps(config, indent=2), encoding="utf8")
    for f in [MANIFEST, *ROOT.glob("config/*.yaml")]:
        shutil.copy(f, out / f.name)
    tasks = [(out, m, s, config) for s in SEEDS for m in LEARNED]
    tasks.extend((out, m, None, config) for m in POLICIES)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = [row for chunk in pool.map(run, tasks) for row in chunk]
    with (out / "episodes.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    data = dict(
        metadata=config,
        scenarios=[k for k in list_scenarios() if get_scenario(k).split == "test"],
        results=summarize(rows),
    )
    (out / "study.json").write_text(json.dumps(data, indent=2), encoding="utf8")
    print(out, len(rows))


if __name__ == "__main__":
    main()
