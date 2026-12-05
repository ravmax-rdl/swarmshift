"""Pick work: order arrivals turned into pick lists, and their S-shape visiting order."""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import ClassVar

from swarmshift.floor.layout import Layout
from swarmshift.sim.rng import Streams
from swarmshift.sim.scenario import ScenarioSpec


@dataclass(frozen=True)
class PickLine:
    sku: str
    slot: str
    aisle: str
    units: int = 1  # drawn from its own stream when the scenario tracks stock
    face: str = ""  # the face it is routed to: its record when the WMS printed the list


@dataclass(frozen=True)
class PickTask:
    cls: ClassVar[str] = "pick"
    id: str
    created_s: float
    lines: tuple[PickLine, ...]
    dock: str | None = None  # the outbound dock whose staging lane the order goes to
    due_s: int | None = None  # its truck's departure, if it has one this shift


@dataclass(frozen=True)
class ReplenishTask:
    """Bring one pallet of a SKU from `source` (a reserve location or an overflow slot)
    to its forward face, and fill the face."""

    cls: ClassVar[str] = "replenish"
    id: str
    created_s: float
    sku: str
    slot: str  # the face's slot
    aisle: str  # the face's aisle
    source: str


@dataclass(frozen=True)
class UnloadTask:
    """Take one inbound pallet off a truck at a dock and set it down in its staging lane."""

    cls: ClassVar[str] = "unload"
    id: str
    created_s: float
    dock: str
    staging: str
    pallet: str
    sku: str


@dataclass(frozen=True)
class PutawayTask:
    """Move one inbound pallet from staging to bulk reserve, or to overflow when it is full."""

    cls: ClassVar[str] = "putaway"
    id: str
    created_s: float
    staging: str
    pallet: str
    sku: str


@dataclass(frozen=True)
class LoadTask:
    """Take one closed outbound pallet from its staging lane onto its truck."""

    cls: ClassVar[str] = "load"
    id: str
    created_s: float
    dock: str
    staging: str
    depart_s: int
    orders: tuple[str, ...]


@dataclass(frozen=True)
class CountTask:
    """Count the stock at a list of forward faces in one aisle, front to back."""

    cls: ClassVar[str] = "count"
    id: str
    created_s: float
    aisle: str
    faces: tuple[str, ...]  # the SKUs whose faces are counted


Task = PickTask | ReplenishTask | UnloadTask | PutawayTask | LoadTask | CountTask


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
    assert scenario.orders.lines_per_order is not None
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


def draw_units(tasks: list[PickTask], low: int, high: int, rng) -> list[PickTask]:
    """Give every pick line a quantity in [low, high], in task and line order."""
    out = []
    for t in tasks:
        units = rng.integers(low, high + 1, size=len(t.lines))
        lines = tuple(replace(ln, units=int(u)) for ln, u in zip(t.lines, units, strict=True))
        out.append(replace(t, lines=lines))
    return out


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


def assign_routes(
    tasks: list[PickTask], docks: list[str], departures: list[tuple[int, int]], rng
) -> list[PickTask]:
    """Give every order an outbound dock (from the routes stream, in task order) and the
    departure of the first truck whose cut-off is later than the order."""
    from swarmshift.sim.outbound import departure_for

    picks = rng.integers(len(docks), size=len(tasks))
    return [
        replace(t, dock=docks[int(k)], due_s=departure_for(t.created_s, departures))
        for t, k in zip(tasks, picks, strict=True)
    ]


def sweep_lists(layout: Layout, per_list: int) -> Iterator[tuple[str, tuple[str, ...]]]:
    """The blanket count sweep: every face, aisle by aisle in floor order and front to back,
    cut into lists of up to `per_list` faces that never span two aisles. It starts again
    at the first aisle when it reaches the end."""
    lists = []
    for aisle in layout.aisles:
        rank = {slot: i for i, slot in enumerate(aisle.slots)}
        faces = sorted(
            (f for f in layout.faces.values() if f.aisle == aisle.id),
            key=lambda f: (rank[f.slot], f.side, f.level, f.sku),
        )
        skus = [f.sku for f in faces]
        lists += [(aisle.id, tuple(skus[i : i + per_list])) for i in range(0, len(skus), per_list)]
    if lists:
        yield from itertools.cycle(lists)
