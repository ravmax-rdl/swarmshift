"""The full floor: every class of work, every policy, a tiny hour and the peak day."""

import time
from collections import Counter
from pathlib import Path

import pytest
import yaml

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


def faulty_peak(path: Path) -> Path:
    """Two hours of peak staffing with every fault at its bound (Review Focus 1)."""
    raw = {
        "name": "peak-at-bounds",
        "extends": str(PEAK.resolve()),
        "shift": {"start": "06:00", "length_s": 7200},
        "absent": 0.5,
        "scans_missing": 0.5,
        "breaks": {"starts": ["06:45", "07:00", "07:15"], "length_min": 30},
        "breakdowns": [{"vehicle": "RT1", "from": "06:30", "until": "07:30"}],
        "overrides": [
            {"t": "06:40", "type": "reassign", "task": "T0050", "worker": "W05"},
            {"t": "06:50", "type": "send_vehicle", "vehicle": "FL1", "to": "D2"},
        ],
    }
    raw["inbound"] = {"first": "06:30", "last": "07:30"}
    raw["outbound"] = {"departures": [{"depart": "07:30", "orders_until": "07:00"}]}
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return path


@pytest.mark.parametrize("policy", policy_names())
def test_every_fault_at_its_bound_still_finishes(policy, tmp_path):
    log = run(RunSpec(scenario=faulty_peak(tmp_path / "faulty.yaml"), policy=policy)).log
    assert sum(1 for a in log.header.agents if a.absent) == 17
    created = {e.task for e in log.events if e.type == "task_created"}
    done = Counter(e.task for e in log.events if e.type == "task_done")
    cancelled = Counter(e.task for e in log.events if e.type == "task_cancelled")
    assert done and set(done) | set(cancelled) <= created
    assert max(done.values()) == 1 and not set(done) & set(cancelled)
    assert log.summary.tasks_unfinished == len(created) - len(done) - len(cancelled)
    nodes = {n.id for n in log.header.layout.nodes}
    moves = [e for e in log.events if e.type == "move"]
    assert all(m.path[-1] in nodes and m.t1 <= log.header.shift_ms for m in moves)
    kinds = {e.type for e in log.events}
    assert {"override", "scan"} <= kinds
    if policy == "swarmshift":  # its trucks hold pickers at the gate
        assert any(e.type == "gate" and e.state == "truck" for e in log.events)
    assert any(e.type == "vehicle" and e.state == "reported_down" for e in log.events)
    assert any(e.type == "wait" and e.reason == "break" for e in log.events)
    assert any(e.type == "wait" and e.reason == "radio" for e in log.events)


@pytest.mark.slow
def test_peak_with_faults_runs_under_twenty_seconds(tmp_path):
    raw = {
        "name": "peak-faults",
        "extends": str(PEAK.resolve()),
        "absent": 0.15,
        "scans_missing": 0.2,
        "breakdowns": [{"vehicle": "RT3", "from": "09:30", "until": "11:30"}],
    }
    path = tmp_path / "peak-faults.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    start = time.perf_counter()
    run(RunSpec(scenario=path, policy="hungarian"))  # the slowest policy
    assert time.perf_counter() - start < 20


def test_large_runs_an_hour(tmp_path):
    raw = {"name": "large-hour", "extends": str(Path("data/scenarios/large.yaml").resolve())}
    raw["shift"] = {"start": "06:00", "length_s": 3600}
    raw["breaks"] = None  # every break falls after the hour
    raw["inbound"] = {"first": "06:30", "last": "06:30"}
    raw["outbound"] = {"departures": [{"depart": "06:50", "orders_until": "06:40"}]}
    p = tmp_path / "large-hour.yaml"
    p.write_text(yaml.safe_dump(raw), encoding="utf-8")
    log = run(RunSpec(scenario=p, policy="swarmshift")).log
    nodes = {n.id for n in log.header.layout.nodes}
    assert len(log.header.layout.aisles) == 40
    assert sum(1 for e in log.events if e.type == "task_done") > 50
    assert all(e.path[-1] in nodes for e in log.events if e.type == "move")


def test_lost_check_outs_never_stall_the_floor(tmp_path):
    """scans20 under Swarmshift: a lost check-out left a picker seen in A01, a truck waited
    at A01 for the record to clear, and every picker queued behind the truck for the rest
    of the shift. The driver now reports the aisle empty and the truck goes in."""
    raw = {"name": "scans20-4h", "extends": str(Path("data/scenarios/scans20.yaml").resolve())}
    raw["shift"] = {"start": "06:00", "length_s": 4 * 3600}
    raw["inbound"] = {"last": "09:30"}
    raw["outbound"] = {"departures": [{"depart": "09:45", "orders_until": "08:30"}]}
    raw["breaks"] = {"starts": ["08:15", "08:45", "09:15"], "length_min": 30}
    path = tmp_path / "scans20-4h.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    log = run(RunSpec(scenario=path, policy="swarmshift")).log
    holds = [e.t1 - e.t for e in log.events if e.type == "wait" and e.reason == "gate"]
    assert max(holds) < 15 * 60_000
    stale = [e for e in log.events if e.type == "safety_check" and e.stale]
    assert stale and all(not e.unseen for e in stale)
