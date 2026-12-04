"""Hungarian: re-solve the assignment of everyone seen as free to every waiting task.

The engine asks again whenever someone becomes free or takes a task, so the solve runs on
every decision with no debounce, which gives the baseline its best showing. Cost is
estimated travel to the first aisle, plus the task's standard time, plus a lateness term
that stays 0 until tasks carry due times. A pair the person isn't licensed for is never
assigned.
"""

from __future__ import annotations

import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from scipy.optimize import linear_sum_assignment

from swarmshift.observe.state import ObservedState, PersonView
from swarmshift.policies.base import Choice, PolicyBase

INFEASIBLE = 1e9


class HungarianParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    w_late_s_per_min: float = Field(60.0, ge=0)  # untuned default: seconds per minute late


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
        entries = [est.entry(t.first_aisle) for t in tasks]
        work = np.array([est.task_s(t) for t in tasks])
        late_min = np.zeros(len(tasks))  # no due times yet
        base = work + self._w_late * late_min
        travel: dict[str, np.ndarray] = {}
        allowed: dict[frozenset[str], np.ndarray] = {}
        cost = np.empty((len(people), len(tasks)))
        for i, p in enumerate(people):
            if p.node not in travel:
                travel[p.node] = np.array([est.travel_s(p.node, e) for e in entries])
            if p.licences not in allowed:
                allowed[p.licences] = np.array([t.cls in p.licences for t in tasks])
            cost[i] = np.where(allowed[p.licences], travel[p.node] + base, INFEASIBLE)
        rows, cols = linear_sum_assignment(cost)
        me = people.index(person)
        mine = cols[rows == me]
        if len(mine) == 0 or cost[me, mine[0]] >= INFEASIBLE:
            return None
        j = int(mine[0])
        total, trip, job = float(cost[me, j]), float(travel[person.node][j]), float(work[j])
        reason = (
            f"Hungarian · {len(people)} free × {len(tasks)} waiting · "
            f"cost {total:.0f} s ({trip:.0f} travel + {job:.0f} work)"
        )
        scores = {
            "cost": total,
            "travel_s": trip,
            "task_s": job,
            "free": float(len(people)),
            "waiting": float(len(tasks)),
        }
        return Choice(task_id=tasks[j].id, reason=reason, scores=scores)

    @property
    def _w_late(self) -> float:
        assert isinstance(self.config, HungarianParams)
        return self.config.w_late_s_per_min
