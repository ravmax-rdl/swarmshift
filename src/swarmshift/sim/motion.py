"""Movement on the floor: free-flow travel and single-file aisle lanes.

Slot rule: to move into slot k, request slot k; once it is granted, release the oldest
slot you hold if you now hold more than your length, then travel one hop. The exit hop
releases every slot when it starts. So a picker holds one slot inside an aisle and a reach
truck two adjacent slots (spec §5.2), and anyone behind a stopped mover waits. A mover
waiting for a slot that a vehicle holds waits with reason `truck`.

Back-out (spec §5.2): a mover blocked inside a lane for `backout_after_s` walks back to
the entry once every slot behind it is empty, re-checking every `recheck_s`.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Generator
from typing import Any

import simpy

from swarmshift.floor.layout import Aisle, Layout
from swarmshift.log.models import WaitReason
from swarmshift.log.track import Track
from swarmshift.log.writer import to_ms

SimGen = Generator[simpy.Event, Any, Any]
PERSON = "picker"


class Lanes:
    """One capacity-1 resource per aisle slot, and the kind of mover holding each."""

    def __init__(self, env: simpy.Environment, layout: Layout) -> None:
        self._slots = {
            slot: simpy.Resource(env, capacity=1) for aisle in layout.aisles for slot in aisle.slots
        }
        self._holder: dict[str, str] = {}

    def slot(self, slot_id: str) -> simpy.Resource:
        return self._slots[slot_id]

    def holder(self, slot_id: str) -> str | None:
        return self._holder.get(slot_id)

    def is_clear(self, slot_id: str) -> bool:
        """Nobody holds the slot and nobody waits for it."""
        res = self._slots[slot_id]
        return res.count == 0 and not res.queue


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
        *,
        aisle_speed_mps: float | None = None,
        length_slots: int = 1,
        kind: str = PERSON,
    ) -> None:
        self.env = env
        self.layout = layout
        self.lanes = lanes
        self.track = track
        self.speed_mps = speed_mps
        self.aisle_speed_mps = aisle_speed_mps or speed_mps
        self.length_slots = length_slots
        self.kind = kind
        self.node = start_node
        self.on_wait = on_wait
        self._held: deque[tuple[str, simpy.resources.resource.Request]] = deque()
        self._open_wait: tuple[str, WaitReason, float] | None = None

    # --- moving --------------------------------------------------------------------------

    def _hop(self, to: str, speed: float) -> SimGen:
        t0 = self.env.now
        yield self.env.timeout(self.layout.distance_m(self.node, to) / speed)
        self.track.hop(self.node, to, t0, self.env.now, speed)
        self.node = to

    def walk_open(self, to: str) -> SimGen:
        for nxt in self.layout.shortest_open_path(self.node, to)[1:]:
            yield from self._hop(nxt, self.speed_mps)

    def place(self, node: str) -> None:
        """Put the mover at a node without moving it: a driver stepping off at parking."""
        self.node = node

    def traverse(
        self,
        aisle: Aisle,
        stops: dict[str, float],
        on_stop: Callable[[str, float, float], None] | None = None,
        on_enter: Callable[[], None] | None = None,
        on_exit: Callable[[], None] | None = None,
        *,
        backout_after_s: float | None = None,
        recheck_s: float = 5.0,
        on_backout: Callable[[bool], None] | None = None,
    ) -> SimGen:
        """Go along an aisle's lane, stopping at `stops`. `on_enter` runs when slot 0 is
        granted (the check-in scan) and `on_exit` when the last slot is released (the
        check-out, also after a back-out). Returns the stops not visited: none after a full
        pass, or those still ahead after backing out."""
        if self.node != aisle.entry:
            raise ValueError(f"{self.node} is not the entry of {aisle.id} ({aisle.entry})")
        for i, slot in enumerate(aisle.slots):
            if i == 0:
                request = yield from self._acquire(slot)
            else:
                request = yield from self._acquire_inside(aisle, i, backout_after_s, recheck_s)
                if request is None:
                    if on_backout is not None:
                        on_backout(True)
                    yield from self._back_out(aisle, i - 1)
                    if on_exit is not None:
                        on_exit()
                    if on_backout is not None:
                        on_backout(False)
                    return [s for s in aisle.slots[i:] if s in stops]
            self._hold(slot, request)
            if i == 0 and on_enter is not None:
                on_enter()
            yield from self._hop(slot, self.aisle_speed_mps)
            if slot in stops:
                t0 = self.env.now
                yield self.env.timeout(stops[slot])
                if on_stop is not None:
                    on_stop(slot, t0, self.env.now)
        self._release_all()
        if on_exit is not None:
            on_exit()
        yield from self._hop(aisle.exit, self.aisle_speed_mps)
        return []

    def _back_out(self, aisle: Aisle, at: int) -> SimGen:
        """Walk back from slot `at` to the entry, slot by slot, then off the lane."""
        for j in range(at - 1, -1, -1):
            request = yield from self._acquire(aisle.slots[j])
            self._hold(aisle.slots[j], request)
            yield from self._hop(aisle.slots[j], self.aisle_speed_mps)
        self._release_all()
        yield from self._hop(aisle.entry, self.aisle_speed_mps)

    # --- slots and waits -----------------------------------------------------------------

    def start_wait(self, reason: WaitReason) -> None:
        """Open a wait at the current node, unless one is already open."""
        if self._open_wait is None:
            self._open_wait = (self.node, reason, self.env.now)

    def end_wait(self) -> None:
        """Close the open wait now: it is logged and counted. Does nothing if none is open."""
        self._end_wait(self.env.now)

    def _reason(self, slot: str) -> WaitReason:
        holder = self.lanes.holder(slot)
        if holder is not None and holder != PERSON:
            return "truck"
        return "entry" if self._held_count() == 0 else "slot"

    def _held_count(self) -> int:
        return len(self._held)

    def _acquire(self, slot: str) -> SimGen:
        request = self.lanes.slot(slot).request()
        if not request.triggered:
            self._open_wait = (self.node, self._reason(slot), self.env.now)
        yield request
        self._end_wait(self.env.now)
        return request

    def _acquire_inside(
        self, aisle: Aisle, i: int, backout_after_s: float | None, recheck_s: float
    ) -> SimGen:
        """Request slot i from slot i-1. With a back-out time, give up (cancel the request
        and return None) once blocked that long with every slot behind clear."""
        slot = aisle.slots[i]
        if backout_after_s is None:
            return (yield from self._acquire(slot))
        request = self.lanes.slot(slot).request()
        if request.triggered:
            yield request
            return request
        self._open_wait = (self.node, self._reason(slot), self.env.now)
        deadline = self.env.now + backout_after_s
        while True:
            wait_s = deadline - self.env.now if self.env.now < deadline else recheck_s
            yield request | self.env.timeout(wait_s)
            if request.triggered:
                self._end_wait(self.env.now)
                return request
            behind = aisle.slots[: i - 1]
            if self.env.now >= deadline and all(self.lanes.is_clear(s) for s in behind):
                request.cancel()
                self._end_wait(self.env.now)
                return None

    def _hold(self, slot: str, request: simpy.Event) -> None:
        """Hold a newly granted slot, letting go of the oldest beyond the mover's length."""
        self._held.append((slot, request))
        self.lanes._holder[slot] = self.kind
        while len(self._held) > self.length_slots:
            self._release_one(self._held.popleft())

    def _release_one(self, item: tuple[str, simpy.Event]) -> None:
        slot, request = item
        self.lanes.slot(slot).release(request)
        self.lanes._holder.pop(slot, None)

    def _release_all(self) -> None:
        while self._held:
            self._release_one(self._held.popleft())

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
