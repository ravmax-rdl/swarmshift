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


@cache
def tiny_layout() -> Layout:
    return load_layout(TINY_LAYOUT)


def estimator() -> Estimator:
    return Estimator(tiny_layout(), speed_mps=1.0, pick_mean_s=12.0)


def ctx(seed: int = 0) -> PolicyContext:
    return PolicyContext(
        layout=tiny_layout(), estimator=estimator(), ties=np.random.default_rng(seed)
    )


def person(pid="W01", node="depot", role="pick", licences=("pick",)) -> PersonView:
    return PersonView(id=pid, licences=frozenset(licences), role=role, node=node)


def task(tid, aisles=("A01",), created_ms=0, cls="pick", lines=1) -> TaskView:
    return TaskView(
        id=tid,
        cls=cls,
        created_ms=created_ms,
        visible_ms=created_ms,
        first_aisle=aisles[0],
        aisles=tuple(aisles),
        lines=lines,
    )


def state(*tasks, now_ms=0, free=(), occupancy=None) -> ObservedState:
    return ObservedState(
        now_ms=now_ms, waiting=tuple(tasks), free=tuple(free), occupancy=dict(occupancy or {})
    )
