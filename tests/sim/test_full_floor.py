"""The full floor: every class of work, every policy, a tiny hour and the peak day."""

import time
from collections import Counter
from pathlib import Path

import pytest

from swarmshift.log.writer import write_log
from swarmshift.policies.base import policy_names
from swarmshift.sim.engine import RunSpec, run

TINY_FULL = Path("data/scenarios/tiny-full.yaml")
PEAK = Path("data/scenarios/peak.yaml")


@pytest.mark.parametrize("policy", policy_names())
def test_every_task_ends_done_cancelled_or_open(policy):
    log = run(RunSpec(scenario=TINY_FULL, policy=policy)).log
    created = [e.task for e in log.events if e.type == "task_created"]
    done = Counter(e.task for e in log.events if e.type == "task_done")
    cancelled = Counter(e.task for e in log.events if e.type == "task_cancelled")
    assert len(created) == len(set(created))
    assert set(done) | set(cancelled) <= set(created)
    assert max(done.values()) == 1 and (not cancelled or max(cancelled.values()) == 1)
    assert not set(done) & set(cancelled)
    assert {e.cls for e in log.events if e.type == "task_created"} == {
        "pick",
        "replenish",
        "unload",
        "putaway",
        "load",
        "count",
    }
    s = log.summary
    assert s.tasks_done == len(done)
    assert s.tasks_unfinished == s.tasks_created - s.tasks_done - len(cancelled)
    assert s.orders_on_time + s.orders_late == s.orders_due


@pytest.mark.parametrize("policy", policy_names())
def test_runs_are_byte_identical(policy, tmp_path):
    spec = RunSpec(scenario=TINY_FULL, policy=policy, seed=7)
    write_log(run(spec).log, tmp_path / "a.json.gz")
    write_log(run(spec).log, tmp_path / "b.json.gz")
    assert (tmp_path / "a.json.gz").read_bytes() == (tmp_path / "b.json.gz").read_bytes()


@pytest.mark.slow
@pytest.mark.parametrize("policy", policy_names())
def test_peak_finishes_work_every_hour(policy):
    log = run(RunSpec(scenario=PEAK, policy=policy)).log
    hours = Counter(e.t // 3_600_000 for e in log.events if e.type == "task_done")
    assert all(hours[h] > 0 for h in range(8)), hours
    moves = [e for e in log.events if e.type == "move"]
    assert all(m.t1 <= log.header.shift_ms for m in moves)


@pytest.mark.slow  # the target is a laptop's (spec §5.9), not a shared CI runner's
def test_peak_runs_under_twenty_seconds():
    start = time.perf_counter()
    run(RunSpec(scenario=PEAK, policy="hungarian"))  # the slowest policy
    assert time.perf_counter() - start < 20
