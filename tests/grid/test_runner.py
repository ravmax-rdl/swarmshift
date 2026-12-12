"""`swarmshift grid`: the suites, run in parallel, into summary.json and seed-0 logs."""

import json
import re
import threading
import time
import warnings
from pathlib import Path

import pytest

from swarmshift.cli import main
from swarmshift.grid import runner
from swarmshift.grid.suites import parse_seeds, suite_runs
from swarmshift.log.writer import read_log

SMALL = ["--seeds", "0-1", "--scenario", "tiny", "--scenario", "tiny-full"]
SMALL += ["--policy", "fifo", "--policy", "swarmshift"]
LOGS = [
    "tiny-fifo-0.json.gz",
    "tiny-full-fifo-0.json.gz",
    "tiny-full-swarmshift-0.json.gz",
    "tiny-swarmshift-0.json.gz",
]


def grid(runs, workers, *extra):
    return main(["grid", "--runs", str(runs), "--workers", str(workers), *SMALL, *extra])


def test_the_main_suite_is_six_scenarios_four_policies_ten_seeds():
    runs = suite_runs("main", range(10))
    assert len(runs) == 240
    assert {r.scenario for r in runs} == {
        "normal",
        "peak",
        "absent15",
        "scans20",
        "spike",
        "breakdown",
    }
    assert {r.policy for r in runs} == {"fifo", "greedy", "hungarian", "swarmshift"}
    assert {r.variant for r in runs} == {"base"}
    assert sum(r.keep_log for r in runs) == 24 and all(r.seed == 0 for r in runs if r.keep_log)


def test_the_sensitivity_suite_scales_task_times_and_staffing_on_peak():
    runs = suite_runs("sensitivity", range(10))
    assert len(runs) == 120
    assert {r.scenario for r in runs} == {"peak"}
    assert {r.policy for r in runs} == {"fifo", "hungarian", "swarmshift"}
    assert {(r.variant, r.task_time_pct, r.staff_pct) for r in runs} == {
        ("task_times_80", 80, None),
        ("task_times_120", 120, None),
        ("staff_80", None, 80),
        ("staff_120", None, 120),
    }
    assert not any(r.keep_log for r in runs)


ALL = ("anomaly", "forecaster", "task_times", "tuned")


def test_the_ablation_suite_switches_each_model_off_in_turn(tmp_path):
    runs = suite_runs("ablation", range(10))
    assert len(runs) == 420
    variants: dict[str, set] = {}
    for r in runs:
        variants.setdefault(r.variant, set()).add((r.policy, r.models))
    assert variants == {
        "base": {("fifo", ALL), ("swarmshift", ALL)},
        "no_anomaly": {("swarmshift", ("forecaster", "task_times", "tuned"))},
        "no_forecaster": {("swarmshift", ("anomaly", "task_times", "tuned"))},
        "no_task_times": {("swarmshift", ("anomaly", "forecaster", "tuned"))},
        "untuned": {("swarmshift", ("anomaly", "forecaster", "task_times"))},
        "rules_only": {("swarmshift", ())},
    }
    assert not any(r.keep_log for r in runs)
    ids = [job.id for job in runner._jobs(runs, Path("data/scenarios"), tmp_path)]
    assert len(set(ids)) == 420
    assert all(job.spec.models == job.run.models for job in runner._jobs(runs, Path("."), tmp_path))


def test_the_main_suite_runs_the_kept_models():
    assert all(r.models is None for r in suite_runs("main", range(2)))


@pytest.mark.parametrize(
    "text, seeds", [("0-9", list(range(10))), ("3", [3]), ("0,2,5", [0, 2, 5]), ("2,0,2", [0, 2])]
)
def test_seeds_are_a_range_or_a_list(text, seeds):
    assert parse_seeds(text) == seeds


def test_a_small_grid_writes_its_summary_logs_and_index(tmp_path):
    assert grid(tmp_path, 1) == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert len(summary["runs"]) == 8 and summary["suite"] == "main"
    assert summary["command"] == "swarmshift grid --suite main " + " ".join(SMALL)
    assert sorted(p.name for p in tmp_path.glob("*.json.gz")) == LOGS
    index = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    assert sorted(r["id"] for r in index) == [n.removesuffix(".json.gz") for n in LOGS]
    row = next(r for r in summary["runs"] if r["id"] == "tiny-full-swarmshift-0")
    log = read_log(tmp_path / "tiny-full-swarmshift-0.json.gz")
    assert log.header.params_hash == row["params_hash"]
    assert not list(tmp_path.glob(".grid-*"))  # the scratch folder is gone


def test_the_worker_count_does_not_change_the_output(tmp_path):
    one, three = tmp_path / "1", tmp_path / "3"
    assert grid(one, 1) == 0 and grid(three, 3) == 0
    for name in ["summary.json", "index.json", *LOGS]:
        assert (one / name).read_bytes() == (three / name).read_bytes(), name


def test_a_second_grid_replaces_the_first(tmp_path):
    assert grid(tmp_path, 2) == 0
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    (tmp_path / LOGS[0]).write_bytes(b"stale")
    (tmp_path / "summary.json").write_text("{}", encoding="utf-8")
    assert grid(tmp_path, 2) == 0
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_a_failed_run_stops_the_grid_and_names_it(tmp_path, monkeypatch, capsys):
    real = runner._simulate

    def failing(spec):
        if (spec.scenario.stem, spec.policy, spec.seed) == ("tiny-full", "swarmshift", 1):
            raise ValueError("no route to A03.s04")
        return real(spec)

    monkeypatch.setattr(runner, "_simulate", failing)  # one worker runs in this process
    (tmp_path / "summary.json").write_text("old", encoding="utf-8")
    assert grid(tmp_path, 1) == 1
    err = capsys.readouterr().err
    assert "tiny-full-swarmshift-1 failed: ValueError: no route to A03.s04" in err
    assert (tmp_path / "summary.json").read_text(encoding="utf-8") == "old"
    assert not list(tmp_path.glob("*.json.gz")) and not list(tmp_path.glob(".grid-*"))


