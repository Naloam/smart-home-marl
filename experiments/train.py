"""RL 训练入口(占位,未实现)。

独立 Q 学习与 QMIX 属于阶段 G2 任务,当前**没有实现**,本脚本不做任何
伪装。统一接口见 `algorithms/interfaces.py`(`Policy.act`)。

用法(实现后)::

    uv run python experiments/train.py --algo independent_q --config experiments/configs/xxx.yaml
"""

from __future__ import annotations

import argparse
import sys

PLANNED_ALGOS = ("independent_q", "qmix")


def main() -> int:
    parser = argparse.ArgumentParser(description="RL 训练入口(占位)")
    parser.add_argument("--algo", choices=PLANNED_ALGOS, required=True)
    parser.add_argument("--config", default=None, help="实验配置 YAML(实现后生效)")
    args = parser.parse_args()

    print(
        f"算法 {args.algo} 尚未实现(阶段 G2 任务):没有训练循环、没有 Q 表/混合网络。\n"
        "当前唯一可运行的实验路线是规则基线:\n"
        "    uv run python experiments/evaluate.py"
        " --config experiments/configs/rule_baseline.yaml\n"
        "实现前请先阅读 docs/experiment_protocol.md 与 algorithms/interfaces.py。",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
