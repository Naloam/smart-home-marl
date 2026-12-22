"""Separate 18:00–07:00 synthetic household, in half-hour slots and integer cents."""

from itertools import product
from random import Random

SLOTS = range(26)


def clock(slot: int) -> str:
    return f"{(18 + slot // 2) % 24:02d}:{slot % 2 * 30:02d}"


def forecast(seed: int) -> list[float]:
    """Estimate presence from synthetic histories only. No test-day observation."""
    rng = Random(seed)
    nights = [(rng.randint(0, 5), rng.randint(10, 15)) for _ in range(14)]
    return [sum(start <= t < end for start, end in nights) / len(nights) for t in SLOTS]


def schedule(cap: int = 3000, deadline: int = 6, seed: int = 42, valley: int = 30) -> dict:
    # Reserve 300 W plus up to 900 W for expected occupied load, rounded up by 100 W.
    presence = forecast(seed)
    base = [300 + 100 * ((9 * round(p * 14) + 13) // 14) for p in presence]
    prices = [100 if t < 8 else valley for t in SLOTS]
    # Consecutive blocks. A 2 kW heater for 1 h and a 1 kW washer for 1.5 h.
    feasible = []
    for heat, wash in product(range(deadline - 1), range(len(SLOTS) - 2)):
        work = [2000 * (heat <= t < heat + 2) + 1000 * (wash <= t < wash + 3) for t in SLOTS]
        load = [w + b for w, b in zip(work, base, strict=True)]
        if max(load) > cap:
            continue
        cost = sum(w * p for w, p in zip(work, prices, strict=True))
        feasible.append(
            dict(
                heat=heat,
                wash=wash,
                cost=cost / 200000,
                peak=max(load),
                load=load,
                heater=f"{clock(heat)}–{clock(heat + 2)}",
                washer=f"{clock(wash)}–{clock(wash + 3)}",
            )
        )
    first = feasible[0] if feasible else None
    best = min(feasible, key=lambda x: (x["cost"], x["peak"]), default=None)
    return dict(
        cap=cap,
        deadline=clock(deadline),
        seed=seed,
        valley=valley,
        presence=presence,
        base=base,
        prices=prices,
        times=[clock(t) for t in SLOTS],
        first=first,
        best=best,
        choices=len(feasible),
    )
