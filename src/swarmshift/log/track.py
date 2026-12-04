"""Turn a mover's hops and waits into compact move and wait events.

A mover reports every single hop and wait. `Track` keeps one pending item and merges the
next one into it when they continue each other, so a walk down an aisle becomes one
`move` event and an idle picker gets one `assignment` wait across many export ticks.
"""

from __future__ import annotations

from dataclasses import dataclass

from swarmshift.log.models import MoveEvent, WaitEvent, WaitReason
from swarmshift.log.writer import LogWriter, to_ms


@dataclass
class _Leg:
    t: int
    t1: int
    path: list[str]
    speed: float | None = None


@dataclass
class _Wait:
    t: int
    t1: int
    reason: WaitReason
    node: str


class Track:
    def __init__(self, writer: LogWriter, agent: str) -> None:
        self._writer = writer
        self._agent = agent
        self._pending: _Leg | _Wait | None = None

    @property
    def agent(self) -> str:
        return self._agent

    def hop(self, frm: str, to: str, t0_s: float, t1_s: float, speed: float | None = None) -> None:
        """One hop. It joins the pending leg if it continues it at the same speed, so a
        replay that moves along a leg at constant speed shows a speed change as a new leg."""
        t0, t1 = to_ms(t0_s), to_ms(t1_s)
        p = self._pending
        if isinstance(p, _Leg) and p.t1 == t0 and p.path[-1] == frm and p.speed == speed:
            p.path.append(to)
            p.t1 = t1
            return
        self.flush()
        self._pending = _Leg(t0, t1, [frm, to], speed)

    def wait(self, node: str, reason: WaitReason, t0_s: float, t1_s: float) -> None:
        t0, t1 = to_ms(t0_s), to_ms(t1_s)
        if t1 <= t0:
            return
        p = self._pending
        if isinstance(p, _Wait) and p.t1 == t0 and p.node == node and p.reason == reason:
            p.t1 = t1
            return
        self.flush()
        self._pending = _Wait(t0, t1, reason, node)

    def flush(self) -> None:
        p, self._pending = self._pending, None
        if isinstance(p, _Leg):
            self._writer.emit(MoveEvent(t=p.t, t1=p.t1, agent=self._agent, path=p.path))
        elif isinstance(p, _Wait):
            self._writer.emit(
                WaitEvent(t=p.t, t1=p.t1, agent=self._agent, reason=p.reason, node=p.node)
            )
