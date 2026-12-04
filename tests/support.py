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


def person(pid="W01", node="depot", role="pick", licences=("pick",), riding=None) -> PersonView:
    return PersonView(id=pid, licences=frozenset(licences), role=role, node=node, riding=riding)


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
    )


def state(
    *tasks, now_ms=0, free=(), occupancy=None, vehicles_free=None, trucks=None, backout=()
) -> ObservedState:
    return ObservedState(
        now_ms=now_ms,
        waiting=tuple(tasks),
        free=tuple(free),
        occupancy=dict(occupancy or {}),
        vehicles_free=dict(vehicles_free or {}),
        trucks=dict(trucks or {}),
        backout=frozenset(backout),
    )
