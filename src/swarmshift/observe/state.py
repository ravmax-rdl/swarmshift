"""Snapshots of what the system can see, handed to policies."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TaskView:
    id: str
    cls: str
    created_ms: int
    visible_ms: int
    first_aisle: str


@dataclass(frozen=True)
class PersonView:
    id: str
    licences: frozenset[str]
    role: str
    node: str


@dataclass(frozen=True)
class ObservedState:
    now_ms: int
    waiting: tuple[TaskView, ...]  # visible and unassigned
