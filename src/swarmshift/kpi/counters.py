"""KPI 1 (idle-while-queued) and KPI 2 (aisle-blocked) counters, on the true state.

Idle-while-queued counts a person while they are free and at least one task they are
licensed for waits unassigned. It integrates continuously: before every state change the
interval since the last change is added once per such person.
"""

from __future__ import annotations

from collections import Counter

from swarmshift.log.models import KpiEvent, RunSummary
from swarmshift.log.writer import to_ms


class KpiCounters:
    def __init__(self, people: dict[str, frozenset[str]]) -> None:
        self._licences = dict(people)
        self._free: dict[str, bool] = {p: False for p in people}
        self._waiting: Counter[str] = Counter()
        self._last_ms = 0
        self._idle_ms = 0
        self._blocked_ms = 0
        self._done = 0

    def _advance(self, now_s: float) -> None:
        now_ms = to_ms(now_s)
        idle_people = sum(
            1
            for person, free in self._free.items()
            if free and any(self._waiting[cls] > 0 for cls in self._licences[person])
        )
        self._idle_ms += (now_ms - self._last_ms) * idle_people
        self._last_ms = now_ms

    def set_free(self, now_s: float, person: str, free: bool) -> None:
        self._advance(now_s)
        self._free[person] = free

    def task_waiting(self, now_s: float, cls: str, delta: int) -> None:
        self._advance(now_s)
        self._waiting[cls] += delta

    def add_blocked(self, ms: int) -> None:
        self._blocked_ms += ms

    def task_done(self) -> None:
        self._done += 1

    def snapshot(self, now_s: float) -> KpiEvent:
        self._advance(now_s)
        return KpiEvent(
            t=to_ms(now_s),
            idle_while_queued_ms=self._idle_ms,
            blocked_ms=self._blocked_ms,
            tasks_done=self._done,
            tasks_waiting=sum(self._waiting.values()),
        )

    def summary(self, now_s: float, tasks_created: int, tasks_unfinished: int) -> RunSummary:
        self._advance(now_s)
        return RunSummary(
            idle_while_queued_ms=self._idle_ms,
            blocked_ms=self._blocked_ms,
            tasks_created=tasks_created,
            tasks_done=self._done,
            tasks_unfinished=tasks_unfinished,
        )
