"""表格 Q 学习，每个房间的状态和更新相互独立。"""

import json
import math
from collections import defaultdict

from algorithms.interfaces import ActionWithReason, Policy
from simulator.state import DeviceAction, RoomObservation

ACTIONS = tuple(DeviceAction(i, fan) for i in range(4) for fan in (False, True))


def encode(o: RoomObservation):
    need = math.ceil((o.target_lux - o.ambient) / o.lux_per_level)
    return str(
        (
            o.room_id,
            o.occupancy,
            min(3, max(0, need)),
            o.temperature_c > 28,
            o.quiet,
            o.light_level,
            o.fan_on,
        )
    )


class IndependentQ(Policy):
    name = "independent_q"
    version = "iq-v1"

    def __init__(self):
        self.table = defaultdict(lambda: [0.0] * 8)

    def act(self, observation):
        values = self.table.get(encode(observation), [0.0] * 8)
        return ActionWithReason(observation.room_id, ACTIONS[values.index(max(values))], "LOCAL_Q")

    def update(self, obs, indices, rewards, after, done):
        for room, i in indices.items():
            q = self.table[encode(obs[room])]
            target = rewards[room] + (0 if done else 0.92 * max(self.table[encode(after[room])]))
            q[i] += 0.2 * (target - q[i])

    def save(self, path):
        path.write_text(json.dumps(dict(self.table)), encoding="utf8")

    @classmethod
    def load(cls, path):
        p = cls()
        p.table.update(json.loads(path.read_text(encoding="utf8")))
        return p
