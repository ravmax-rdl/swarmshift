"""Movement on the floor: free-flow walking and single-file aisle lanes.

Slot rule: to move into slot k, request slot k; once it is granted, release the slot you
hold, then travel one hop. The exit hop releases the last slot when it starts. So a mover
holds exactly one slot inside an aisle, and anyone behind a stopped mover waits.
"""

from __future__ import annotations

from collections.abc import Callable, Generator
from typing import Any

import simpy

from swarmshift.floor.layout import Aisle, Layout
from swarmshift.log.models import WaitReason
from swarmshift.log.track import Track
from swarmshift.log.writer import to_ms

SimGen = Generator[simpy.Event, Any, Any]


class Lanes:
    """One capacity-1 resource per aisle slot."""

    def __init__(self, env: simpy.Environment, layout: Layout) -> None:
        self._slots = {
            slot: simpy.Resource(env, capacity=1) for aisle in layout.aisles for slot in aisle.slots
        }

    def slot(self, slot_id: str) -> simpy.Resource:
        return self._slots[slot_id]


class Mover:
    def __init__(
        self,
        env: simpy.Environment,
        layout: Layout,
        lanes: Lanes,
        track: Track,
        speed_mps: float,
        start_node: str,
        on_wait: Callable[[WaitReason, int], None] | None = None,
    ) -> None:
        self.env = env
        self.layout = layout
        self.lanes = lanes
        self.track = track
        self.speed_mps = speed_mps
        self.node = start_node
        self.on_wait = on_wait
        self._held: tuple[str, simpy.resources.resource.Request] | None = None
        self._open_wait: tuple[str, WaitReason, float] | None = None

    # --- moving --------------------------------------------------------------------------

    def _hop(self, to: str) -> SimGen:
        t0 = self.env.now
        yield self.env.timeout(self.layout.distance_m(self.node, to) / self.speed_mps)
        self.track.hop(self.node, to, t0, self.env.now)
        self.node = to

    def walk_open(self, to: str) -> SimGen:
        for nxt in self.layout.shortest_open_path(self.node, to)[1:]:
            yield from self._hop(nxt)

    def traverse(
        self,
        aisle: Aisle,
        stops: dict[str, float],
        on_stop: Callable[[str, float, float], None] | None = None,
        on_enter: Callable[[], None] | None = None,
        on_exit: Callable[[], None] | None = None,
    ) -> SimGen:
        """Walk an aisle's lane, stopping at `stops`. `on_enter` runs when slot 0 is granted
        (the check-in scan) and `on_exit` when the last slot is released (the check-out)."""
        if self.node != aisle.entry:
            raise ValueError(f"{self.node} is not the entry of {aisle.id} ({aisle.entry})")
        for i, slot in enumerate(aisle.slots):
            request = yield from self._acquire(slot, "entry" if i == 0 else "slot")
            self._release()
            self._held = (slot, request)
            if i == 0 and on_enter is not None:
                on_enter()
            yield from self._hop(slot)
            if slot in stops:
                t0 = self.env.now
                yield self.env.timeout(stops[slot])
                if on_stop is not None:
                    on_stop(slot, t0, self.env.now)
        self._release()
        if on_exit is not None:
            on_exit()
        yield from self._hop(aisle.exit)

    # --- slots and waits -----------------------------------------------------------------

    def start_wait(self, reason: WaitReason) -> None:
        """Open a wait at the current node, unless one is already open."""
        if self._open_wait is None:
            self._open_wait = (self.node, reason, self.env.now)

    def end_wait(self) -> None:
        """Close the open wait now: it is logged and counted. Does nothing if none is open."""
        self._end_wait(self.env.now)

    def _acquire(self, slot: str, reason: WaitReason) -> SimGen:
        request = self.lanes.slot(slot).request()
        if not request.triggered:
            self._open_wait = (self.node, reason, self.env.now)
        yield request
        self._end_wait(self.env.now)
        return request

    def _release(self) -> None:
        if self._held is not None:
            slot, request = self._held
            self.lanes.slot(slot).release(request)
            self._held = None

    def _end_wait(self, now_s: float) -> None:
        if self._open_wait is None:
            return
        node, reason, t0 = self._open_wait
        self._open_wait = None
        ms = to_ms(now_s) - to_ms(t0)
        if ms <= 0:
            return
        self.track.wait(node, reason, t0, now_s)
        if self.on_wait is not None:
            self.on_wait(reason, ms)

    def close(self, now_s: float) -> None:
        """End of run: finish any open wait at `now_s` and emit pending track items."""
        self._end_wait(now_s)
        self.track.flush()
