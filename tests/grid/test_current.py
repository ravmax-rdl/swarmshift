"""Whether a summary's runs are current: each run's params hash against what the data,
parameters and models give it now (spec §5.6)."""

import shutil
from pathlib import Path

from swarmshift.grid.current import missing_runs, stale_runs
from swarmshift.grid.metrics import METRICS
from swarmshift.grid.runner import spec_for
from swarmshift.grid.suites import GridRun
from swarmshift.grid.summary import RunRow, summarize
from swarmshift.ml.store import load_models
from swarmshift.sim.engine import params_hash

DATA = Path(__file__).resolve().parents[2] / "data"


def copy_data(tmp_path):
    for name in ("scenarios", "layouts", "demand"):
        shutil.copytree(DATA / name, tmp_path / "data" / name)
    shutil.copy(DATA / "assumptions.yaml", tmp_path / "data" / "assumptions.yaml")
    return tmp_path / "data" / "scenarios"


def summary_of(run, scenarios, models_dir, variant="base"):
    spec = spec_for(run, scenarios)
    models = load_models(spec.models, spec.policy, models_dir, load=False)
    row = RunRow(
        id=f"{run.scenario}-{run.policy}-{run.seed}",
        suite=run.suite,
        scenario=run.scenario,
        variant=variant,
        policy=run.policy,
        seed=run.seed,
        params_hash=params_hash(spec, models),
        metrics=dict.fromkeys(METRICS),
    )
    return summarize(run.suite, "swarmshift grid --suite main", [row])


def test_spec_for_names_the_scenario_file_and_the_settings(tmp_path):
    run = GridRun("sensitivity", "peak", "staff_80", "fifo", 3, staff_pct=80)
    spec = spec_for(run, tmp_path)
    assert spec.scenario == tmp_path / "peak.yaml"
    assert (spec.policy, spec.seed, spec.staff_pct, spec.task_time_pct) == ("fifo", 3, 80, None)


def test_a_current_run_is_not_stale(tmp_path):
    scenarios = copy_data(tmp_path)
    run = GridRun("main", "normal", "base", "fifo", 0)
    assert stale_runs(summary_of(run, scenarios, tmp_path), scenarios, tmp_path) == []


def test_stale_runs_finds_a_changed_scenario(tmp_path):
    scenarios = copy_data(tmp_path)
    summary = summary_of(GridRun("main", "normal", "base", "fifo", 0), scenarios, tmp_path)
    path = scenarios / "normal.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("lines_per_hour: 334", "lines_per_hour: 335"),
        encoding="utf-8",
    )
    assert stale_runs(summary, scenarios, tmp_path) == ["normal-fifo-0"]


def test_a_run_the_suite_no_longer_makes_is_stale(tmp_path):
    scenarios = copy_data(tmp_path)
    run = GridRun("main", "normal", "base", "fifo", 0)
    summary = summary_of(run, scenarios, tmp_path, variant="gone")
    assert stale_runs(summary, scenarios, tmp_path) == ["normal-fifo-0"]


def test_missing_runs_names_the_runs_a_summary_lacks(tmp_path):
    scenarios = copy_data(tmp_path)
    summary = summary_of(GridRun("main", "normal", "base", "fifo", 0), scenarios, tmp_path)
    missing = missing_runs(summary)
    assert len(missing) == 6 * 4 - 1  # the main suite on seed 0, less the one it holds
    assert "peak base swarmshift seed 0" in missing
    assert "normal base fifo seed 0" not in missing
