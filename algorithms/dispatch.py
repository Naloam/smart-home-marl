"""定时基线与可解释的限功率协同分配。"""

from itertools import product

from algorithms.interfaces import ActionWithReason, Policy
from simulator.state import DeviceAction, RoomObservation


class Timer(Policy):
    version = "timer-v1"
    name = "timer"

    def act(self, observation: RoomObservation) -> ActionWithReason:
        hour = (observation.step_index // 60) % 24
        room = observation.room_id
        on = 8 <= hour < 22 if room == "living_room" else hour < 8 or hour >= 22
        return ActionWithReason(room, DeviceAction(2 if on else 0, on and hour >= 12), "TIMER")


def allocate(proposed, obs, locked, supervisor, relief):
    """固定手动及故障房间。只在超预算时枚举不超过原需求的档位组合。"""
    power = supervisor.power_of
    limit = supervisor.config.shared_power_limit_w
    if sum(map(power, proposed.values())) <= limit:
        return proposed
    rooms = list(proposed)

    def choices(room):
        action = proposed[room]
        if room in locked:
            return [action]
        return [
            DeviceAction(i, fan)
            for i in range(action.light_level + 1)
            for fan in ([True, False] if action.fan_on else [False])
        ]

    def cost(room, a):
        o = obs[room]
        lux = o.ambient + o.lux_per_level * a.light_level
        light = max(0, 1 - lux / o.target_lux)
        hot = max(0, o.temperature_c - relief * a.fan_on - 28)
        return (light * 6 + hot * 5) * o.occupancy + 0.12 * (a.light_level != o.light_level)

    options = product(*(choices(r) for r in rooms))
    valid = (a for a in options if sum(map(power, a)) <= limit)

    def score(actions):
        costs = [cost(r, a) for r, a in zip(rooms, actions, strict=True)]
        return sum(costs), max(costs), -sum(map(power, actions))

    selected = min(valid, key=score, default=None)
    return dict(zip(rooms, selected, strict=True)) if selected else proposed
