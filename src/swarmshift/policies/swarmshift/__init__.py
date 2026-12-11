"""Swarmshift: the threshold dispatcher and the aisle controller, as one policy."""

from __future__ import annotations

from pydantic import BaseModel

from swarmshift.log.models import GateState
from swarmshift.observe.state import ObservedState, PersonView
from swarmshift.policies.base import Choice, Placement, PolicyBase, PolicyContext, Route
from swarmshift.policies.swarmshift.aisles import AisleController
from swarmshift.policies.swarmshift.dispatcher import Dispatcher
from swarmshift.policies.swarmshift.overflow import OverflowPlacer
from swarmshift.policies.swarmshift.params import SwarmshiftParams


class SwarmshiftPolicy(PolicyBase):
    name = "swarmshift"
    params_model = SwarmshiftParams
    separates_trucks = True
    live_lists = True  # handheld lists follow the latest records and hints (spec §5.5)

    def __init__(self, ctx: PolicyContext, config: BaseModel | None = None) -> None:
        super().__init__(ctx, config)
        assert isinstance(self.config, SwarmshiftParams)
        self.dispatcher = Dispatcher(self.config, ctx.ties, ctx.estimator, ctx.roster)
        self.aisles = AisleController(self.config.k_star, self.config.t_hold_s)
        self.backout_after_s = self.config.t_backout_s
        self.overflow = OverflowPlacer(ctx.layout, ctx.estimator, self.config.overflow_congestion_s)

    def place_overflow(self, state: ObservedState, sku: str, origin: str) -> Placement | None:
        return self.overflow.place(state, sku, origin)

    def choose(self, state: ObservedState, person: PersonView) -> Choice | None:
        choice = self.dispatcher.choose(
            state, person, lambda aisle: self.aisles.gate(state, aisle) == "open"
        )
        if choice is not None:
            cls = next(t.cls for t in state.waiting if t.id == choice.task_id)
            self.dispatcher.record(person, cls)
        return choice

    def next_aisle(
        self, state: ObservedState, person: PersonView, remaining: tuple[str, ...]
    ) -> Route:
        return self.aisles.next_aisle(state, remaining)

    def detour(
        self, state: ObservedState, person: PersonView, aisle: str, remaining: tuple[str, ...]
    ) -> Route | None:
        return self.aisles.detour(state, aisle, remaining)

    def admit(self, state: ObservedState, person: PersonView, aisle: str, held_ms: int) -> int:
        return self.aisles.admit(state, aisle, held_ms)

    def admit_truck(self, state: ObservedState, aisle: str, held_ms: int) -> int:
        return self.aisles.admit_truck(state, aisle, held_ms)

    def gate(self, state: ObservedState, aisle: str) -> GateState:
        return self.aisles.gate(state, aisle)
