"""从评估目录生成可嵌入演示页的测试集快照。"""

import csv
import json
import statistics
import sys
from pathlib import Path


def report(directory):
    meta = json.loads((directory / "metadata.json").read_text(encoding="utf8"))
    with (directory / "episode_metrics.csv").open(encoding="utf8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["split"] == "test"]
    results = []
    for mode in meta["algorithm"]:
        samples = [r for r in rows if r["mode"] == mode]
        entry = dict(mode=mode, count=len(samples))
        for field in (
            "energy_wh",
            "comfort_violation_rate",
            "light_deficit_rate",
            "device_switches",
        ):
            values = [float(r[field]) for r in samples if r[field]]
            entry[field] = round(statistics.mean(values), 6) if values else None
        results.append(entry)
    return dict(meta=meta, scenarios=sorted({r["scenario"] for r in rows}), results=results)


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "frontend/src/benchmark.json"
    path.write_text(json.dumps(report(Path(sys.argv[1])), indent=2) + "\n", encoding="utf8")
