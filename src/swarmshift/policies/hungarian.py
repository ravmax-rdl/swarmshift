"""Hungarian: re-solve the assignment of everyone seen as free to every waiting task.

The engine asks again whenever someone becomes free or takes a task, so the solve runs on
every decision with no debounce, which gives the baseline its best showing. Cost is
estimated travel to the task's start, plus the task's standard time, plus w_late times the
minutes the task would be late if this person did it now. Lateness counts for the tasks
left unassigned too: one left now is assumed to start `postpone_s` later, so each pair's
cost is offset by w_late times the minutes late that leaving the task would cost. Without
the offset, more tasks than people would steer the solve away from exactly the tasks about
to miss their truck. A pair the person isn't licensed for is never assigned.
"""

from __future__ import annotations

import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from scipy.optimize import linear_sum_assignment

from swarmshift.observe.state import ObservedState, PersonView
from swarmshift.policies.base import Choice, PolicyBase, can_take

INFEASIBLE = 1e9


class HungarianParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    w_late_s_per_min: float = Field(60.0, ge=0)  # untuned default: seconds per minute late
    postpone_s: float = Field(300.0, ge=0)  # untuned: how much later a task left now starts


class HungarianPolicy(PolicyBase):
    name = "hungarian"
    params_model = HungarianParams

    def choose(self, state: ObservedState, person: PersonView) -> Choice | None:
        tasks = state.waiting  # in (created_ms, id) order
        if not tasks:
            return None
        people = [p for p in state.free if p.id != person.id] + [person]
        people.sort(key=lambda p: p.id)
        est = self.ctx.estimator
        work = np.array([est.task_s(t, state.occupancy.get(t.first_aisle, 0)) for t in tasks])
        now_s = state.now_ms / 1000
        # A due time that has passed means the truck left: no lateness can be saved.
        due = np.array(
            [
                np.inf if t.due_ms is None or t.due_ms <= state.now_ms else t.due_ms / 1000
                for t in tasks
            ]
        )
        left_min = np.maximum(0.0, now_s + self._postpone_s + work - due) / 60
        late_min: dict[tuple[str, str | None], np.ndarray] = {}
        travel: dict[tuple[str, str | None], np.ndarray] = {}
        allowed: dict[tuple[frozenset[str], str | None], np.ndarray] = {}
        cost = np.empty((len(people), len(tasks)))
        for i, p in enumerate(people):
            where = (p.node, p.riding)
            if where not in travel:
                travel[where] = np.array([est.to_start_s(p.node, t) for t in tasks])
                late_min[where] = np.maximum(0.0, now_s + travel[where] + work - due) / 60
            can = (p.licences, p.riding)
            if can not in allowed:
                allowed[can] = np.array([can_take(state, p, t) for t in tasks])
            pair = travel[where] + work + self._w_late * (late_min[where] - left_min)
            cost[i] = np.where(allowed[can], pair, INFEASIBLE)
        rows, cols = linear_sum_assignment(cost)
        me = people.index(person)
        mine = cols[rows == me]
        if len(mine) == 0 or cost[me, mine[0]] >= INFEASIBLE:
            return None
        j = int(mine[0])
        where = (person.node, person.riding)
        trip, job = float(travel[where][j]), float(work[j])
        late, left = float(late_min[where][j]), float(left_min[j])
        total = trip + job + self._w_late * late  # the pair's cost, before the offset
        reason = (
            f"Hungarian · {len(people)} free × {len(tasks)} waiting · "
            f"cost {total:.0f} s ({trip:.0f} travel + {job:.0f} work)"
        )
        if left > 0:
            reason += f" · {left:.0f} min late if left"
        scores = {
            "cost": total,
            "travel_s": trip,
            "task_s": job,
            "late_min": late,
            "late_if_left_min": left,
            "free": float(len(people)),
            "waiting": float(len(tasks)),
        }
        return Choice(task_id=tasks[j].id, reason=reason, scores=scores)

    @property
    def _w_late(self) -> float:
        assert isinstance(self.config, HungarianParams)
        return self.config.w_late_s_per_min

    @property
    def _postpone_s(self) -> float:
        assert isinstance(self.config, HungarianParams)
        return self.config.postpone_s
