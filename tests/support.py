"""Helpers shared by the policy and engine tests: the tiny floor and a policy context."""

from __future__ import annotations

from functools import cache
from pathlib import Path

import numpy as np

from swarmshift.floor.layout import Layout, load_layout
from swarmshift.observe.state import ObservedState, PersonView, TaskView
from swarmshift.policies.base import PolicyContext
from swarmshift.policies.estimate import Estimator

TINY_LAYOUT = Path("data/layouts/tiny-2-aisle.yaml")
TINY_DOCKS = Path("data/layouts/tiny-docks.yaml")


@cache
def tiny_layout() -> Layout:
    return load_layout(TINY_LAYOUT)


@cache
def docks_layout() -> Layout:
    return load_layout(TINY_DOCKS)


def estimator(layout: Layout | None = None) -> Estimator:
    return Estimator(layout or tiny_layout(), speed_mps=1.0, pick_mean_s=12.0)


def ctx(seed: int = 0) -> PolicyContext:
    return PolicyContext(
        layout=tiny_layout(), estimator=estimator(), ties=np.random.default_rng(seed)
    )


def person(
    pid="W01", node="depot", role="pick", licences=("pick",), riding=None, heavy_in_row=0
) -> PersonView:
    return PersonView(
        id=pid,
        licences=frozenset(licences),
        role=role,
        node=node,
        riding=riding,
        heavy_in_row=heavy_in_row,
    )


def task(
    tid,
    aisles=("A01",),
    created_ms=0,
    cls="pick",
    lines=1,
    start="",
    end="",
    vehicle=None,
    due_ms=None,
    heavy=False,
) -> TaskView:
    return TaskView(
        id=tid,
        cls=cls,
        created_ms=created_ms,
        visible_ms=created_ms,
        first_aisle=aisles[0] if aisles else "",
        aisles=tuple(aisles),
        lines=lines,
        start=start,
        end=end,
        due_ms=due_ms,
        vehicle=vehicle,
        heavy=heavy,
    )


def state(
    *tasks,
    now_ms=0,
    free=(),
    occupancy=None,
    vehicles_free=None,
    trucks=None,
    backout=(),
    shift_end_ms=None,
) -> ObservedState:
    return ObservedState(
        now_ms=now_ms,
        waiting=tuple(tasks),
        free=tuple(free),
        occupancy=dict(occupancy or {}),
        vehicles_free=dict(vehicles_free or {}),
        trucks=dict(trucks or {}),
        backout=frozenset(backout),
        shift_end_ms=shift_end_ms,
    )


ASSUMPTIONS = Path("data/assumptions.yaml")


def assumptions_with(tmp_path: Path, **values: float) -> Path:
    """A copy of the repo's assumptions with some plain values replaced."""
    import re

    text = ASSUMPTIONS.read_text(encoding="utf-8")
    for key, value in values.items():
        text, n = re.subn(rf"^{key}: \{{value: [^,]+", f"{key}: {{value: {value}", text, flags=re.M)
        assert n == 1, f"no plain assumption {key}"
    path = tmp_path / "assumptions.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def bare_world(layout: Layout | None = None, policy: str = "fifo"):
    """A World with no processes running, to drive its bookkeeping by hand."""
    import simpy

    from swarmshift.assumptions import load_assumptions
    from swarmshift.kpi.counters import KpiCounters
    from swarmshift.log.writer import LogWriter
    from swarmshift.policies.base import get_policy
    from swarmshift.sim.rng import Streams
    from swarmshift.sim.world import World

    layout = layout or docks_layout()
    context = PolicyContext(
        layout=layout, estimator=estimator(layout), ties=np.random.default_rng(0)
    )
    return World(
        simpy.Environment(),
        layout,
        load_assumptions(ASSUMPTIONS),
        Streams(0),
        LogWriter(None),  # type: ignore[arg-type]  # the header is only read by finish()
        KpiCounters({}),
        get_policy(policy, context),
        [],
    )
