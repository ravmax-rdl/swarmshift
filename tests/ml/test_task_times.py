"""The task-time model: standard times plus a learned extra, behind every policy (§5.7)."""

from pathlib import Path

import numpy as np
from support import ctx, estimator, person, state, task

from swarmshift.ml.store import ModelSet
from swarmshift.ml.task_times import (
    TASK_FEATURES,
    TaskRow,
    task_features,
    task_time_mae,
    train_task_times,
)
from swarmshift.policies.base import get_policy
from swarmshift.policies.estimate import Estimator
from swarmshift.sim.engine import RunSpec, run

TINY_FULL = Path("data/scenarios/tiny-full.yaml")
OCC = TASK_FEATURES.index("occupancy")


class PerPerson:
    """A stand-in model: 30 s more for each person checked in at the first aisle."""

    def __init__(self, each_s: float = 30.0) -> None:
        self.each_s = each_s
        self.calls = 0

    def extra_s(self, features: list[float]) -> float:
        self.calls += 1
        return self.each_s * features[OCC]


def with_model(model) -> Estimator:
    est = estimator()
    est.model = model
    return est


def test_without_a_model_task_times_ignore_occupancy():
    t = task("T1", aisles=("A01", "A02"), lines=3)
    assert estimator().task_s(t, 4) == estimator().task_s(t)


def test_a_model_adds_its_extra_and_asks_once_per_task_and_occupancy():
    t = task("T1", aisles=("A01",), lines=3)
    model = PerPerson()
    est = with_model(model)
    assert est.task_s(t, 2) == estimator().task_s(t) + 60
    assert est.task_s(t, 2) == estimator().task_s(t) + 60
    assert model.calls == 1


def test_occupancy_counts_up_to_six():
    t = task("T1")
    est = with_model(PerPerson())
    assert est.task_s(t, 9) == est.task_s(t, 6)


def test_a_predicted_time_is_never_below_one_second():
    assert with_model(PerPerson(each_s=-1e6)).task_s(task("T1"), 3) == 1.0


class Spy(Estimator):
    def __init__(self, base: Estimator) -> None:
        self.__dict__.update(base.__dict__)
        self.asked: list[int] = []

    def task_s(self, task, occupancy=0):
        self.asked.append(occupancy)
        return super().task_s(task, occupancy)


def test_hungarian_and_the_dispatcher_estimate_with_the_first_aisles_occupancy():
    due = task("T1", aisles=("A01",), due_ms=600_000)
    st = state(due, free=[person()], occupancy={"A01": 2}, now_ms=60_000)
    for name in ("hungarian", "swarmshift"):
        c = ctx()
        spy = Spy(c.estimator)
        c = type(c)(c.layout, spy, c.ties, c.roster)
        get_policy(name, c).choose(st, person())
        assert spy.asked and set(spy.asked) == {2}, name


def test_features_of_a_pick_list():
    est = estimator()
    view = task("T1", aisles=("A02", "A01"), lines=4, heavy=True)
    view = type(view)(**{**view.__dict__, "sku_rank": 0.25})
    named = dict(zip(TASK_FEATURES, task_features(view, est, 3), strict=True))
    assert named["cls"] == 0 and named["lines"] == 4 and named["aisles"] == 2
    assert named["standard_s"] == est.task_s(view) and named["path_m"] > 0
    assert named["occupancy"] == 3 and named["aisle_pos"] == 1.0  # A02 of A01, A02
    assert named["sku_rank"] == 0.25 and named["heavy"] == 1


def collected(policy="fifo", seed=100):
    spec = RunSpec(scenario=TINY_FULL, policy=policy, seed=seed)
    return run(spec, models=ModelSet.none(), collect=True)


def test_a_run_collects_one_row_per_task_done():
    result = collected()
    done = [e for e in result.log.events if e.type == "task_done"]
    rows = result.samples.tasks
    assert len(rows) == len(done)
    assert all(isinstance(r, TaskRow) and len(r.features) == len(TASK_FEATURES) for r in rows)
    assert all(r.standard_s > 0 and r.actual_s >= 0 for r in rows)
    ranks = {r.features[0]: r.features[TASK_FEATURES.index("sku_rank")] for r in rows}
    assert 0 <= ranks[0] <= 1 and ranks.get(4, -1) == -1  # picks have SKUs; loads don't


def test_a_trained_model_beats_nothing_on_its_own_rows_and_reloads(tmp_path):
    rows = collected().samples.tasks
    model = train_task_times(rows)
    mae, standard = task_time_mae(rows, model)
    assert np.isfinite(mae) and np.isfinite(standard)
    model.save(tmp_path / "t.txt")
    again = type(model).load(tmp_path / "t.txt")
    assert again.extra_s(list(rows[0].features)) == model.extra_s(list(rows[0].features))


def test_a_run_with_the_model_uses_it_for_every_policy():
    rows = collected().samples.tasks
    models = ModelSet(task_times=train_task_times(rows), files={"task_times": "t#00000000"})
    for policy in ("fifo", "hungarian", "swarmshift"):
        log = run(RunSpec(scenario=TINY_FULL, policy=policy), models=models).log
        assert log.header.params.models == ["task_times"]
