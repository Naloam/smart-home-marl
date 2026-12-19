"""多策略同环境评估，逐分钟日志 gzip 压缩，默认不覆盖已有结果。"""

import argparse
import csv
import gzip
import hashlib
import json
import platform
import shutil
import statistics
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from algorithms.registry import MODELS, available
from simulator.episode import POLICIES, Episode
from simulator.scenarios import MANIFEST, get_scenario, list_scenarios


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", type=Path, default=ROOT / "experiments/configs/rule_baseline.yaml"
    )
    parser.add_argument("--all", action="store_true", help="运行所有已安装策略")
    args = parser.parse_args()
    cfg = yaml.safe_load(args.config.read_text(encoding="utf8"))
    scenarios = list_scenarios() if cfg["scenarios"] == "all" else cfg["scenarios"]
    modes = list(POLICIES | available()) if args.all else [cfg["algorithm"]]
    seeds = cfg.get("seeds", [cfg.get("seed", 42)])
    if cfg["scenario_set_version"] != "v1" or not set(modes) <= set(POLICIES | available()):
        parser.error("场景版本或策略不可用")
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    out = ROOT / cfg["output_dir"] / (cfg["experiment_id"] + "-" + stamp)
    out.mkdir(parents=True, exist_ok=False)
    for path in [args.config, MANIFEST, *ROOT.glob("config/*.yaml")]:
        shutil.copy(path, out / path.name)
    meta = dict(
        timestamp=stamp,
        seed=seeds,
        algorithm=modes,
        run_mode="simulator",
        scenario_set_version="v1",
        python=platform.python_version(),
        git_commit=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        lock=hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        models={
            m: hashlib.sha256(MODELS[m].read_bytes()).hexdigest() for m in modes if m in MODELS
        },
    )
    rows = []
    with gzip.open(out / "events.jsonl.gz", "wt", encoding="utf8", compresslevel=1) as sink:
        for mode in modes:
            for key in scenarios:
                for seed in seeds:
                    ep = Episode(key, seed, mode, limit=cfg.get("limit", 30))
                    identity = dict(
                        scenario=key,
                        split=get_scenario(key).split,
                        seed=seed,
                        mode=mode,
                        version=ep.policy.version,
                    )
                    for _ in range(ep.scene.duration):
                        sink.write(json.dumps({**identity, **ep.step()}, ensure_ascii=False) + "\n")
                    rows.append({**identity, **ep.metrics()})
    with (out / "episode_metrics.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary = []
    for mode in modes:
        for key in scenarios:
            group = [r for r in rows if r["mode"] == mode and r["scenario"] == key]
            entry = dict(mode=mode, scenario=key, split=get_scenario(key).split)
            for field in (
                "energy_wh",
                "device_switches",
                "comfort_violation_rate",
                "light_deficit_rate",
                "reward",
                "conflicts",
                "rejected",
                "adjusted",
                "peak",
            ):
                values = [r[field] for r in group if r[field] is not None]
                entry[field] = dict(
                    mean=statistics.mean(values) if values else None,
                    std=statistics.stdev(values) if len(values) > 1 else None,
                )
            summary.append(entry)
    for name, data in [("metadata", meta), ("metrics", summary)]:
        (out / (name + ".json")).write_text(json.dumps(data, indent=2), encoding="utf8")
    print(out, len(rows), "episodes")


if __name__ == "__main__":
    main()
