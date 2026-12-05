"""A run's KPIs and reported figures, read from its log alone (spec §5.6)."""

import math
from pathlib import Path

import pytest

from swarmshift.grid.metrics import METRICS, overtime_hours, run_metrics
from swarmshift.log.models import (
    AgentInfo,
    MoveEvent,
    PickEvent,
    SafetyCheckEvent,
    TaskCreatedEvent,
    TaskDoneEvent,
    WaitEvent,
)
from swarmshift.log.writer import read_log

GOLDEN = Path("tests/golden")
HOUR = 3_600_000


def golden(name):
    return read_log(GOLDEN / f"{name}.json.gz")


def with_events(log, events, agents=None):
    header = log.header if agents is None else log.header.model_copy(update={"agents": agents})
    return log.model_copy(update={"header": header, "events": events})


def person(pid, licences=("pick",), group="permanent", absent=None):
    return AgentInfo(
        id=pid,
        kind="picker",
        licences=list(licences),
        group=group,
        start_node="depot",
        absent=absent,
    )


def pick(t, agent, task, wrong=False):
    return PickEvent(
        t=t,
        t1=t + 10_000,
        agent=agent,
        task=task,
        sku="S1",
        node="A01.s00",
        face="A01.s00.L1",
        wrong_location=wrong,
    )


@pytest.mark.parametrize("name", ["tiny-full-fifo-0", "tiny-full-swarmshift-0"])
def test_the_kpis_match_the_summary(name):
    log = golden(name)
    s, m = log.summary, run_metrics(log)
    assert list(m) == list(METRICS)
    assert m["idle_min"] == s.idle_while_queued_ms / 60_000
    assert m["idle_people_min"] == s.idle_people_ms / 60_000
    assert m["idle_vehicles_min"] == s.idle_vehicles_ms / 60_000
    assert m["blocked_min"] == s.blocked_ms / 60_000
    assert m["on_time_share"] == s.orders_on_time / s.orders_due
    assert m["wrong_location_picks"] == s.wrong_location_picks
    assert m["tasks_done_permanent"] == s.groups["permanent"].tasks_done
    assert m["heavy_share_permanent"] == (
        s.groups["permanent"].heavy_done / s.groups["permanent"].tasks_done
    )


def test_figures_with_nothing_to_measure_are_none():
    m = run_metrics(golden("tiny-full-fifo-0"))
    assert m["tasks_done_temporary"] is None and m["heavy_share_temporary"] is None
    assert run_metrics(golden("tiny-fifo-0"))["on_time_share"] is None  # no outbound


def test_lines_per_hour_counts_only_true_face_picks():
    log = golden("tiny-fifo-0")  # a one-hour shift
    events = [
        pick(0, "W01", "T1"),
        pick(20_000, "W01", "T1", wrong=True),
        pick(40_000, "W02", "T2"),
    ]
    assert run_metrics(with_events(log, events))["lines_per_hour"] == 2


def test_distances_follow_the_layout():
    log = golden("tiny-full-fifo-0")
    at = {n.id: (n.x, n.y) for n in log.header.layout.nodes}
    walk = ["depot", "W.f", "W.b"]
    drive = ["W.f", "W.b"]
    events = [
        MoveEvent(t=0, t1=5_000, agent="W01", path=walk),
        MoveEvent(t=0, t1=5_000, agent="RT1", path=drive),
    ]
    m = run_metrics(with_events(log, events))
    assert m["walk_km"] == pytest.approx(
        (math.dist(at["depot"], at["W.f"]) + math.dist(at["W.f"], at["W.b"])) / 1000
    )
    assert m["drive_km"] == pytest.approx(math.dist(at["W.f"], at["W.b"]) / 1000)


def test_blocked_share_is_on_foot_time_less_breaks():
    log = golden("tiny-fifo-0")  # a one-hour shift
    agents = [
        person("W01"),
        person("W02", absent=True),  # not on the floor: no time
        person("W03", licences=("reach", "pick")),  # a driver: waits on the truck's track
    ]
    events = [
        WaitEvent(t=0, t1=600_000, agent="W01", reason="break", node="depot"),
        WaitEvent(t=600_000, t1=780_000, agent="W01", reason="slot", node="A01.s00"),
        WaitEvent(t=780_000, t1=960_000, agent="W01", reason="assignment", node="A01.s00"),
        WaitEvent(t=0, t1=900_000, agent="W03", reason="gate", node="A01.f"),
    ]
    m = run_metrics(with_events(log, events, agents))
    assert m["blocked_share"] == pytest.approx(180_000 / (HOUR - 600_000))


def test_stale_records_and_catches_come_from_the_driver_checks():
    log = golden("tiny-fifo-0")
    events = [
        SafetyCheckEvent(t=0, aisle="A01", truck="RT1", unseen=["W01"], stale=None),
        SafetyCheckEvent(t=1, aisle="A02", truck="RT1", unseen=[], stale=["W02", "W03"]),
        SafetyCheckEvent(t=2, aisle="A01", truck="RT1", unseen=[], stale=["W01"]),
    ]
    m = run_metrics(with_events(log, events))
    assert (m["unseen_picker_catches"], m["stale_records"]) == (
        log.summary.unseen_picker_catches,
        3,
    )


def test_overtime_is_the_due_lines_left_at_the_last_hours_pace():
    log = golden("tiny-fifo-0")  # a one-hour shift
    events = [
        TaskCreatedEvent(t=0, task="T1", cls="pick", lines=5, due=HOUR),
        TaskCreatedEvent(t=0, task="T2", cls="pick", lines=3, due=HOUR),
        TaskCreatedEvent(t=0, task="T3", cls="pick", lines=4),  # tomorrow's truck
        pick(100_000, "W01", "T1"),
        pick(200_000, "W01", "T1"),
        pick(300_000, "W01", "T1", wrong=True),
        pick(400_000, "W02", "T2"),
        pick(500_000, "W02", "T2"),
        pick(600_000, "W02", "T2"),
        TaskDoneEvent(t=700_000, task="T2", agent="W02"),
    ]
    # T1 has 3 lines left; the last hour saw 5 lines from 2 pickers, 2.5 an hour each.
    assert run_metrics(with_events(log, events))["overtime_h"] == pytest.approx(3 / 2.5)


def test_overtime_hours():
    assert overtime_hours(0, 0, 0) == 0
    assert overtime_hours(120, 60, 2) == 4.0
    assert overtime_hours(10, 0, 0) is None


def test_every_metric_says_which_way_is_better():
    assert METRICS["idle_min"].better == "lower"
    assert METRICS["on_time_share"].better == "higher" and METRICS["on_time_share"].points
    assert METRICS["lines_per_hour"].better == "higher"
    assert METRICS["tasks_done_permanent"].better is None
