"""The policy interface and registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from swarmshift.observe.state import ObservedState, PersonView

ROLE_CLASSES: dict[str, frozenset[str]] = {
    "pick": frozenset({"pick"}),
    "count": frozenset({"count"}),
}


@dataclass(frozen=True)
class Choice:
    task_id: str
    reason: str
    scores: dict[str, float] = field(default_factory=dict)


class Policy(Protocol):
    name: str

    def choose(self, state: ObservedState, person: PersonView) -> Choice | None: ...


def _registry() -> dict[str, type]:
    from swarmshift.policies.fifo import FifoPolicy

    return {"fifo": FifoPolicy}


def policy_names() -> list[str]:
    return sorted(_registry())


def get_policy(name: str) -> Policy:
    known = _registry()
    if name not in known:
        raise ValueError(f"unknown policy '{name}'; known policies: {', '.join(sorted(known))}")
    return known[name]()