def test_a_run_that_fails_in_a_worker_process_is_named(tmp_path, capsys):
    scenarios = tmp_path / "scenarios"
    scenarios.mkdir()
    tiny = Path("data/scenarios/tiny.yaml").resolve()
    (scenarios / "tiny.yaml").write_text(f"name: tiny\nextends: {tiny}\n", encoding="utf-8")
    (scenarios / "broken.yaml").write_text(  # loads, but its demand profile is missing
        f"name: broken\nextends: {tiny}\n"
        "orders: {lines_per_hour: 120, demand: missing-profile.json}\n",
        encoding="utf-8",
    )
    runs = tmp_path / "runs"
    args = ["grid", "--runs", str(runs), "--workers", "2", "--seeds", "0-1"]
    args += ["--scenario", "tiny", "--scenario", "broken", "--scenarios", str(scenarios)]
    assert main([*args, "--policy", "fifo"]) == 1
    err = capsys.readouterr().err
    assert re.search(r"broken-fifo-[01] failed: FileNotFoundError", err)
    assert sorted(p.name for p in runs.iterdir()) == []


def test_the_pool_starts_its_workers_without_forking_this_process(tmp_path):
    # Forking a process with other threads can deadlock the child; the server and the
    # demo have threads. Python warns when it happens, so the warning is an error here.
    stop = threading.Event()
    busy = threading.Thread(target=stop.wait)
    busy.start()
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            assert grid(tmp_path, 2) == 0
        assert not [w for w in caught if "fork" in str(w.message)]
    finally:
        stop.set()
        busy.join()


def test_without_a_fork_server_the_pool_spawns_its_workers(tmp_path, monkeypatch):
    """Windows has no fork server: there the workers are spawned, with the same output."""
    import multiprocessing

    one = grid(tmp_path / "one", 1)
    real = multiprocessing.get_context

    def windows(method=None):
        if method == "forkserver":
            raise ValueError("cannot find context for 'forkserver'")
        return real(method)

    monkeypatch.setattr(multiprocessing, "get_context", windows)
    monkeypatch.setattr(multiprocessing, "get_all_start_methods", lambda: ["spawn"])
    assert grid(tmp_path / "two", 2) == one == 0
    summary = "summary.json"
    assert (tmp_path / "two" / summary).read_bytes() == (tmp_path / "one" / summary).read_bytes()


def test_the_cli_runs_the_ablation_suite(tmp_path):
    args = ["grid", "--suite", "ablation", "--runs", str(tmp_path), "--seeds", "0"]
    assert main([*args, "--scenario", "tiny", "--workers", "1"]) == 0
    summary = json.loads((tmp_path / "ablation.json").read_text(encoding="utf-8"))
    assert summary["suite"] == "ablation" and summary["runs"]


def test_the_sensitivity_suite_writes_its_own_file_and_no_logs(tmp_path):
    args = ["grid", "--suite", "sensitivity", "--runs", str(tmp_path), "--workers", "2"]
    assert main([*args, "--seeds", "0", "--scenario", "tiny", "--policy", "fifo"]) == 0
    summary = json.loads((tmp_path / "sensitivity.json").read_text(encoding="utf-8"))
    assert sorted(r["id"] for r in summary["runs"]) == [
        "tiny-fifo-0-s120",
        "tiny-fifo-0-s80",
        "tiny-fifo-0-t120",
        "tiny-fifo-0-t80",
    ]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["sensitivity.json"]


@pytest.mark.parametrize(
    "args, message",
    [
        (["--scenario", "nope"], "no scenario 'nope'"),
        (["--policy", "nope"], "unknown policy 'nope'"),
        (["--seeds", "5-2"], "--seeds wants"),
        (["--seeds", "0-1000"], "seeds must be between 0 and 999"),
        (["--workers", "0"], "--workers must be at least 1"),
    ],
)
def test_the_grid_refuses_what_it_cannot_run(tmp_path, capsys, args, message):
    assert main(["grid", "--runs", str(tmp_path / "runs"), *args]) == 2
    assert message in capsys.readouterr().err
    assert not (tmp_path / "runs").exists()


def test_a_scenario_or_policy_named_twice_runs_once(tmp_path):
    args = ["grid", "--runs", str(tmp_path), "--workers", "1", "--seeds", "0"]
    args += ["--scenario", "tiny", "--scenario", "tiny", "--policy", "fifo", "--policy", "fifo"]
    assert main(args) == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert [r["id"] for r in summary["runs"]] == ["tiny-fifo-0"]
    assert summary["command"].endswith("--seeds 0 --scenario tiny --policy fifo")


def test_progress_is_reported_as_runs_finish_not_all_at_the_end(tmp_path):
    calls = []
    runner.run_grid(
        suite_runs("main", range(40), ["tiny-full"], ["fifo"]),
        tmp_path,
        workers=2,
        on_done=lambda row, k, n: calls.append(time.monotonic()),
    )
    assert len(calls) == 40
    # 40 runs on two workers take half a second or more; reported only once all of them
    # had finished, the 40 calls would come within a few milliseconds of each other.
    assert calls[-1] - calls[0] > 0.05
