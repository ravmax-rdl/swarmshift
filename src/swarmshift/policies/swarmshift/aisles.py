"""The aisle controller: a soft cap k* on each aisle's observed occupancy.

A gate is closed while an aisle holds k* or more checked-in pickers and open below that.
The spec's "closes at k*, reopens at k*-1" is the same single level with whole-number
counts. A picker whose next aisle is closed visits the first open aisle on its list
instead; with every aisle closed, it heads for the first and waits at the entry for up to
T_hold before going in anyway, so a full floor never deadlocks.
"""

from __future__ import annotations

from swarmshift.log.models import GateState
from swarmshift.observe.state import ObservedState
from swarmshift.policies.base import Route


class AisleController:
    def __init__(self, k_star: int, t_hold_s: float) -> None:
        self.k_star = k_star
        self.t_hold_ms = round(t_hold_s * 1000)

    def gate(self, state: ObservedState, aisle: str) -> GateState:
        return "closed" if state.occupancy.get(aisle, 0) >= self.k_star else "open"

    def next_aisle(self, state: ObservedState, remaining: tuple[str, ...]) -> Route:
        first = remaining[0]
        if self.gate(state, first) == "open":
            return Route(first)
        for aisle in remaining[1:]:
            if self.gate(state, aisle) == "open":
                occ = state.occupancy.get(first, 0)
                return Route(aisle, f"{first} at cap {occ}/{self.k_star} → {aisle} first")
        return Route(first, f"all aisles at cap → wait at {first}")

    def admit(self, state: ObservedState, aisle: str, held_ms: int) -> int:
        if self.gate(state, aisle) == "open":
            return 0
        return max(0, self.t_hold_ms - held_ms)
