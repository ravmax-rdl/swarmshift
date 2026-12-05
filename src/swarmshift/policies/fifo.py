"""FIFO: today's manual practice. A fixed role per person, oldest task first in that role."""

from __future__ import annotations

from swarmshift.observe.state import ObservedState, PersonView
from swarmshift.policies.base import ROLE_CLASSES, Choice, PolicyBase, can_take


class FifoPolicy(PolicyBase):
    name = "fifo"

    def choose(self, state: ObservedState, person: PersonView) -> Choice | None:
        allowed = ROLE_CLASSES.get(person.role, frozenset())
        candidates = [t for t in state.waiting if t.cls in allowed and can_take(state, person, t)]
        if not candidates:
            return None
        task = min(candidates, key=lambda t: (t.created_ms, t.id))
        waited_min = (state.now_ms - task.created_ms) / 60_000
        reason = (
            f"FIFO · oldest {task.cls} task in role {person.role} · waited {waited_min:.1f} min"
        )
        return Choice(task_id=task.id, reason=reason, scores={})
