"""Snapshots of what the system can see, handed to policies."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class TaskView:
    id: str
    cls: str
    created_ms: int
    visible_ms: int
    first_aisle: str
    aisles: tuple[str, ...] = ()  # aisles the list visits in S-shape order, by recorded faces
    lines: int = 0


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
    free: tuple[PersonView, ...] = ()  # seen as free, sorted by id
    occupancy: Mapping[str, int] = field(default_factory=dict)  # pickers checked in, per aisle
