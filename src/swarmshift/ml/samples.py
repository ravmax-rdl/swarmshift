"""Training rows a run collects beside its log when asked (`run(spec, collect=True)`).

The models' features are built by the same code inside the simulation whether a model is
being trained or used, so training and use cannot drift apart.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Samples:
    forecast: list[Any] = field(default_factory=list)  # one row per class per forecast tick
    tasks: list[Any] = field(default_factory=list)  # one row per task done
    scans: list[Any] = field(default_factory=list)  # one row per SKU scan that arrived
    flow: list[Any] = field(default_factory=list)  # aisle occupancy and picks, per run

    def extend(self, other: Samples) -> None:
        self.forecast += other.forecast
        self.tasks += other.tasks
        self.scans += other.scans
        self.flow += other.flow
