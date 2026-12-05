"""The task-arrival forecaster: its features, its baseline, and its two uses (spec §5.7)."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from support import docks_layout, estimator, state, task

from swarmshift.ml.forecast import (
    FEATURES,
    FORECAST_CLASSES,
    HORIZON_S,
    ArrivalBook,
    ForecastRow,
    forecast_mae,
    train_forecaster,
)
from swarmshift.ml.store import ModelSet
from swarmshift.policies.swarmshift.dispatcher import Dispatcher
from swarmshift.policies.swarmshift.overflow import OverflowPlacer
from swarmshift.policies.swarmshift.params import SwarmshiftParams
from swarmshift.sim.engine import RunSpec, run

TINY_FULL = Path("data/scenarios/tiny-full.yaml")


class Fixed:
    """A stand-in forecaster: the same arrivals at every tick."""

    def __init__(self, **predicted: float) -> None:
        self.predicted = {cls: predicted.get(cls, 0.0) for cls in FORECAST_CLASSES}

    def predict_rows(self, x: np.ndarray) -> np.ndarray:
        return np.array([self.predicted[FORECAST_CLASSES[int(c)]] for c in x[:, 0]])

    def predict(self, features: np.ndarray) -> dict[str, float]:
        return dict(self.predicted)


def stub(**predicted: float) -> ModelSet:
    return ModelSet(forecaster=Fixed(**predicted), files={"forecaster": "fixed#00000000"})


def book_with(picks_at_s: list[float]) -> ArrivalBook:
    book = ArrivalBook(shift_start_min=360, planned_lph=900)
    for t in picks_at_s:
        book.visible("pick", t, ("A01",))
    return book


def test_the_baseline_is_the_last_hours_arrivals_halved():
    book = book_with([3600 + 300 * i for i in range(1, 13)])  # 12 in (1 h, 2 h]
    assert book.baseline(7200)["pick"] == 6.0
    assert book.baseline(7200)["unload"] == 0.0


def test_early_in_the_shift_the_baseline_scales_what_there_is():
    assert book_with([100, 500, 900]).baseline(1200)["pick"] == 4.5  # 3 in 20 min
    assert book_with([]).baseline(0)["pick"] == 0.0


def test_features_have_one_row_per_class_in_order():
    book = book_with([60, 1000, 3000, 3500])
    book.visible("unload", 3400, ())
    rows = book.features(3600, backlog=7)
    assert rows.shape == (len(FORECAST_CLASSES), len(FEATURES))
    pick, unload = rows[0], rows[FORECAST_CLASSES.index("unload")]
    named = dict(zip(FEATURES, pick, strict=True))
    assert named["cls"] == 0 and named["clock_min"] == 420 and named["planned_lph"] == 900
    assert (named["last15"], named["last30"], named["last60"]) == (2, 2, 4)
    assert named["picks60"] == 4 and named["backlog"] == 7
    assert dict(zip(FEATURES, unload, strict=True))["last15"] == 1


def test_the_aisle_share_is_the_share_of_lists_that_visit_each_aisle():
    book = ArrivalBook(shift_start_min=360, planned_lph=900)
    book.visible("pick", 10, ("A01", "A02"))
    book.visible("pick", 20, ("A02",))
    assert book.aisle_share() == {"A01": 0.5, "A02": 1.0}


def test_actual_arrivals_are_those_after_the_tick_within_the_horizon_and_the_shift():
    book = book_with([0, 10, 1800, 1801, 3000])
    assert book.actual(0, end_s=3600)["pick"] == 2  # 10 and 1800: (0, 1800]
    assert book.actual(1800, end_s=2000)["pick"] == 1  # 1801, cut at the end


def test_a_forecast_raises_the_stimulus_by_d_per_arrival():
    picks = [task(f"P{i}", created_ms=0) for i in range(3)]
    plain = state(*picks, now_ms=60_000)
    forecast = replace(plain, forecast={"pick": 10.0})
    d = Dispatcher(SwarmshiftParams(), np.random.default_rng(0), estimator())
    assert d.stimulus(forecast, "pick") == pytest.approx(d.stimulus(plain, "pick") + 0.2 * 10)


def test_forecast_lists_add_to_the_overflow_load_by_aisle_share():
    layout = docks_layout()
    placer = OverflowPlacer(layout, estimator(layout), 30.0)
    plain = state(task("T1", aisles=("A02",)), occupancy={"A02": 1})
    assert placer.load(plain, "A02") == 2
    ahead = replace(plain, forecast={"pick": 10.0}, aisle_share={"A02": 0.5})
    assert placer.load(ahead, "A02") == 7.0


def test_swarmshift_logs_a_forecast_at_every_export_tick():
    log = run(RunSpec(scenario=TINY_FULL, policy="swarmshift"), models=stub(pick=4)).log
    forecasts = [e for e in log.events if e.type == "forecast"]
    assert [e.t for e in forecasts] == list(range(0, log.header.shift_ms, 300_000))
    assert all(e.predicted["pick"] == 4 and e.horizon_ms == HORIZON_S * 1000 for e in forecasts)
    cls = {e.task: e.cls for e in log.events if e.type == "task_created"}
    shown = [(e.t, cls[e.task]) for e in log.events if e.type == "task_visible"]
    for e in forecasts:
        end = min(e.t + e.horizon_ms, log.header.shift_ms)
        assert e.actual["pick"] == sum(1 for t, c in shown if c == "pick" and e.t < t <= end)


def test_runs_without_the_forecaster_log_no_forecasts():
    log = run(RunSpec(scenario=TINY_FULL, policy="swarmshift"), models=ModelSet.none()).log
    assert not any(e.type == "forecast" for e in log.events)


def test_a_run_collects_one_row_per_class_per_tick_whose_horizon_ends_in_the_shift():
    result = run(RunSpec(scenario=TINY_FULL), models=ModelSet.none(), collect=True)
    rows = result.samples.forecast
    ticks = [t for t in range(0, 3600, 300) if t + HORIZON_S <= 3600]  # a one-hour shift
    assert len(rows) == len(ticks) * len(FORECAST_CLASSES)
    assert all(isinstance(r, ForecastRow) and r.target >= 0 for r in rows)


def test_the_mae_of_model_and_baseline():
    rows = [ForecastRow((0.0,) * len(FEATURES), target=4, baseline=1.0)] * 2
    assert forecast_mae(rows, Fixed(pick=3))[1] == 3.0  # the baseline is 3 off
    assert forecast_mae(rows, Fixed(pick=3))[0] == 1.0  # every row is a pick row


def test_a_trained_forecaster_predicts_at_or_above_zero_far_outside_its_data():
    rows = run(RunSpec(scenario=TINY_FULL, seed=100), models=ModelSet.none(), collect=True)
    model = train_forecaster(rows.samples.forecast)
    far = np.array([[c, 1400, 9000, 400, 800, 1600, 1600, 900] for c in range(5)], float)
    predicted = model.predict(far)
    assert set(predicted) == set(FORECAST_CLASSES)
    assert all(np.isfinite(v) and v >= 0 for v in predicted.values())


def test_a_saved_forecaster_loads_and_predicts_the_same(tmp_path):
    rows = run(RunSpec(scenario=TINY_FULL, seed=100), models=ModelSet.none(), collect=True)
    model = train_forecaster(rows.samples.forecast)
    model.save(tmp_path / "f.txt")
    again = type(model).load(tmp_path / "f.txt")
    x = np.array(rows.samples.forecast[0].features, float)[None, :].repeat(5, 0)
    x[:, 0] = range(5)
    assert again.predict(x) == model.predict(x)
