"""The threshold dispatcher: who does what next, by the response-threshold rule.

Each task class j has a stimulus s_j = a·(waiting) + b·(oldest age, min) + c·(urgency) +
d·(forecast arrivals in the next 30 minutes); the forecast term is 0 with the forecaster
off. Urgency sums, over the class's waiting tasks with a due time still ahead, max(0, 1 -
slack/30 min), where slack is the time to the due time less the task's standard time: 0 with
half an hour to spare, 1 with none. Once the truck has left, doing the task sooner can't
save it, so it adds nothing. Person i takes class j with P_ij = s_j² / (s_j² + θ_ij²), and
the dispatcher offers the licensed class with the highest P that has waiting work. Doing a
class lowers that threshold by ξ and raises the person's others by φ, within bounds, so
people drift toward the work that needs them. Equal P is settled by the run's seeded
tie-break stream.

The reserve pool (spec §5.5): the R people with the most licences who hold the count
licence and another keep counting while the total stimulus over every class is below Ŝ.
They are released above Ŝ and go back below 0.8·Ŝ.

Fairness limits come first (spec §5.5): after `heavy_cap` heavy tasks in a row a person
is offered light work if any waits, and a heavy task that would end after the shift is
not offered while other work waits. Both are soft, so nobody idles while work waits.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable

import numpy as np

from swarmshift.observe.state import ObservedState, PersonView, TaskView, classes_for
from swarmshift.policies.base import ROLE_CLASSES, Choice, can_take
from swarmshift.policies.estimate import Estimator
from swarmshift.policies.swarmshift.params import SwarmshiftParams

URGENCY_HORIZON_MIN = 30.0  # slack at which a task starts to count as urgent
RESERVE_RETURN = 0.8  # the pool goes back to counting below this share of Ŝ

CLASS_LABELS = {
    "pick": "Pick",
    "replenish": "Replenishment",
    "putaway": "Putaway",
    "unload": "Unload",
    "load": "Load",
    "count": "Cycle count",
}


def _label(cls: str) -> str:
    return CLASS_LABELS.get(cls, cls.capitalize())


class Dispatcher:
    def __init__(
        self,
        params: SwarmshiftParams,
        ties: np.random.Generator,
        estimator: Estimator,
        roster: tuple[PersonView, ...] = (),
    ) -> None:
        self.p = params
        self.ties = ties
        self.est = estimator
        self._theta: dict[str, dict[str, float]] = {}
        counters = [p for p in roster if "count" in p.licences and len(p.licences) > 1]
        counters.sort(key=lambda p: (-len(p.licences), p.id))
        self.pool = frozenset(p.id for p in counters[: params.reserve_size])
        self.counting = True  # the pool starts out counting

    def _thresholds(self, person: PersonView) -> dict[str, float]:
        if person.id not in self._theta:
            primary = ROLE_CLASSES.get(person.role, frozenset())
            self._theta[person.id] = {
                cls: self.p.theta_primary if cls in primary else self.p.theta_other
                for cls in classes_for(person.licences)
            }
        return self._theta[person.id]

    def threshold(self, person: PersonView, cls: str) -> float:
        return self._thresholds(person)[cls]

    @staticmethod
    def _oldest_min(state: ObservedState, tasks: list[TaskView]) -> float:
        return (state.now_ms - min(t.created_ms for t in tasks)) / 60_000

    def _urgent(self, state: ObservedState, task: TaskView) -> float:
        if task.due_ms is None or task.due_ms <= state.now_ms:
            return 0.0  # no due time, or its truck has already left
        task_s = self.est.task_s(task, state.occupancy.get(task.first_aisle, 0))
        slack_min = (task.due_ms - state.now_ms) / 60_000 - task_s / 60
        return max(0.0, 1.0 - slack_min / URGENCY_HORIZON_MIN)

    def urgency(self, state: ObservedState, tasks: list[TaskView]) -> float:
        return sum(self._urgent(state, t) for t in tasks)

    def _stimulus(self, state: ObservedState, tasks: list[TaskView], cls: str) -> float:
        if not tasks:
            return 0.0
        s = (
            self.p.a * len(tasks)
            + self.p.b * self._oldest_min(state, tasks)
            + self.p.c * self.urgency(state, tasks)
        )
        if state.forecast:  # with the forecaster off, s is exactly what it always was
            s += self.p.d * state.forecast.get(cls, 0.0)
        return s

    def stimulus(self, state: ObservedState, cls: str) -> float:
        return self._stimulus(state, [t for t in state.waiting if t.cls == cls], cls)

    def total_stimulus(self, state: ObservedState) -> float:
        return sum(self.stimulus(state, cls) for cls in sorted({t.cls for t in state.waiting}))

    def _reserve(self, state: ObservedState) -> float:
        """Release the pool above Ŝ, bring it back below 0.8·Ŝ; the total stimulus."""
        total = self.total_stimulus(state)
        if self.counting and total > self.p.reserve_release:
            self.counting = False
        elif not self.counting and total < RESERVE_RETURN * self.p.reserve_release:
            self.counting = True
        return total

    def record(self, person: PersonView, cls: str) -> None:
        thresholds = self._thresholds(person)
        for k in thresholds:
            if k == cls:
                thresholds[k] = max(self.p.theta_min, thresholds[k] - self.p.xi)
            else:
                thresholds[k] = min(self.p.theta_max, thresholds[k] + self.p.phi)

    def choose(
        self, state: ObservedState, person: PersonView, is_open: Callable[[str], bool]
    ) -> Choice | None:
        offered = [t for t in state.waiting if can_take(state, person, t)]
        total = self._reserve(state)
        if not offered:
            return None
        counts = [t for t in offered if t.cls == "count"]
        if person.id in self.pool and self.counting and counts:
            task = min(counts, key=lambda t: (not t.flagged, t.created_ms, t.id))
            release = self.p.reserve_release
            reason = (
                f"{_label('count')} · reserve pool · total stimulus {total:.0f} below {release:.0f}"
            )
            return Choice(task.id, reason, {"S.total": total, "S.release": release})
        offered, note = self._fair(state, person, offered)
        by_class: dict[str, list[TaskView]] = defaultdict(list)
        for t in offered:
            by_class[t.cls].append(t)
        rows: dict[str, tuple[float, float, float]] = {}  # cls -> (P, s, theta)
        for cls in sorted(by_class):
            s, theta = self._stimulus(state, by_class[cls], cls), self.threshold(person, cls)
            rows[cls] = (s * s / (s * s + theta * theta), s, theta)
        best = max(p for p, _, _ in rows.values())
        tied = [cls for cls, (p, _, _) in rows.items() if p == best]
        cls = tied[0] if len(tied) == 1 else str(self.ties.choice(tied))

        candidates = by_class[cls]
        if cls == "pick":  # skip lists that start at a capped aisle, unless every one does
            candidates = [t for t in candidates if is_open(t.first_aisle)] or candidates
        task = min(candidates, key=lambda t: (-self._score(state, person, t), t.created_ms, t.id))

        n, age = len(by_class[cls]), self._oldest_min(state, by_class[cls])
        reason = f"{_label(cls)} · {n} waiting · oldest {age:.0f} min"
        due_soon = sum(1 for t in by_class[cls] if self._urgent(state, t) > 0)
        if due_soon:
            reason += f" · {due_soon} due soon"
        reason += f" · P {rows[cls][0]:.2f}"
        others = [(p, c) for c, (p, _, _) in rows.items() if c != cls]
        if others:
            p2, c2 = min(others, key=lambda pc: (-pc[0], pc[1]))  # highest P, then name
            reason += f" (next: {_label(c2)} {p2:.2f})"
        reason += note
        scores: dict[str, float] = {}
        for c, (p, s, theta) in rows.items():
            scores |= {f"P.{c}": p, f"s.{c}": s, f"theta.{c}": theta}
        return Choice(task_id=task.id, reason=reason, scores=scores)

    def _fair(
        self, state: ObservedState, person: PersonView, tasks: list[TaskView]
    ) -> tuple[list[TaskView], str]:
        """The tasks the fairness limits leave, and the note for the reason line."""
        note = ""
        light = [t for t in tasks if not t.heavy]
        if person.heavy_in_row >= self.p.heavy_cap and light and len(light) < len(tasks):
            tasks, note = light, f" · fairness: {person.heavy_in_row} heavy in a row"
        if state.shift_end_ms is not None:
            in_time = [t for t in tasks if not (t.heavy and self._ends_late(state, person, t))]
            if in_time and len(in_time) < len(tasks):
                tasks, note = in_time, " · fairness: shift ends soon"
        return tasks, note

    def _ends_late(self, state: ObservedState, person: PersonView, task: TaskView) -> bool:
        assert state.shift_end_ms is not None
        task_s = self.est.task_s(task, state.occupancy.get(task.first_aisle, 0))
        busy_s = self.est.to_start_s(person.node, task) + task_s
        return state.now_ms + busy_s * 1000 > state.shift_end_ms

    def _score(self, state: ObservedState, person: PersonView, task: TaskView) -> float:
        """Age in seconds, less λ times the travel to the task's start."""
        age_s = (state.now_ms - task.created_ms) / 1000
        if self.p.travel_weight == 0:
            return age_s
        travel = self.est.to_start_s(person.node, task)
        return age_s - self.p.travel_weight * travel
