"""KPI counters on the true state: 1 (idle-while-queued), 2 (aisle-blocked), 3 (cut-offs)
and 4 (pick visits to wrong records).

Idle-while-queued counts a person while they are free and at least one task of a class
their licences allow waits unassigned, and a vehicle while it is parked and free and a
task needing its kind waits (spec §5.6). People and vehicles are kept apart, and
`idle_while_queued_ms` is their total. It integrates continuously: before every state
change the interval since the last change is added once per idle person or vehicle.
"""

from __future__ import annotations

from collections import Counter

from swarmshift.log.models import GroupTasks, KpiEvent, RunSummary
from swarmshift.log.writer import to_ms
from swarmshift.observe.state import TASK_VEHICLE, classes_for


class KpiCounters:
    def __init__(
        self,
        people: dict[str, frozenset[str]],
        vehicles: dict[str, str] | None = None,
        groups: dict[str, str] | None = None,
    ) -> None:
        self._group = dict(groups or {})  # person -> worker group, for the fairness check
        self._by_group: dict[str, list[int]] = {
            g: [0, 0] for g in sorted(set(self._group.values()))
        }
        self._classes = {p: classes_for(lic) for p, lic in people.items()}
        self._free: dict[str, bool] = {p: False for p in people}
        self._vehicle_classes = {
            v: tuple(sorted(c for c, k in TASK_VEHICLE.items() if k == kind))
            for v, kind in (vehicles or {}).items()
        }
        self._vehicle_free: dict[str, bool] = {v: False for v in self._vehicle_classes}
        self._waiting: Counter[str] = Counter()
        self._last_ms = 0
        self._idle_people_ms = 0
        self._idle_vehicles_ms = 0
        self._blocked_ms = 0
        self._done = 0
        self._on_time = 0
        self._late = 0
        self._orders = False  # whether this run has outbound cut-offs at all
        self._catches = 0  # driver's checks that found pickers the observed state missed
        self._wrong = 0  # KPI 4: pick visits to a face where the SKU truly isn't

    def _advance(self, now_s: float) -> None:
        now_ms = to_ms(now_s)
        dt = now_ms - self._last_ms
        if dt:
            self._idle_people_ms += dt * self._idle(self._free, self._classes)
            self._idle_vehicles_ms += dt * self._idle(self._vehicle_free, self._vehicle_classes)
        self._last_ms = now_ms

    def _idle(self, free: dict[str, bool], classes: dict[str, tuple[str, ...]]) -> int:
        return sum(
            1 for who, f in free.items() if f and any(self._waiting[c] > 0 for c in classes[who])
        )

    def set_free(self, now_s: float, person: str, free: bool) -> None:
        self._advance(now_s)
        self._free[person] = free

    def set_vehicle_free(self, now_s: float, vehicle: str, free: bool) -> None:
        self._advance(now_s)
        self._vehicle_free[vehicle] = free

    def task_waiting(self, now_s: float, cls: str, delta: int) -> None:
        self._advance(now_s)
        self._waiting[cls] += delta

    def add_blocked(self, ms: int) -> None:
        self._blocked_ms += ms

    def task_done(self, person: str | None = None, heavy: bool = False) -> None:
        self._done += 1
        if person in self._group:
            counts = self._by_group[self._group[person]]
            counts[0] += 1
            counts[1] += int(heavy)

    def wrong_location(self) -> None:
        self._wrong += 1

    def catch(self) -> None:
        self._catches += 1

    def track_orders(self) -> None:
        """This run has outbound trucks, so KPI 3 is reported (0 until a truck leaves)."""
        self._orders = True

    def orders(self, on_time: int, late: int) -> None:
        self._on_time += on_time
        self._late += late

    def snapshot(self, now_s: float) -> KpiEvent:
        self._advance(now_s)
        return KpiEvent(
            t=to_ms(now_s),
            idle_while_queued_ms=self._idle_people_ms + self._idle_vehicles_ms,
            blocked_ms=self._blocked_ms,
            tasks_done=self._done,
            tasks_waiting=sum(self._waiting.values()),
            idle_people_ms=self._idle_people_ms,
            idle_vehicles_ms=self._idle_vehicles_ms,
            orders_on_time=self._on_time if self._orders else None,
            orders_late=self._late if self._orders else None,
            wrong_location_picks=self._wrong,
        )

    def summary(
        self,
        now_s: float,
        tasks_created: int,
        tasks_unfinished: int,
        orders_due: int | None = None,
    ) -> RunSummary:
        self._advance(now_s)
        return RunSummary(
            idle_while_queued_ms=self._idle_people_ms + self._idle_vehicles_ms,
            blocked_ms=self._blocked_ms,
            tasks_created=tasks_created,
            tasks_done=self._done,
            tasks_unfinished=tasks_unfinished,
            idle_people_ms=self._idle_people_ms,
            idle_vehicles_ms=self._idle_vehicles_ms,
            orders_due=orders_due,
            orders_on_time=self._on_time if self._orders else None,
            orders_late=self._late if self._orders else None,
            wrong_location_picks=self._wrong,
            unseen_picker_catches=self._catches,
            groups={
                g: GroupTasks(tasks_done=d, heavy_done=h) for g, (d, h) in self._by_group.items()
            }
            or None,
        )
