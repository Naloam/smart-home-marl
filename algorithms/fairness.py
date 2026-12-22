"""Maximise the worst service first, then reward relief of persistent shortfalls."""

from simulator.home import Action, Home, Room


def service(room: Room, action: Action, sleep: bool) -> float | None:
    """Fraction of target met in the weakest applicable channel. None excludes a room."""
    if not room.occupied or room.manual or room.node:
        return None
    channels = []
    if room.light_w and not sleep:
        channels.append(min(1.0, room.lux(action.level) / room.target))
    if room.fan_w and room.temp > room.threshold:
        loss = min(1, (room.temp - room.threshold) / 2)
        channels.append(1.0 if action.fan else 1 - loss)
    return min(channels, default=None)


def minimum_service(options: dict[str, dict[tuple[int, bool, int], float]], budget: int) -> float:
    """Find the highest feasible floor. Each room independently pays its cheapest cost."""
    levels = sorted({score for group in options.values() for score in group.values()})
    low, high = 0, len(levels)
    while low < high:
        mid = (low + high) // 2
        need = sum(
            min((w for (_, _, w), s in group.items() if s >= levels[mid]), default=budget + 1)
            for group in options.values()
        )
        if need <= budget:
            low = mid + 1
        else:
            high = mid
    return levels[low - 1] if low else 0.0


def feedback(home: Home, result: dict, step: bool) -> None:
    """Commit exactly one minute of memory on a step. Previewing is free."""
    for room, row in zip(home.rooms, result["results"], strict=True):
        room.previous = None if room.node else row["action"]
        value = row["service"]
        if home.policy != "fair" or value is None:
            room.deficit = 0
        elif step:
            room.deficit = min(10, 0.9 * room.deficit + (1 - value))
