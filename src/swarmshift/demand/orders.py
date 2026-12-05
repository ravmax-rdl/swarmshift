"""Orders drawn from a demand profile (spec §5.3).

Slotting follows velocity: faces nearest the front cross-aisle hold the most frequent
codes. Order sizes follow the profile's histogram, limited to what a trolley holds. Orders
arrive as a Poisson process whose rate follows the profile's day, stretched over the shift,
with expected lines over the shift equal to `lines_per_hour` times its hours. Surges
multiply the rate inside their window, and `orders_pct` scales all of it.

Arrival times come from inverting the cumulative rate at sums of Exp(1) draws. Each draw
and each sum is rounded to 9 decimals and each time to whole milliseconds, so platform maths
cannot move an arrival.
"""

from __future__ import annotations

import bisect

import numpy as np

from swarmshift.demand.profile import DemandProfile
from swarmshift.floor.layout import Layout
from swarmshift.sim.rng import Streams
from swarmshift.sim.scenario import ScenarioSpec
from swarmshift.sim.work import PickLine, PickTask


def velocity_order(layout: Layout) -> list[str]:
    """SKUs by their face's distance from the front: bay, then aisle, side and level."""

    def key(sku: str) -> tuple[int, str, str, int]:
        face = layout.faces[sku]
        return int(face.slot.split(".s")[1]), face.aisle, face.side, face.level

    return sorted(layout.faces, key=key)


def sku_weights(layout: Layout, profile: DemandProfile) -> dict[str, float]:
    """The k-th face from the front gets the k-th most frequent code's count. With more
    faces than codes, the face at p of N gets the count of rank floor(p·M/N)."""
    order = velocity_order(layout)
    n, m = len(order), len(profile.skus)
    counts = [c for _, c in profile.skus]
    if n <= m:
        return {sku: float(counts[p]) for p, sku in enumerate(order)}
    return {sku: float(counts[p * m // n]) for p, sku in enumerate(order)}


def _rate_steps(
    scenario: ScenarioSpec, profile: DemandProfile, per_s: float
) -> tuple[list[float], list[float]]:
    """Segment starts and the arrival rate (orders a second) from each, over the shift."""
    shift = float(scenario.shift.length_s)
    bins = len(profile.intraday)
    windows = []
    for surge in scenario.orders.surges:
        start = float(scenario.at_s(surge.from_))
        windows.append((max(0.0, start), min(shift, start + surge.minutes * 60), surge.factor))
    edges = {0.0, shift, *(shift * i / bins for i in range(1, bins))}
    edges |= {t for a, b, _ in windows for t in (a, b) if 0 < t < shift}
    starts = sorted(edges)[:-1]
    rates = []
    for t in starts:
        rate = per_s * bins * profile.intraday[min(bins - 1, int(t * bins / shift))]
        for a, b, factor in windows:
            if a <= t < b:
                rate *= factor
        rates.append(rate)
    return starts, rates


def generate_orders(
    scenario: ScenarioSpec,
    layout: Layout,
    streams: Streams,
    profile: DemandProfile,
    trolley_lines: int,
    orders_pct: int = 100,
) -> list[PickTask]:
    skus = sorted(layout.faces)
    weights = sku_weights(layout, profile)
    p = np.array([weights[s] for s in skus])
    p /= p.sum()
    cap = min(trolley_lines, len(skus))
    sizes = sorted(n for n in profile.lines_per_order if n <= cap)
    if not sizes:
        raise ValueError(f"the demand profile has no orders of at most {cap} lines")
    size_p = np.array([profile.lines_per_order[n] for n in sizes], dtype=float)
    size_p /= size_p.sum()
    mean_lines = float(np.dot(sizes, size_p))
    per_s = scenario.orders.lines_per_hour * orders_pct / 100 / mean_lines / 3600
    if per_s <= 0:
        return []
    starts, rates = _rate_steps(scenario, profile, per_s)
    shift = float(scenario.shift.length_s)
    ends = [*starts[1:], shift]
    cum = [0.0]
    for a, b, r in zip(starts, ends, rates, strict=True):
        cum.append(cum[-1] + r * (b - a))
    rng = streams.arrivals
    tasks: list[PickTask] = []
    mass = 0.0
    while True:
        mass = round(mass + round(float(rng.exponential(1.0)), 9), 9)
        if mass >= cum[-1]:
            return tasks
        j = bisect.bisect_right(cum, mass) - 1
        while rates[j] == 0:  # a quiet segment holds no arrivals
            j += 1
        now = round(starts[j] + (mass - cum[j]) / rates[j], 3)
        n = sizes[int(rng.choice(len(sizes), p=size_p))]
        picked = sorted(int(i) for i in rng.choice(len(skus), size=n, replace=False, p=p))
        lines = tuple(
            PickLine(
                sku=skus[i], slot=layout.faces[skus[i]].slot, aisle=layout.faces[skus[i]].aisle
            )
            for i in picked
        )
        tasks.append(PickTask(id=f"T{len(tasks) + 1:04d}", created_s=now, lines=lines))
