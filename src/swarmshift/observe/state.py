"""Snapshots of what the system can see, handed to policies."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

# The licence each class of work needs, and the vehicle it is done with (spec §5.3).
TASK_LICENCE: dict[str, str] = {
    "pick": "pick",
    "count": "count",
    "replenish": "reach",
    "putaway": "reach",
    "unload": "forklift",
    "load": "forklift",
}
TASK_VEHICLE: dict[str, str] = {
    "replenish": "reach_truck",
    "putaway": "reach_truck",
    "unload": "forklift",
    "load": "forklift",
}


def classes_for(licences: frozenset[str] | set[str]) -> tuple[str, ...]:
    """The classes of work these licences allow, sorted by name."""
    return tuple(sorted(cls for cls, lic in TASK_LICENCE.items() if lic in licences))


@dataclass(frozen=True)
class TaskView:
    id: str
    cls: str
    created_ms: int
    visible_ms: int
    first_aisle: str
    aisles: tuple[str, ...] = ()  # aisles the task visits in order, by recorded faces
    lines: int = 0  # pick lines, or locations to count
    start: str = ""  # where the task begins; "" means the entry of its first aisle
    end: str = ""  # where it ends; "" means the depot for work on foot
    due_ms: int | None = None  # the departure the work must make, if any
    vehicle: str | None = None  # the vehicle kind the task needs, if any
    heavy: bool = False  # pallet work, or a pick list over the weight threshold
    sku_rank: float = -1.0  # mean velocity rank of its SKUs, 0 (fastest) to 1; -1: none
    flagged: bool = False  # a count of a face the anomaly detector flagged


@dataclass(frozen=True)
class PersonView:
    id: str
    licences: frozenset[str]
    role: str
    node: str
    riding: str | None = None  # the kind of vehicle they are on, if any
    heavy_in_row: int = 0  # heavy tasks taken since their last light task or break

    def can_do(self, cls: str) -> bool:
        return TASK_LICENCE.get(cls) in self.licences


@dataclass(frozen=True)
class ObservedState:
    now_ms: int
    waiting: tuple[TaskView, ...]  # visible and unassigned
    free: tuple[PersonView, ...] = ()  # seen as free, sorted by id
    occupancy: Mapping[str, int] = field(default_factory=dict)  # pickers checked in, per aisle
    vehicles_free: Mapping[str, int] = field(default_factory=dict)  # parked and reported up
    trucks: Mapping[str, int] = field(default_factory=dict)  # trucks at or in each aisle
    backout: frozenset[str] = frozenset()  # aisles where someone is backing out
    free_reserve: int = 0  # free bulk reserve positions
    free_overflow: tuple[str, ...] = ()  # free overflow slots
    shift_end_ms: int | None = None  # when the shift ends, if the run has one
    # The forecaster's arrivals in the next 30 minutes per class, and the share of the
    # shift's pick lists that visit each aisle; empty with the forecaster off (spec §5.7).
    forecast: Mapping[str, float] = field(default_factory=dict)
    aisle_share: Mapping[str, float] = field(default_factory=dict)
