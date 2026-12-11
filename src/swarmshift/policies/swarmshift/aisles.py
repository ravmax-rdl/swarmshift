"""The aisle controller: one gate per aisle, from what the system can see (spec §5.5).

Gates, highest priority first:
- `backout`: someone is backing out of the aisle. Nobody goes in until they are out.
- `truck`: a reach truck or forklift is at the entry or in the aisle. Pickers wait at the
  entry with no time limit, and the truck waits for the aisle to empty of checked-in
  pickers before it goes in, so trucks and pickers never share an aisle.
- `closed`: the aisle holds k* or more checked-in pickers. The spec's "closes at k*,
  reopens at k*-1" is the same single level with whole-number counts.
- `open`: otherwise.

A picker whose next aisle is not open visits the first open aisle on its list instead.
With none open, it heads for the first and waits at the entry: at a closed gate for up to
T_hold before going in anyway, so a full floor never deadlocks, and at a truck or back-out
gate until it opens. A picker held at an entry, because the gate closed on the way or a
truck came, is sent on to the first aisle on its list that is open by then (spec §5.5); a
list does that at most once per aisle.
"""

from __future__ import annotations

from swarmshift.log.models import GateState
from swarmshift.observe.state import ObservedState
from swarmshift.policies.base import Route

RECHECK_MS = 5_000  # an open-ended hold is re-checked at least this often


class AisleController:
    def __init__(self, k_star: int, t_hold_s: float) -> None:
        self.k_star = k_star
        self.t_hold_ms = round(t_hold_s * 1000)

    def gate(self, state: ObservedState, aisle: str) -> GateState:
        if aisle in state.backout:
            return "backout"
        if state.trucks.get(aisle, 0) > 0:
            return "truck"
        return "closed" if state.occupancy.get(aisle, 0) >= self.k_star else "open"

    def _why(self, state: ObservedState, aisle: str) -> str:
        gate = self.gate(state, aisle)
        if gate == "closed":
            return f"{aisle} at cap {state.occupancy.get(aisle, 0)}/{self.k_star}"
        return f"{aisle} {gate} gate"

    def next_aisle(self, state: ObservedState, remaining: tuple[str, ...]) -> Route:
        first = remaining[0]
        if self.gate(state, first) == "open":
            return Route(first)
        for aisle in remaining[1:]:
            if self.gate(state, aisle) == "open":
                return Route(aisle, f"{self._why(state, first)} → {aisle} first")
        if all(self.gate(state, a) == "closed" for a in remaining):
            return Route(first, f"all aisles at cap → wait at {first}")
        return Route(first, f"no aisle open → wait at {first}")

    def detour(self, state: ObservedState, aisle: str, remaining: tuple[str, ...]) -> Route | None:
        """A picker held at `aisle`'s entry: the first open aisle left on its list, which
        it visits first, or None to keep waiting."""
        if self.gate(state, aisle) == "open":
            return None
        for other in remaining:
            if other != aisle and self.gate(state, other) == "open":
                return Route(other, f"{self._why(state, aisle)} → {other} first")
        return None

    def admit(self, state: ObservedState, aisle: str, held_ms: int) -> int:
        gate = self.gate(state, aisle)
        if gate == "open":
            return 0
        if gate == "closed":
            return max(0, self.t_hold_ms - held_ms)
        return RECHECK_MS  # truck or back-out: hold until it opens

    def admit_truck(self, state: ObservedState, aisle: str, held_ms: int) -> int:
        """Hold a truck at the entry while checked-in pickers are in the aisle or someone
        is backing out; there is no time limit."""
        if aisle in state.backout or state.occupancy.get(aisle, 0) > 0:
            return RECHECK_MS
        return 0
