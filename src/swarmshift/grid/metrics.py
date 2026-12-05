"""A run's KPIs and reported figures, read from its log alone (spec §5.6).

Every figure is a number or None, where the run has nothing to measure: no orders due, no
temporary staff, no picks in the last hour. All of them are "in simulation, synthetic data".
"""

from __future__ import annotations

import itertools
import math
from collections import Counter
from dataclasses import dataclass
from typing import Literal

from swarmshift.log.models import RunLog
from swarmshift.sim.world import BLOCKED_REASONS

HOUR_MS = 3_600_000
MIN_MS = 60_000
VEHICLE_LICENCES = frozenset({"reach", "forklift"})
GROUPS = ("permanent", "temporary")


@dataclass(frozen=True)
class Metric:
    label: str
    unit: str  # "min", "share", "picks", "lines/h", "km", "tasks", "catches", "records", "h"
    better: Literal["lower", "higher"] | None  # None: reported, not a goal
    points: bool = False  # compared in percentage points, not relative change


METRICS: dict[str, Metric] = {
    "idle_min": Metric("Idle while work waits (KPI 1)", "min", "lower"),
    "idle_people_min": Metric("Idle while work waits, people", "min", "lower"),
    "idle_vehicles_min": Metric("Idle while work waits, vehicles", "min", "lower"),
    "blocked_min": Metric("Blocked in aisles (KPI 2)", "min", "lower"),
    "on_time_share": Metric("Orders on their truck (KPI 3)", "share", "higher", points=True),
    "wrong_location_picks": Metric("Wrong-location picks (KPI 4)", "picks", "lower"),
    "lines_per_hour": Metric("Lines picked per hour", "lines/h", "higher"),
    "walk_km": Metric("Distance walked", "km", "lower"),
    "drive_km": Metric("Distance driven", "km", "lower"),
    "tasks_done_permanent": Metric("Tasks done, permanent staff", "tasks", None),
    "tasks_done_temporary": Metric("Tasks done, temporary staff", "tasks", None),
    "heavy_share_permanent": Metric("Heavy share of tasks, permanent staff", "share", None),
    "heavy_share_temporary": Metric("Heavy share of tasks, temporary staff", "share", None),
    "unseen_picker_catches": Metric("Unseen pickers the driver's check caught", "catches", None),
    "stale_records": Metric("Stale check-ins the driver's check cleared", "records", None),
    "blocked_share": Metric("Blocked share of time on foot", "share", "lower"),
    "overtime_h": Metric("Overtime to pick the lists due", "h", "lower"),
}


def overtime_hours(
    remaining_lines: int, last_hour_lines: int, last_hour_pickers: int
) -> float | None:
    """Picker-hours to pick what is left at the last hour's pace per picker. None when
    lines are left and nobody picked in the last hour, so there is no pace to go by."""
    if remaining_lines == 0:
        return 0.0
    if last_hour_lines == 0:
        return None
    return remaining_lines * last_hour_pickers / last_hour_lines


def _minutes(ms: int | None) -> float | None:
    return None if ms is None else ms / MIN_MS


def _share(part: int | None, whole: int | None) -> float | None:
    return part / whole if part is not None and whole else None


def run_metrics(log: RunLog) -> dict[str, float | None]:
    """Every figure in METRICS, in its order."""
    header, s = log.header, log.summary
    shift_ms = header.shift_ms
    at = {n.id: (n.x, n.y) for n in header.layout.nodes}
    people = {a.id: a for a in header.agents if a.kind == "picker"}
    # On foot: people present who drive nothing. A driver's waits go on the vehicle's track.
    on_foot = {
        a.id for a in people.values() if not a.absent and not VEHICLE_LICENCES & set(a.licences)
    }

    walk_m = drive_m = 0.0
    blocked_ms = breaks_ms = 0
    true_picks: Counter[str] = Counter()  # task -> lines picked at their true face
    last_hour_lines, last_hour_pickers = 0, set()
    due_lines: dict[str, int] = {}  # pick list -> lines, for lists with a truck this shift
    done: set[str] = set()
    stale = 0
    for e in log.events:
        if e.type == "move":
            metres = sum(math.dist(at[a], at[b]) for a, b in itertools.pairwise(e.path))
            if e.agent in people:
                walk_m += metres
            else:
                drive_m += metres
        elif e.type == "wait" and e.agent in on_foot:
            if e.reason == "break":
                breaks_ms += e.t1 - e.t
            elif e.reason in BLOCKED_REASONS:
                blocked_ms += e.t1 - e.t
        elif e.type == "pick" and not e.wrong_location:
            true_picks[e.task] += 1
            if e.t1 > shift_ms - HOUR_MS:
                last_hour_lines += 1
                last_hour_pickers.add(e.agent)
        elif e.type == "task_created" and e.cls == "pick" and e.due is not None:
            due_lines[e.task] = e.lines
        elif e.type == "task_done":
            done.add(e.task)
        elif e.type == "safety_check" and e.stale:
            stale += len(e.stale)

    remaining = sum(max(0, n - true_picks[t]) for t, n in due_lines.items() if t not in done)
    on_foot_ms = len(on_foot) * shift_ms - breaks_ms
    groups = s.groups or {}
    m: dict[str, float | None] = {
        "idle_min": _minutes(s.idle_while_queued_ms),
        "idle_people_min": _minutes(s.idle_people_ms),
        "idle_vehicles_min": _minutes(s.idle_vehicles_ms),
        "blocked_min": _minutes(s.blocked_ms),
        "on_time_share": _share(s.orders_on_time, s.orders_due),
        "wrong_location_picks": s.wrong_location_picks,
        "lines_per_hour": sum(true_picks.values()) / (shift_ms / HOUR_MS),
        "walk_km": walk_m / 1000,
        "drive_km": drive_m / 1000,
        "unseen_picker_catches": s.unseen_picker_catches,
        "stale_records": stale,
        "blocked_share": _share(blocked_ms, on_foot_ms if on_foot_ms > 0 else None),
        "overtime_h": overtime_hours(remaining, last_hour_lines, len(last_hour_pickers)),
    }
    for g in GROUPS:
        tasks = groups.get(g)
        m[f"tasks_done_{g}"] = tasks.tasks_done if tasks else None
        m[f"heavy_share_{g}"] = _share(tasks.heavy_done, tasks.tasks_done) if tasks else None
    return {key: m[key] for key in METRICS}
