"""Pick work: order arrivals turned into pick lists, and their S-shape visiting order."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from swarmshift.floor.layout import Layout
from swarmshift.sim.rng import Streams
from swarmshift.sim.scenario import ScenarioSpec


@dataclass(frozen=True)
class PickLine:
    sku: str
    slot: str
    aisle: str


@dataclass(frozen=True)
class PickTask:
    cls: ClassVar[str] = "pick"
    id: str
    created_s: float
    lines: tuple[PickLine, ...]


def generate_pick_tasks(
    scenario: ScenarioSpec, layout: Layout, streams: Streams, orders_pct: int = 100
) -> list[PickTask]:
    """One pick list per order; orders arrive as a Poisson process over the shift.

    `orders_pct` scales the scenario's order volume. At 100 the rate is used untouched, so
    the default run stays byte-identical. Every gap is rounded to whole milliseconds before
    use, so platform maths libraries cannot move an arrival across a millisecond boundary.
    """
    rate = scenario.orders.lines_per_hour
    if orders_pct != 100:
        rate = rate * orders_pct / 100
    if rate <= 0:
        return []
    lo, hi = scenario.orders.lines_per_order
    mean_gap_s = 3600.0 / (rate / ((lo + hi) / 2))
    skus = sorted(layout.faces)
    rng = streams.arrivals
    tasks: list[PickTask] = []
    now = 0.0
    while True:
        now = round(now + round(float(rng.exponential(mean_gap_s)), 3), 3)
        if now >= scenario.shift.length_s:
            return tasks
        n_lines = int(rng.integers(lo, hi + 1))
        picked = rng.choice(len(skus), size=n_lines, replace=False)
        lines = tuple(
            PickLine(
                sku=skus[i], slot=layout.faces[skus[i]].slot, aisle=layout.faces[skus[i]].aisle
            )
            for i in sorted(int(i) for i in picked)
        )
        tasks.append(PickTask(id=f"T{len(tasks) + 1:04d}", created_s=now, lines=lines))


def s_shape_order(lines: list[PickLine] | tuple[PickLine, ...], layout: Layout) -> list[PickLine]:
    """Visit aisles in index order, and slots in each aisle's travel direction."""
    rank: dict[str, tuple[int, int]] = {}
    for aisle in layout.aisles:
        for pos, slot in enumerate(aisle.slots):
            rank[slot] = (aisle.index, pos)
    return sorted(lines, key=lambda ln: (rank[ln.slot], ln.sku))


def group_by_aisle(lines: list[PickLine]) -> list[tuple[str, list[PickLine]]]:
    """Consecutive lines in the same aisle, as (aisle, lines) in visiting order."""
    groups: list[tuple[str, list[PickLine]]] = []
    for ln in lines:
        if groups and groups[-1][0] == ln.aisle:
            groups[-1][1].append(ln)
        else:
            groups.append((ln.aisle, [ln]))
    return groups
