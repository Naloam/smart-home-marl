"""规则基线评估入口:在仿真中运行规则策略,输出指标、事件与 metadata。

用法::

    uv run python experiments/evaluate.py --config experiments/configs/rule_baseline.yaml

行为:
- 逐步用 `RuleBasedPolicy` 产生候选动作,经 `SafetySupervisor` 检查后才写入环境
  (被拒绝的房间保持上一步的设备状态,与"命令不下发"语义一致);
- 每步事件写入 `events.jsonl`(含 reason_code 与拒绝原因);
- 输出 `config.yaml` 快照、`metadata.json`(commit/seed/版本)、`metrics.json`。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from algorithms import RuleBasedPolicy  # noqa: E402
from backend.app.safety import SafetyContext, SafetySupervisor  # noqa: E402
from simulator import DeviceAction, SmartHomeEnv, get_scenario  # noqa: E402


def _git_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()[:7]
    except Exception:
        return "unknown"


def _run_scenario(
    policy: RuleBasedPolicy,
    supervisor: SafetySupervisor,
    scenario_id: str,
    seed: int,
    max_steps: int,
    events_sink: Any,
) -> dict[str, Any]:
    env = SmartHomeEnv(scenario=get_scenario(scenario_id), max_steps=max_steps)
    observations = env.reset(seed=seed)

    applied: dict[str, DeviceAction] = {
        room: DeviceAction(0, False) for room in env.room_ids
    }
    rejected_total = 0

    done = False
    while not done:
        candidates = {room: policy.act(obs) for room, obs in observations.items()}
        decisions = supervisor.evaluate(candidates, SafetyContext(current=applied))
        for room, decision in decisions.items():
            events_sink.write(
                json.dumps(
                    {
                        "scenario": scenario_id,
                        "step": observations[room].step_index,
                        "room": room,
                        "proposed": {
                            "light_level": candidates[room].light_level,
                            "fan_on": candidates[room].fan_on,
                        },
                        "approved": decision.approved,
                        "reason_code": decision.reason_code,
                        "message": decision.message,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            if decision.approved:
                applied[room] = candidates[room].action
            else:
                rejected_total += 1
        observations, _rewards, _term, truncated, _info = env.step(applied)
        done = truncated

    metrics = env.metrics()
    metrics["rejected_actions"] = rejected_total
    metrics["candidate_actions"] = env.metrics()["steps"] * len(env.room_ids)
    return metrics


def main() -> int:
    parser = argparse.ArgumentParser(description="规则基线评估")
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "experiments" / "configs" / "rule_baseline.yaml"),
        help="实验配置 YAML 路径",
    )
    args = parser.parse_args()

    config_path = Path(args.config).resolve()
    config: dict[str, Any] = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if config.get("algorithm") != "rule_based":
        print(f"本脚本只运行 rule_based,配置指定了 {config.get('algorithm')!r}", file=sys.stderr)
        return 2

    run_id = config["experiment_id"]
    output_dir = REPO_ROOT / config["output_dir"] / run_id
    if output_dir.exists():
        print(f"输出目录已存在,拒绝覆盖: {output_dir}", file=sys.stderr)
        return 2
    output_dir.mkdir(parents=True)

    policy = RuleBasedPolicy()
    supervisor = SafetySupervisor()
    all_metrics: dict[str, Any] = {}
    with (output_dir / "events.jsonl").open("w", encoding="utf-8") as events_sink:
        for scenario_id in config["scenarios"]:
            print(f"运行场景 {scenario_id} (seed={config['seed']}) ...")
            all_metrics[scenario_id] = _run_scenario(
                policy,
                supervisor,
                scenario_id,
                seed=int(config["seed"]),
                max_steps=int(config["max_steps"]),
                events_sink=events_sink,
            )

    metadata = {
        "experiment_id": run_id,
        "git_commit": _git_commit(),
        "algorithm": config["algorithm"],
        "policy_version": policy.version,
        "scenario_set_version": config.get("scenario_set_version", "unknown"),
        "seed": config["seed"],
        "run_mode": "simulator",
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "run_at_utc": dt.datetime.now(dt.UTC).isoformat(),
        "safety_config": str(config.get("safety_config")),
    }
    (output_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    metrics_payload = {"experiment_id": run_id, "scenarios": all_metrics}
    (output_dir / "metrics.json").write_text(
        json.dumps(metrics_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    shutil.copyfile(config_path, output_dir / "config.yaml")

    print(f"完成。结果目录: {output_dir}")
    for scenario_id, metrics in all_metrics.items():
        print(f"  {scenario_id}: {metrics['total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
