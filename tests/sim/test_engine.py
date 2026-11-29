from pathlib import Path

import pytest
from pydantic import ValidationError

from swarmshift.log.writer import write_log
from swarmshift.sim.engine import RunSpec, run

TINY = Path("data/scenarios/tiny.yaml")
IDLE = Path("tests/fixtures/scenarios/tiny-idle.yaml")
SHIFT_MS = 3_600_000


@pytest.fixture(scope="module")
def tiny_log():
    return run(RunSpec(scenario=TINY)).log


def test_tiny_run_completes(tiny_log):
    s = tiny_log.summary
    assert s.tasks_created > 0 and s.tasks_done > 0
    assert s.tasks_unfinished == s.tasks_created - s.tasks_done
    starts = {(e.task, e.agent) for e in tiny_log.events if e.type == "task_start"}
    assert all((e.task, e.agent) in starts for e in tiny_log.events if e.type == "task_done")
    assert max(getattr(e, "t1", e.t) for e in tiny_log.events) <= SHIFT_MS


def test_header_describes_the_run(tiny_log):
    h = tiny_log.header
    assert (h.run.scenario, h.run.policy, h.run.seed, h.shift_ms) == ("tiny", "fifo", 0, SHIFT_MS)
    assert [a.id for a in h.agents] == ["W01", "W02", "W03"]
    assert {a.start_node for a in h.agents} == {"depot"}
    assert len([n for n in h.layout.nodes if n.kind == "slot"]) == 10


def test_every_line_of_a_done_task_is_picked(tiny_log):
    created = {e.task: e.lines for e in tiny_log.events if e.type == "task_created"}
    picks: dict[str, int] = {}
    for e in tiny_log.events:
        if e.type == "pick":
            picks[e.task] = picks.get(e.task, 0) + 1
    done = [e.task for e in tiny_log.events if e.type == "task_done"]
    assert done and all(picks[t] == created[t] for t in done)


def test_blocked_kpi_matches_wait_events(tiny_log):
    assert tiny_log.summary.blocked_ms == sum(
        e.t1 - e.t for e in tiny_log.events if e.type == "wait" and e.reason in ("slot", "entry")
    )


def test_no_assignment_before_visible(tiny_log):
    vis = {e.task: e.t for e in tiny_log.events if e.type == "task_visible"}
    assert all(vis[e.task] <= e.t for e in tiny_log.events if e.type == "assign")


def test_visibility_waits_for_the_next_export(tiny_log):
    created = {e.task: e.t for e in tiny_log.events if e.type == "task_created"}
    for e in tiny_log.events:
        if e.type == "task_visible":
            assert e.t % 300_000 == 0 and 0 <= e.t - created[e.task] < 300_000


def test_late_tasks_never_visible():  # Review Focus 4
    for seed in range(10):
        log = run(RunSpec(scenario=TINY, seed=seed)).log
        late = {e.task for e in log.events if e.type == "task_created" and e.t > 3_300_000}
        if late:
            break
    assert late, "no seed in 0-9 produced a task after the last export"
    seen = {e.task for e in log.events if e.type in ("task_visible", "assign")}
    assert not (late & seen) and log.summary.tasks_unfinished >= len(late)


def test_idle_scenario_runs_clean():  # Review Focus 3
    log = run(RunSpec(scenario=IDLE)).log
    waits = [e for e in log.events if e.type == "wait"]
    assert [(w.agent, w.reason, w.t, w.t1) for w in waits] == [
        (agent, "assignment", 0, SHIFT_MS) for agent in ("W01", "W02", "W03")
    ]
    assert log.summary.model_dump() == {
        "idle_while_queued_ms": 0,
        "blocked_ms": 0,
        "tasks_created": 0,
        "tasks_done": 0,
        "tasks_unfinished": 0,
    }


def test_same_spec_same_bytes(tmp_path):
    for name in ("a", "b"):
        write_log(run(RunSpec(scenario=TINY)).log, tmp_path / f"{name}.gz")
    assert (tmp_path / "a.gz").read_bytes() == (tmp_path / "b.gz").read_bytes()


def test_run_spec_rejects_bad_seed():
    with pytest.raises(ValidationError):
        RunSpec(scenario=TINY, seed=1000)
