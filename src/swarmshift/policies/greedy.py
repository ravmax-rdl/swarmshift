"""Greedy: a free person takes the nearest waiting task they can take, in any class."""

from __future__ import annotations

from swarmshift.observe.state import ObservedState, PersonView
from swarmshift.policies.base import Choice, PolicyBase, can_take


class GreedyPolicy(PolicyBase):
    name = "greedy"

    def choose(self, state: ObservedState, person: PersonView) -> Choice | None:
        est = self.ctx.estimator
        best = None
        for t in state.waiting:
            if not can_take(state, person, t):
                continue
            key = (est.to_start_s(person.node, t), t.created_ms, t.id)
            if best is None or key < best[0]:
                best = (key, t)
        if best is None:
            return None
        (travel_s, _, _), task = best
        where = f"first aisle {task.first_aisle}" if task.cls == "pick" else est.start(task)
        reason = f"Greedy · nearest {task.cls} task · {travel_s:.0f} s away ({where})"
        return Choice(task_id=task.id, reason=reason, scores={"travel_s": travel_s})
