"""共享局部 Q 网络，训练使用全局状态条件化的单调混合器。"""

import random
from collections import deque
from copy import deepcopy

import torch
from torch import nn
from torch.nn import functional as F

from algorithms.independent_q import ACTIONS
from algorithms.interfaces import ActionWithReason, Policy


def features(o):
    return [
        float(o.room_id == "bedroom"),
        float(o.occupancy),
        float(o.quiet),
        (o.temperature_c - 28) / 5,
        (o.target_lux - o.ambient) / 360,
        o.light_level / 3,
        float(o.fan_on),
    ]


class Mixer(nn.Module):
    def __init__(self):
        super().__init__()
        self.hyper = nn.Sequential(nn.Linear(14, 48), nn.ReLU(), nn.Linear(48, 65))

    def forward(self, qs, state):
        a, b, c, d = self.hyper(state.flatten(1)).split([32, 16, 16, 1], dim=1)
        hidden = F.elu(torch.bmm(qs[:, None, :], a.abs().reshape(-1, 2, 16)).squeeze(1) + b)
        return (hidden * c.abs()).sum(1) + d.squeeze(1)


class QMix(Policy):
    name = "qmix"
    version = "qmix-v1"

    def __init__(self):
        self.net = nn.Sequential(
            nn.Linear(7, 48), nn.ReLU(), nn.Linear(48, 32), nn.ReLU(), nn.Linear(32, 8)
        )

    @torch.no_grad()
    def act(self, observation):
        index = self.net(torch.tensor(features(observation))).argmax().item()
        return ActionWithReason(observation.room_id, ACTIONS[index], "LOCAL_QMIX")

    def save(self, path):
        torch.save(self.net.state_dict(), path)

    @classmethod
    def load(cls, path):
        p = cls()
        p.net.load_state_dict(torch.load(path, weights_only=True, map_location="cpu"))
        p.net.eval()
        return p


class Learner(QMix):
    def __init__(self, seed, *, local_only=False):
        self.local_only = local_only
        torch.manual_seed(seed)
        torch.set_num_threads(1)
        super().__init__()
        self.rng = random.Random(seed)
        self.mix = Mixer()
        self.target = deepcopy(self.net)
        self.target_mix = deepcopy(self.mix)
        self.params = list(self.net.parameters()) + list(self.mix.parameters())
        self.optimizer = torch.optim.Adam(self.params, lr=0.001)
        self.memory = deque(maxlen=12000)
        self.t = 0

    def update(self, obs, indices, rewards, after, done):
        self.t += 1
        self.memory.append(
            (
                [features(o) for o in obs.values()],
                list(indices.values()),
                list(rewards.values()),
                [features(o) for o in after.values()],
                float(done),
            )
        )
        if self.t % 4 or len(self.memory) < 128:
            return
        states, actions, r, nxt, mask = (
            torch.tensor(x) for x in zip(*self.rng.sample(self.memory, 64), strict=True)
        )
        q = self.net(states).gather(-1, actions.unsqueeze(-1)).squeeze(-1)
        with torch.no_grad():
            future = self.target(nxt).amax(-1)
            if self.local_only:
                target = r + 0.92 * (1 - mask[:, None]) * future
            else:
                target = r.sum(1) + 0.92 * (1 - mask) * self.target_mix(future, nxt)
        estimate = q if self.local_only else self.mix(q, states)
        loss = F.smooth_l1_loss(estimate, target)
        self.optimizer.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(self.params, 10.0)
        self.optimizer.step()
        if self.t % 400 == 0:
            self.target.load_state_dict(self.net.state_dict())
            self.target_mix.load_state_dict(self.mix.state_dict())
