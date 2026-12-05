"""The task-time model (spec §5.7): how much longer than its standard time a task takes,
from assignment to done. The standard time covers the route and the handling; the model
learns what it leaves out: queues in busy aisles, searches at wrong records, and fetching
a vehicle. Every policy's estimates go through it when it is on (`Estimator.task_s`).
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import lightgbm as lgb
import numpy as np

from swarmshift.ml.samples import Table

if TYPE_CHECKING:
    from swarmshift.observe.state import TaskView
    from swarmshift.policies.estimate import Estimator

TASK_CLASSES = ("pick", "replenish", "putaway", "unload", "load", "count")
TASK_FEATURES = (
    "cls",  # the class's index in TASK_CLASSES
    "lines",  # pick lines, or locations to count
    "aisles",  # aisles visited
    "standard_s",  # the standard task time, start to end
    "path_m",  # metres along the standard route
    "occupancy",  # people the system sees checked in at the first aisle, at most 6
    "aisle_pos",  # the first aisle's place on the floor, 0 to 1; -1 for none
    "sku_rank",  # the mean velocity rank of its SKUs, 0 (fastest) to 1; -1 for none
    "heavy",
)
MAX_OCCUPANCY = 6
MIN_TASK_S = 1.0
LGB_PARAMS = {
    "objective": "regression",
    "learning_rate": 0.05,
    "num_leaves": 31,
    "min_data_in_leaf": 50,
    "deterministic": True,
    "num_threads": 1,
    "seed": 0,
    "verbose": -1,
}
ROUNDS = 300


class TaskRow(NamedTuple):
    features: tuple[float, ...]
    standard_s: float  # travel to the start from where they were, plus the standard time
    actual_s: float  # assignment to done


def task_features(view: TaskView, est: Estimator, occupancy: int) -> list[float]:
    aisles = [a.id for a in est.layout.aisles]
    if view.first_aisle in aisles:
        pos = aisles.index(view.first_aisle) / max(1, len(aisles) - 1)
    else:
        pos = -1.0
    return [
        float(TASK_CLASSES.index(view.cls)),
        float(view.lines),
        float(len(view.aisles)),
        est.standard_s(view),
        est.path_m(view),
        float(min(occupancy, MAX_OCCUPANCY)),
        pos,
        view.sku_rank,
        float(view.heavy),
    ]


class TaskTimeModel:
    def __init__(self, booster: lgb.Booster) -> None:
        self.booster = booster

    @classmethod
    def load(cls, path: Path) -> TaskTimeModel:
        return cls(lgb.Booster(model_file=str(path)))

    def save(self, path: Path) -> None:
        self.booster.save_model(str(path))

    def predict_rows(self, x: np.ndarray) -> np.ndarray:
        return np.round(self.booster.predict(x, num_threads=1), 3)

    def extra_s(self, features: list[float]) -> float:
        """Seconds beyond the standard time, to 3 decimals."""
        return float(self.predict_rows(np.array([features], dtype=float))[0])


def table(rows: Sequence[TaskRow] | Table) -> Table:
    if isinstance(rows, Table):
        return rows
    return Table.of(
        [r.features for r in rows],
        len(TASK_FEATURES),
        standard_s=np.array([r.standard_s for r in rows], dtype=float),
        actual_s=np.array([r.actual_s for r in rows], dtype=float),
    )


def train_task_times(rows: Sequence[TaskRow] | Table) -> TaskTimeModel:
    t = table(rows)
    data = lgb.Dataset(t.x, t.cols["actual_s"] - t.cols["standard_s"])
    return TaskTimeModel(lgb.train(LGB_PARAMS, data, num_boost_round=ROUNDS))


def task_time_mae(rows: Sequence[TaskRow] | Table, model) -> tuple[float, float]:
    """Mean absolute error in seconds of the model and of standard times, over every row."""
    t = table(rows)
    actual, standard = t.cols["actual_s"], t.cols["standard_s"]
    predicted = np.maximum(MIN_TASK_S, standard + model.predict_rows(t.x))
    return float(np.mean(np.abs(predicted - actual))), float(np.mean(np.abs(standard - actual)))
