"""Greedy: a free person takes the nearest waiting task they are licensed for, in any class."""

from __future__ import annotations

from swarmshift.observe.state import ObservedState, PersonView
from swarmshift.policies.base import Choice, PolicyBase


class GreedyPolicy(PolicyBase):
    name = "greedy"

    def choose(self, state: ObservedState, person: PersonView) -> Choice | None:
        est = self.ctx.estimator
        best = None
        for t in state.waiting:
            if t.cls not in person.licences:
                continue
            key = (est.travel_s(person.node, est.entry(t.first_aisle)), t.created_ms, t.id)
            if best is None or key < best[0]:
                best = (key, t)
        if best is None:
            return None
        (travel_s, _, _), task = best
        reason = (
            f"Greedy · nearest {task.cls} task · {travel_s:.0f} s away "
            f"(first aisle {task.first_aisle})"
        )
        return Choice(task_id=task.id, reason=reason, scores={"travel_s": travel_s})
