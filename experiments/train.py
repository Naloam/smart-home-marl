"""仿真训练，只读取训练划分，导出本地执行网络或 Q 表。"""

import argparse
import datetime
import json
import random
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from algorithms.independent_q import ACTIONS, IndependentQ
from algorithms.interfaces import ActionWithReason
from simulator.episode import Episode
from simulator.scenarios import get_scenario, list_scenarios


def train(algo, episodes, seed, out, *, variant="standard", matched=False, commit=None):
    out.mkdir(parents=True, exist_ok=False)
    if algo == "qmix":
        from algorithms.qmix import Learner

        policy = Learner(seed, local_only=variant == "local_only")
    else:
        policy = IndependentQ()
    rng = random.Random(seed)
    schedule = random.Random(seed + 10000) if matched else rng
    keys = [k for k in list_scenarios() if get_scenario(k).split == "train"]
    metadata = dict(
        algorithm=algo,
        episodes=episodes,
        seed=seed,
        scenarios=keys,
        version=policy.version,
        scenario_set_version="v1",
        gamma=0.92,
        epsilon="1 to .05 linear over 80%",
        variant=variant,
        matched=matched,
        commit=commit
        or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        python=sys.version,
        mode="simulator",
        alpha=0.2 if algo == "independent_q" else 0.001,
    )
    (out / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf8")
    with (out / "train.jsonl").open("w", encoding="utf8") as log:
        for i in range(episodes):
            single = not matched and algo == "independent_q" and i < max(1, episodes // 10)
            key = "sudden_occupancy" if single else schedule.choice(keys)
            ep = Episode(key, seed + i, algo, policy=policy)
            if variant == "no_switch":
                cfg = ep.env.config
                ep.env.config = replace(cfg, reward_weights={**cfg.reward_weights, "switch": 0.0})
            epsilon = max(0.05, 1 - i / (0.8 * episodes))
            for _ in range(ep.scene.duration):
                obs = ep.obs
                idx = {}
                for r, o in obs.items():
                    if single and r == "bedroom":
                        continue
                    idx[r] = (
                        rng.randrange(8)
                        if rng.random() < epsilon
                        else ACTIONS.index(policy.act(o).action)
                    )
                hints = {r: ActionWithReason(r, ACTIONS[idx.get(r, 0)], "TRAIN") for r in obs}
                row = ep.step(hints)
                policy.update(obs, idx, row["rewards"], ep.obs, ep.t == ep.scene.duration)
            log.write(
                json.dumps(
                    dict(
                        episode=i,
                        environment_seed=seed + i,
                        scenario=key,
                        epsilon=epsilon,
                        single=single,
                        **ep.metrics(),
                    )
                )
                + "\n"
            )
    policy.save(out / ("policy.pt" if algo == "qmix" else "policy.json"))
    print(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--algo", choices=["independent_q", "qmix"], required=True)
    p.add_argument("--episodes", type=int, default=80)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.episodes < 1:
        p.error("episodes must be positive")
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    train(
        args.algo,
        args.episodes,
        args.seed,
        args.out or ROOT / "experiments/results" / f"{stamp}-{args.algo}-{args.seed}",
    )
