"""Where Swarmshift puts a pallet when bulk reserve is full (spec §5.5).

Larder: the free overflow slot that feeds the SKU's recorded face fastest, ties to the
quieter aisle. It is worth what it saves on each replenishment against the nearest slot to
staging, which the baselines use. Its risk is the congestion it adds: `congestion_s` for
each person, truck and waiting pick list in its aisle. When the risk is larger, the pallet
is split across two free slots in different aisles, the quietest first, so no one aisle
carries its replenishments. With free slots in one aisle only, it stays whole in the larder.
With the forecaster on, an aisle's load also counts the pick lists forecast for the next 30
minutes, times the share of the shift's lists that visit it.

The recorded face is the layout's slotting, as the WMS had it at shift start: a policy does
not see the records a count corrects during the shift.
"""

from __future__ import annotations

from swarmshift.floor.layout import Layout
from swarmshift.observe.state import ObservedState
from swarmshift.policies.base import Placement, aisle_of, nearest_overflow
from swarmshift.policies.estimate import Estimator


class OverflowPlacer:
    def __init__(self, layout: Layout, estimator: Estimator, congestion_s: float) -> None:
        self.layout = layout
        self.est = estimator
        self.congestion_s = congestion_s

    def load(self, state: ObservedState, aisle: str) -> float:
        lists = sum(1 for t in state.waiting if t.cls == "pick" and aisle in t.aisles)
        load = state.occupancy.get(aisle, 0) + state.trucks.get(aisle, 0) + lists
        if state.forecast:
            load += state.forecast.get("pick", 0.0) * state.aisle_share.get(aisle, 0.0)
        return load

    def place(self, state: ObservedState, sku: str, origin: str) -> Placement | None:
        free = state.free_overflow
        if not free:
            return None
        face = self.layout.faces[sku].slot
        load = {a: self.load(state, a) for a in sorted({aisle_of(s) for s in free})}
        feed = {s: self.est.feed_s(s, face) for s in free}
        larder = min(free, key=lambda s: (feed[s], load[aisle_of(s)], s))
        saved = feed[nearest_overflow(self.est, free, origin)] - feed[larder]
        busy = load[aisle_of(larder)]
        risk = self.congestion_s * busy
        quiet = sorted(free, key=lambda s: (load[aisle_of(s)], feed[s], s))
        second = next((s for s in quiet if aisle_of(s) != aisle_of(quiet[0])), None)
        if saved >= risk or second is None:
            return Placement(
                (larder,),
                "larder",
                f"larder by {aisle_of(larder)}: saves {saved:.0f} s a replenishment, "
                f"risk {risk:.0f} s",
            )
        a, b = sorted((quiet[0], second))
        return Placement(
            (a, b),
            "scatter",
            f"scatter: {aisle_of(larder)} is busy (load {busy:g}, risk {risk:.0f} s > "
            f"{saved:.0f} s saved) · {aisle_of(a)} and {aisle_of(b)}",
        )
