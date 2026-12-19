"""只从实验目录载入本地训练后冻结的策略。"""

from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path

from algorithms.independent_q import IndependentQ

ROOT = Path(__file__).resolve().parents[1] / "experiments/results"
MODELS = {"independent_q": ROOT / "independent_q/policy.json", "qmix": ROOT / "qmix/policy.pt"}


def available():
    names = {"independent_q": "独立 Q 学习", "qmix": "QMIX"}
    return {
        k: names[k]
        for k, p in MODELS.items()
        if p.is_file() and (k != "qmix" or find_spec("torch"))
    }


@lru_cache(maxsize=2)
def frozen(mode):
    if mode == "independent_q":
        return IndependentQ.load(MODELS[mode])
    if mode == "qmix":
        from algorithms.qmix import QMix

        return QMix.load(MODELS[mode])
    raise ValueError(mode)
