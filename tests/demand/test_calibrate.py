from functools import cache
from pathlib import Path

import pytest
import yaml

from swarmshift.demand.calibration import busy_share, peak_factor
from swarmshift.log.models import AssignEvent, TaskCancelledEvent, TaskDoneEvent, WaitEvent
from swarmshift.log.writer import read_log

MIN = 60_000  # ms


@cache
def tiny():
    return read_log(Path("tests/golden/tiny-fifo-0.json.gz"))  # one hour, W01 to W03


def log(*events, absent=()):
    base = tiny()
    agents = [a.model_copy(update={"absent": a.id in absent}) for a in base.header.agents]
    header = base.header.model_copy(update={"agents": agents})
    return base.model_copy(update={"header": header, "events": list(events)})


def assign(t, task, agent="W01"):
    return AssignEvent(t=t * MIN, task=task, agent=agent, policy="fifo", reason="", scores={})


def done(t, task, agent="W01"):
    return TaskDoneEvent(t=t * MIN, task=task, agent=agent)


def test_busy_share_counts_assignment_to_done():
    events = [assign(0, "T1"), done(10, "T1"), assign(20, "T2"), done(30, "T2")]
    assert busy_share(log(*events), ["W01"]) == pytest.approx(20 / 60)
    assert busy_share(log(*events), ["W01", "W02"]) == pytest.approx(20 / 120)


def test_work_still_held_at_the_shift_end_counts_to_the_end():
    events = [
        assign(50, "T1"),
        assign(10, "T2"),
        TaskCancelledEvent(t=25 * MIN, task="T2", reason="x"),
    ]
    assert busy_share(log(*sorted(events, key=lambda e: e.t)), ["W01"]) == pytest.approx(25 / 60)


def test_busy_share_leaves_out_the_break():
    rest = WaitEvent(t=30 * MIN, t1=40 * MIN, agent="W01", reason="break", node="depot")
    events = [assign(0, "T1"), done(20, "T1"), rest]
    assert busy_share(log(*events), ["W01"]) == pytest.approx(20 / 50)


def test_absent_people_are_left_out():
    events = [assign(0, "T1"), done(30, "T1")]
    assert busy_share(log(*events, absent={"W02"}), ["W01", "W02"]) == pytest.approx(0.5)
    with pytest.raises(ValueError, match="no one present"):
        busy_share(log(absent={"W02"}), ["W02"])


def port(tmp_path, teu):
    months = [{"month": f"2025-{m:02d}", "teu": v} for m, v in enumerate(teu, start=1)]
    path = tmp_path / "port.yaml"
    path.write_text(
        yaml.safe_dump({"source": {"issue": "test"}, "months": months}), encoding="utf-8"
    )
    return path


def test_peak_factor_is_max_over_mean(tmp_path):
    assert peak_factor(port(tmp_path, [100] * 11 + [160])) == pytest.approx(160 / 105)


def test_peak_factor_refuses_a_short_year(tmp_path):
    with pytest.raises(ValueError, match="12 consecutive months"):
        peak_factor(port(tmp_path, [100] * 11))
    path = port(tmp_path, [100] * 12)
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw["months"][5]["month"] = "2025-05"  # May twice, no June
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="12 consecutive months"):
        peak_factor(path)
