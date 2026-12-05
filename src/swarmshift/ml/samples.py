"""Training rows a run collects beside its log when asked (`run(spec, collect=True)`).

The models' features are built by the same code inside the simulation whether a model is
being trained or used, so training and use cannot drift apart.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np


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


@dataclass(frozen=True)
class Table:
    """Rows of one kind as arrays: the features, and other columns by name. Workers send
    these back rather than row objects, which take several times the memory."""

    x: np.ndarray  # (rows, features)
    cols: dict[str, np.ndarray]

    def __len__(self) -> int:
        return len(self.x)

    @staticmethod
    def of(features: Sequence[Sequence[float]], width: int, **cols: Sequence) -> Table:
        x = np.array(features, dtype=float).reshape(len(features), width)
        return Table(x, {name: np.asarray(col) for name, col in cols.items()})

    @staticmethod
    def concat(tables: Sequence[Table]) -> Table:
        first = tables[0]
        return Table(
            np.concatenate([t.x for t in tables]),
            {name: np.concatenate([t.cols[name] for t in tables]) for name in first.cols},
        )
