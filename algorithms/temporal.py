"""共享的后决策价值表。把灯的每档增量和风扇视为二值负载。"""

import json
from functools import lru_cache
from pathlib import Path

from simulator.home import Action

PATH = Path(__file__).with_name("continuation.json")
PRICE = 0.012
SWITCH = 0.025
GAMMA = 0.93


@lru_cache(maxsize=1)
def load_table():
    data = json.loads(PATH.read_text(encoding="utf8"))
    if (data["price"], data["switch"], data["gamma"]) != (PRICE, SWITCH, GAMMA):
        raise ValueError("请重新训练后决策表")
    return data["table"]


def signals(r):
    # 每增加一瓦能减少多少加权不适。三个灯档是有序的边际增量。
    if r.light_w:
        for i in range(3):
            gap = min(r.lux_step, max(0, r.target - r.lux(i))) / r.target
            yield "light", i, r.priority * gap / r.light_w
    if r.fan_w:
        yield "fan", 0, r.priority * min(1, max(0, (r.temp - r.threshold) / 2)) / r.fan_w


def bucket(gain):
    return min(40, round(500 * gain))


def advantages(r, table=None):
    """开启相对关闭的动作价值，按上一轮实际执行的档位计切换代价。"""
    table = load_table() if table is None else table
    old = r.previous or Action(level=0, fan=False)
    light, fan = [], 0.0
    for kind, i, gain in signals(r):
        was_on = old.level > i if kind == "light" else old.fan
        future = table[kind][bucket(gain)]
        delta = gain - PRICE + (SWITCH if was_on else -SWITCH) + future
        if kind == "light":
            light.append(delta * r.light_w)
        else:
            fan = delta * r.fan_w
    return light, fan


def scores(r, table=None):
    light, fan = advantages(r, table)
    return {
        (level, on): sum(light[:level]) + on * fan
        for level in range(len(light) + 1)
        for on in (False, True)
    }
