"""The policy interface and registry.

A policy decides from an `ObservedState` snapshot (plus the static layout) only. It answers
three questions: which task a free person takes, which aisle a picker heads for next, and
whether a picker at an aisle entry may go in. `PolicyBase` answers the last two with no
aisle control at all, which is what the baselines do.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import ClassVar, Literal, Protocol

import numpy as np
from pydantic import BaseModel

from swarmshift.floor.layout import Layout
from swarmshift.log.models import GateState
from swarmshift.observe.state import ObservedState, PersonView, TaskView
from swarmshift.policies.estimate import Estimator

# Each FIFO role's classes of work, as on the supervisor's static list (spec §5.5).
ROLE_CLASSES: dict[str, frozenset[str]] = {
    "pick": frozenset({"pick"}),
    "count": frozenset({"count"}),
    "reach": frozenset({"replenish", "putaway"}),
    "forklift": frozenset({"unload", "load"}),
}


def can_take(state: ObservedState, person: PersonView, task: TaskView) -> bool:
    """Whether a person could start a task now: they hold its licence, and the task needs
    no vehicle, or they are riding one of its kind, or one is parked and free."""
    if not person.can_do(task.cls):
        return False
    kind = task.vehicle
    return kind is None or person.riding == kind or state.vehicles_free.get(kind, 0) > 0


@dataclass(frozen=True)
class Choice:
    task_id: str
    reason: str
    scores: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Route:
    aisle: str
    reason: str = ""


@dataclass(frozen=True)
class Placement:
    """Where a pallet goes in overflow: one slot, or two in different aisles when split."""

    slots: tuple[str, ...]
    rule: Literal["nearest", "larder", "scatter"]
    reason: str


def nearest_overflow(estimator: Estimator, free: tuple[str, ...], origin: str) -> str:
    """The free overflow slot nearest a node, by travel to the slot's aisle entry. Ties go
    to the lower slot id."""
    return min(
        free, key=lambda slot: (estimator.travel_s(origin, estimator.entry(aisle_of(slot))), slot)
    )


def aisle_of(slot: str) -> str:
    return slot.split(".")[0]


@dataclass(frozen=True)
class PolicyContext:
    layout: Layout
    estimator: Estimator
    ties: np.random.Generator  # the run's tie-break stream; the only randomness a policy may use
    roster: tuple[PersonView, ...] = ()  # the people present at shift start, as the WMS lists them


class Policy(Protocol):
    name: str
    params: dict[str, float] | None

    def choose(self, state: ObservedState, person: PersonView) -> Choice | None: ...

    def next_aisle(
        self, state: ObservedState, person: PersonView, remaining: tuple[str, ...]
    ) -> Route: ...

    def admit(self, state: ObservedState, person: PersonView, aisle: str, held_ms: int) -> int:
        """Milliseconds to keep holding the person at the entry; 0 means go in now."""
        ...

    def detour(
        self, state: ObservedState, person: PersonView, aisle: str, remaining: tuple[str, ...]
    ) -> Route | None:
        """A picker held at `aisle`'s entry: another aisle on its list to visit first, or
        None to keep waiting."""
        ...

    def gate(self, state: ObservedState, aisle: str) -> GateState | None:
        """The aisle's gate as this policy sees it, or None if the policy has no gates."""
        ...

    def place_overflow(self, state: ObservedState, sku: str, origin: str) -> Placement | None:
        """Where a pallet goes when bulk reserve is full, or None when overflow is full too."""
        ...

    # Trucks and pickers kept apart, and back-out (spec §5.5).
    separates_trucks: bool  # whether drivers look down the aisle before going in
    live_lists: bool  # whether a list out on the floor follows the latest records and hints
    backout_after_s: float | None  # a picker blocked in an aisle this long backs out

    def admit_truck(self, state: ObservedState, aisle: str, held_ms: int) -> int:
        """Like `admit`, for a truck at an aisle's entry."""
        ...


class PolicyBase:
    """No aisle control: head for the next aisle on the list, always go in, no gates."""

    name: ClassVar[str]
    params_model: ClassVar[type[BaseModel] | None] = None
    separates_trucks: ClassVar[bool] = False
    live_lists: ClassVar[bool] = False  # a pick list stays as it was printed
    backout_after_s: float | None = None

    def __init__(self, ctx: PolicyContext, config: BaseModel | None = None) -> None:
        self.ctx = ctx
        if config is None and self.params_model is not None:
            config = self.params_model()  # the untuned defaults
        self.config = config
        self.params: dict[str, float] | None = None if config is None else config.model_dump()

    def choose(self, state: ObservedState, person: PersonView) -> Choice | None:
        raise NotImplementedError

    def next_aisle(
        self, state: ObservedState, person: PersonView, remaining: tuple[str, ...]
    ) -> Route:
        return Route(remaining[0])

    def admit(self, state: ObservedState, person: PersonView, aisle: str, held_ms: int) -> int:
        return 0

    def detour(
        self, state: ObservedState, person: PersonView, aisle: str, remaining: tuple[str, ...]
    ) -> Route | None:
        return None

    def admit_truck(self, state: ObservedState, aisle: str, held_ms: int) -> int:
        return 0

    def gate(self, state: ObservedState, aisle: str) -> GateState | None:
        return None

    def place_overflow(self, state: ObservedState, sku: str, origin: str) -> Placement | None:
        """Where a pallet goes when bulk reserve is full: the nearest free overflow slot to
        its staging lane. None when overflow is full too."""
        if not state.free_overflow:
            return None
        slot = nearest_overflow(self.ctx.estimator, state.free_overflow, origin)
        return Placement((slot,), "nearest", f"nearest free overflow slot to {origin}")


def _registry() -> dict[str, type[PolicyBase]]:
    from swarmshift.policies.fifo import FifoPolicy
    from swarmshift.policies.greedy import GreedyPolicy
    from swarmshift.policies.hungarian import HungarianPolicy
    from swarmshift.policies.swarmshift import SwarmshiftPolicy

    return {
        "fifo": FifoPolicy,
        "greedy": GreedyPolicy,
        "hungarian": HungarianPolicy,
        "swarmshift": SwarmshiftPolicy,
    }


def _policy_class(name: str) -> type[PolicyBase]:
    known = _registry()
    if name not in known:
        raise ValueError(f"unknown policy '{name}'; known policies: {', '.join(sorted(known))}")
    return known[name]


def _config(cls: type[PolicyBase], overrides: Mapping[str, float] | None) -> BaseModel | None:
    overrides = dict(overrides or {})
    if cls.params_model is None:
        if overrides:
            raise ValueError(f"policy {cls.name} takes no parameters")
        return None
    unknown = sorted(set(overrides) - set(cls.params_model.model_fields))
    if unknown:
        raise ValueError(f"unknown parameter '{unknown[0]}' for policy {cls.name}")
    return cls.params_model.model_validate(overrides)


def policy_names() -> list[str]:
    return sorted(_registry())


def policy_params(
    name: str, overrides: Mapping[str, float] | None = None
) -> dict[str, float] | None:
    """The parameters a run of this policy uses: its defaults with `overrides` applied."""
    config = _config(_policy_class(name), overrides)
    return None if config is None else config.model_dump()


def get_policy(
    name: str, ctx: PolicyContext, overrides: Mapping[str, float] | None = None
) -> Policy:
    cls = _policy_class(name)
    return cls(ctx, _config(cls, overrides))
