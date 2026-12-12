"""`swarmshift train`: the models rebuilt from FIFO runs, with their offline tests."""

import gzip
import json
from pathlib import Path

import pytest

from swarmshift.cli import main
from swarmshift.grid.runner import pool_map
from swarmshift.ml.flow import FlowTally
from swarmshift.ml.store import ModelSet, load_models, read_manifest
from swarmshift.ml.train import train_all
from swarmshift.sim.engine import RunSpec, run

FILES = ("forecaster.txt", "task_times.txt", "anomaly.npz")


def tiny(models_dir: Path, workers: int = 1) -> dict:
    return train_all(
        models_dir,
        seeds=[100, 101],
        test_seeds=[0],
        workers=workers,
        scenarios=("tiny-full",),
        flow_from="tiny-full",
    )


def square(x: int) -> int:
    return x * x


def test_pool_map_keeps_the_order_of_its_items_whichever_finishes_first():
    seen = []
    got = pool_map(square, [3, 1, 2], workers=2, on_done=lambda r, k, n: seen.append((k, n)))
    assert got == [9, 1, 4] and sorted(seen) == [(1, 3), (2, 3), (3, 3)]
    assert pool_map(square, [3, 1, 2], workers=1) == [9, 1, 4]


def test_a_flow_tally_times_each_level_and_counts_the_picks_made_at_it():
    flow = FlowTally("peak", ("A01", "A02"))
    flow.level("A01", 1, 0.0)
    flow.pick("A01")
    flow.level("A01", 2, 1800.0)
    flow.pick("A01")
    flow.pick("A01")
    flow.level("A02", 1, 3600.0)
    flow.finish(7200.0)
    assert flow.seconds == {0: 3600, 1: 1800 + 3600, 2: 5400}  # A01 from 0 s, A02 to 1 h
    assert flow.picks == {1: 1, 2: 2}


def test_a_run_collects_its_flow_tally():
    result = run(
        RunSpec(scenario=Path("data/scenarios/tiny-full.yaml")),
        models=ModelSet.none(),
        collect=True,
    )
    [flow] = result.samples.flow
    picks = sum(1 for e in result.log.events if e.type == "scan" and e.kind == "pick")
    assert flow.scenario == "tiny-full" and sum(flow.picks.values()) == picks
    shift_s = result.log.header.shift_ms / 1000
    assert sum(flow.seconds.values()) == pytest.approx(shift_s * len(flow.aisles))


def test_train_writes_the_models_and_their_offline_tests(tmp_path):
    d = tmp_path / "models"
    figures = tiny(d)
    assert all((d / name).is_file() for name in FILES)
    m = read_manifest(d)
    assert m["training"]["seeds"] == "100-101" and m["training"]["test_seeds"] == "0"
    assert m["training"]["policy"] == "fifo" and m["training"]["scenarios"] == ["tiny-full"]
    f, t, a = m["forecaster"], m["task_times"], m["anomaly"]
    assert f["passes"] == (f["mae"] < f["baseline_mae"]) and f["file"].startswith("forecaster.txt#")
    assert t["passes"] == (t["mae_s"] < t["standard_mae_s"])
    assert a["passes"] == (a["test"]["both"]["found"] > a["test"]["rule"]["found"])
    assert set(a["test"]) >= {"rule", "model", "both"} and 0 < a["contamination"] < 0.5
    k = m["flow_density"]
    assert k["scenario"] == "tiny-full" and k["k_measured"] in k["levels"]
    assert len(k["levels"]) == len(k["aisle_hours"]) == len(k["picks_per_hour"])
    assert figures == {s: m[s] for s in figures}
    every = load_models(("anomaly", "forecaster", "task_times"), "swarmshift", d)
    assert every.names() == ["anomaly", "forecaster", "task_times"]


def test_train_twice_gives_the_same_files(tmp_path):
    tiny(tmp_path / "one")
    tiny(tmp_path / "two", workers=2)
    for name in (*FILES, "models.json"):
        assert (tmp_path / "one" / name).read_bytes() == (tmp_path / "two" / name).read_bytes()


def test_train_keeps_the_other_sections_of_the_manifest(tmp_path):
    d = tmp_path / "models"
    d.mkdir()
    (d / "models.json").write_text(
        json.dumps({"kept": ["task_times"], "tuned": {"params": {}}}), encoding="utf-8"
    )
    tiny(d)
    m = read_manifest(d)
    assert m["kept"] == ["task_times"] and m["tuned"] == {"params": {}}


def test_training_seeds_may_not_touch_the_test_seeds(tmp_path):
    with pytest.raises(ValueError, match="test seeds"):
        train_all(tmp_path, seeds=[0, 100], test_seeds=[0], workers=1)
    with pytest.raises(ValueError, match="test seeds"):
        train_all(tmp_path, seeds=[5, 100], test_seeds=[0], workers=1)  # 0-9 stay out


def test_the_cli_refuses_overlapping_seeds(tmp_path, capsys):
    code = main(["train", "--seeds", "0-3", "--models-dir", str(tmp_path)])
    assert code == 2 and "test seeds" in capsys.readouterr().err
    assert not (tmp_path / "models.json").exists()


def test_the_trained_models_drive_a_run(tmp_path):
    d = tmp_path / "models"
    tiny(d)
    out = tmp_path / "run.json.gz"
    spec = ["--scenario", "data/scenarios/tiny-full.yaml", "--policy", "swarmshift"]
    code = main(
        [
            "run",
            *spec,
            "--models",
            "anomaly,forecaster,task_times",
            "--models-dir",
            str(d),
            "--out",
            str(out),
        ]
    )
    assert code == 0
    header = json.loads(gzip.decompress(out.read_bytes()))["header"]
    assert header["params"]["models"] == ["anomaly", "forecaster", "task_times"]


def test_packed_rows_train_the_same_models_as_the_rows_they_pack():
    from swarmshift.ml.anomaly import detector_scores, train_detector
    from swarmshift.ml.forecast import forecast_mae, train_forecaster
    from swarmshift.ml.task_times import task_time_mae, train_task_times
    from swarmshift.ml.train import Packed, pack

    spec = RunSpec(scenario=Path("data/scenarios/tiny-full.yaml"), seed=100)
    rows = run(spec, models=ModelSet.none(), collect=True).samples
    packed = Packed.concat([pack(rows)])
    assert len(packed.scans) == len(rows.scans) and len(packed.tasks) == len(rows.tasks)
    f = train_forecaster(rows.forecast)
    assert forecast_mae(packed.forecast, f) == forecast_mae(rows.forecast, f)
    assert train_forecaster(packed.forecast).booster.model_to_string() == (
        f.booster.model_to_string()
    )
    t = train_task_times(packed.tasks)
    assert task_time_mae(packed.tasks, t) == task_time_mae(rows.tasks, train_task_times(rows.tasks))
    d = train_detector(packed.scans, 0.05)
    assert detector_scores(packed.scans, d) == detector_scores(rows.scans, d)


def test_packed_runs_concatenate_in_order():
    from swarmshift.ml.train import Packed, pack

    one, two = (
        run(
            RunSpec(scenario=Path("data/scenarios/tiny-full.yaml"), seed=s),
            models=ModelSet.none(),
            collect=True,
        ).samples
        for s in (100, 101)
    )
    both = Packed.concat([pack(one), pack(two)])
    first = len(one.tasks)
    assert both.tasks.x[first].tolist() == list(two.tasks[0].features)
    assert [t.scenario for t in both.flow] == ["tiny-full", "tiny-full"]
