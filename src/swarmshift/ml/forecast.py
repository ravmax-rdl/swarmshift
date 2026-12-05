"""The task-arrival forecaster (spec §5.7): how many tasks of each class arrive in the next
30 minutes, predicted at each WMS export tick from what the system has seen.

Arrivals are tasks becoming visible. Counts are left out: the sweep releases them as they
are taken, so there is nothing to forecast. The windows are half-open, (from, to]: the
tasks visible at shift start are the opening backlog, not arrivals. The baseline is the
last hour's arrivals halved, or early in the shift the last t minutes scaled to 30.
"""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

import lightgbm as lgb
import numpy as np

FORECAST_CLASSES = ("pick", "replenish", "putaway", "unload", "load")
FEATURES = (
    "cls",  # the class's index in FORECAST_CLASSES
    "clock_min",  # minutes since midnight
    "planned_lph",  # the day's planned pick lines an hour: the day type
    "last15",  # the class's arrivals in the last 15, 30 and 60 minutes
    "last30",
    "last60",
    "picks60",  # pick lists in the last 60 minutes, which drive replenishment and loading
    "backlog",  # pick lists visible and not yet done or cancelled
)
HORIZON_S = 1800
HOUR_S = 3600
LGB_PARAMS = {
    "objective": "poisson",
    "learning_rate": 0.05,
    "num_leaves": 31,
    "min_data_in_leaf": 50,
    "deterministic": True,
    "num_threads": 1,
    "seed": 0,
    "verbose": -1,
}
ROUNDS = 300


class ForecastRow(NamedTuple):
    features: tuple[float, ...]
    target: int  # what arrived in the next 30 minutes
    baseline: float  # the moving average's forecast


class ArrivalBook:
    """The arrivals the WMS has seen, by class, and which aisles the pick lists visit."""

    def __init__(self, shift_start_min: float, planned_lph: float) -> None:
        self.shift_start_min = shift_start_min
        self.planned_lph = planned_lph
        self._at: dict[str, list[float]] = {cls: [] for cls in FORECAST_CLASSES}
        self._lists = 0
        self._visits: Counter[str] = Counter()

    def visible(self, cls: str, t_s: float, aisles: Iterable[str] = ()) -> None:
        if cls not in self._at:
            return
        self._at[cls].append(t_s)  # export ticks come in time order
        if cls == "pick":
            self._lists += 1
            self._visits.update(set(aisles))

    def _count(self, cls: str, after_s: float, upto_s: float) -> int:
        times = self._at[cls]
        return bisect_right(times, upto_s) - bisect_right(times, after_s)

    def features(self, now_s: float, backlog: int) -> np.ndarray:
        rows = []
        picks60 = self._count("pick", now_s - HOUR_S, now_s)
        for i, cls in enumerate(FORECAST_CLASSES):
            last = [self._count(cls, now_s - m * 60, now_s) for m in (15, 30, 60)]
            clock = self.shift_start_min + now_s / 60
            rows.append([i, clock, self.planned_lph, *last, picks60, backlog])
        return np.array(rows, dtype=float)

    def baseline(self, now_s: float) -> dict[str, float]:
        window = min(HOUR_S, now_s)
        if window <= 0:
            return {cls: 0.0 for cls in FORECAST_CLASSES}
        scale = HORIZON_S / window
        return {cls: self._count(cls, now_s - window, now_s) * scale for cls in FORECAST_CLASSES}

    def actual(self, t_s: float, end_s: float) -> dict[str, int]:
        upto = min(t_s + HORIZON_S, end_s)
        return {cls: self._count(cls, t_s, upto) for cls in FORECAST_CLASSES}

    def aisle_share(self) -> dict[str, float]:
        if not self._lists:
            return {}
        return {a: n / self._lists for a, n in sorted(self._visits.items())}


class Forecaster:
    def __init__(self, booster: lgb.Booster) -> None:
        self.booster = booster

    @classmethod
    def load(cls, path: Path) -> Forecaster:
        return cls(lgb.Booster(model_file=str(path)))

    def save(self, path: Path) -> None:
        self.booster.save_model(str(path))

    def predict_rows(self, x: np.ndarray) -> np.ndarray:
        """Arrivals in the next 30 minutes for each row, at least 0, to 3 decimals."""
        return np.round(np.maximum(0.0, self.booster.predict(x, num_threads=1)), 3)

    def predict(self, features: np.ndarray) -> dict[str, float]:
        """One tick's forecast: `features` has a row per class, in FORECAST_CLASSES order."""
        return {
            cls: float(v)
            for cls, v in zip(FORECAST_CLASSES, self.predict_rows(features), strict=True)
        }


def _matrix(rows: Sequence[ForecastRow]) -> np.ndarray:
    return np.array([r.features for r in rows], dtype=float)


def train_forecaster(rows: Sequence[ForecastRow]) -> Forecaster:
    data = lgb.Dataset(_matrix(rows), np.array([r.target for r in rows], dtype=float))
    return Forecaster(lgb.train(LGB_PARAMS, data, num_boost_round=ROUNDS))


def forecast_mae(rows: Sequence[ForecastRow], forecaster) -> tuple[float, float]:
    """Mean absolute error of the forecaster and of the moving average, over every row."""
    target = np.array([r.target for r in rows], dtype=float)
    model = float(np.mean(np.abs(forecaster.predict_rows(_matrix(rows)) - target)))
    baseline = float(np.mean(np.abs(np.array([r.baseline for r in rows]) - target)))
    return model, baseline
