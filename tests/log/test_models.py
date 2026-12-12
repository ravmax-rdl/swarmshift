from pathlib import Path

import pytest
from pydantic import ValidationError

from swarmshift.log.models import (
    AgentInfo,
    AssignEvent,
    KpiEvent,
    LayoutAisle,
    LayoutNode,
    LogLayout,
    MoveEvent,
    PickEvent,
    RunHeader,
    RunLog,
    RunSpecInfo,
    RunSummary,
    TaskCreatedEvent,
    TaskDoneEvent,
    TaskStartEvent,
    TaskVisibleEvent,
    WaitEvent,
)
from swarmshift.log.writer import LogWriter, export_schema, read_log, to_ms, write_log


def sample_header() -> RunHeader:
    return RunHeader(
        schema_version="0.1.0",
        shift_start="06:00",
        shift_ms=3_600_000,
        run=RunSpecInfo(scenario="tiny", policy="fifo", seed=0),
        params_hash="0" * 16,
        assumptions={"picker_speed_mps": 1.0},
        layout=LogLayout(
            name="t",
            bay_width_m=2.0,
            nodes=[
                LayoutNode(id="depot", x=-3.0, y=-2.0, kind="depot"),
                LayoutNode(id="A01.s00", x=0.0, y=2.0, kind="slot"),
            ],
            aisles=[LayoutAisle(id="A01", entry="A01.f", exit="A01.b", slots=["A01.s00"])],
        ),
        agents=[
            AgentInfo(
                id="W01", kind="picker", licences=["pick"], group="permanent", start_node="depot"
            )
        ],
    )


def sample_summary() -> RunSummary:
    return RunSummary(
        idle_while_queued_ms=1, blocked_ms=2, tasks_created=3, tasks_done=2, tasks_unfinished=1
    )


def sample_log() -> RunLog:
    events = [
        TaskCreatedEvent(type="task_created", t=0, task="T0001", cls="pick", lines=2),
        TaskVisibleEvent(type="task_visible", t=300_000, task="T0001"),
        AssignEvent(
            type="assign",
            t=300_000,
            task="T0001",
            agent="W01",
            policy="fifo",
            reason="FIFO",
            scores={"pick": 0.5},
        ),
        TaskStartEvent(type="task_start", t=300_000, task="T0001", agent="W01"),
        MoveEvent(type="move", t=300_000, t1=302_000, agent="W01", path=["depot", "W.f"]),
        WaitEvent(type="wait", t=302_000, t1=303_000, agent="W01", reason="entry", node="A01.f"),
        PickEvent(
            type="pick",
            t=303_000,
            t1=315_000,
            agent="W01",
            task="T0001",
            sku="S0001",
            node="A01.s00",
        ),
        TaskDoneEvent(type="task_done", t=330_000, task="T0001", agent="W01"),
        KpiEvent(
            type="kpi",
            t=360_000,
            idle_while_queued_ms=0,
            blocked_ms=1000,
            tasks_done=1,
            tasks_waiting=0,
        ),
    ]
    return RunLog(header=sample_header(), events=events, summary=sample_summary())


def test_roundtrip(tmp_path):
    log = sample_log()
    write_log(log, tmp_path / "a.json.gz")
    assert read_log(tmp_path / "a.json.gz") == log


def test_byte_identical_and_zero_mtime(tmp_path):
    write_log(sample_log(), tmp_path / "a.json.gz")
    write_log(sample_log(), tmp_path / "b.json.gz")
    a, b = (tmp_path / "a.json.gz").read_bytes(), (tmp_path / "b.json.gz").read_bytes()
    assert a == b and a[4:8] == b"\x00\x00\x00\x00"


def test_write_creates_parent_folders(tmp_path):
    write_log(sample_log(), tmp_path / "x" / "y" / "a.json.gz")
    assert (tmp_path / "x" / "y" / "a.json.gz").exists()


def test_finish_sorts_stably():
    w = LogWriter(sample_header())
    for t, task in [(5, "a"), (1, "b"), (5, "c")]:
        w.emit(TaskVisibleEvent(type="task_visible", t=t, task=task))
    assert [e.task for e in w.finish(sample_summary()).events] == ["b", "a", "c"]


def test_unknown_event_type_rejected():
    raw = sample_log().model_dump()
    raw["events"].append({"type": "bogus", "t": 0})
    with pytest.raises(ValidationError):
        RunLog.model_validate(raw)


def test_schema_has_type_discriminator(tmp_path):
    export_schema(tmp_path / "s.json")
    assert '"propertyName": "type"' in (tmp_path / "s.json").read_text(encoding="utf-8")


def test_to_ms_rounds():
    assert (to_ms(2.0004), to_ms(2.0006), to_ms(0.1 + 0.2)) == (2000, 2001, 300)


def test_schema_marks_event_type_required(tmp_path):
    # The log is serialized output, so every field (including defaulted `type`) is always present.
    import json

    export_schema(tmp_path / "s.json")
    defs = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["$defs"]
    assert "type" in defs["MoveEvent"]["required"]
    assert "type" in defs["KpiEvent"]["required"]


def test_gate_events_parse_from_the_union():
    from pydantic import TypeAdapter

    from swarmshift.log.models import Event, GateEvent

    e = TypeAdapter(Event).validate_python(
        {"type": "gate", "t": 1_000, "aisle": "A01", "state": "closed"}
    )
    assert e == GateEvent(t=1_000, aisle="A01", state="closed")


def test_a_1_1_header_without_policy_params_still_loads():
    from swarmshift.log.models import RunParams

    assert RunParams.model_validate({"orders_pct": 100}).policy is None


def test_schema_version():
    from swarmshift.log.models import SCHEMA_VERSION

    assert SCHEMA_VERSION == "1.7.0"


NEW_EVENTS = [
    {
        "type": "handle",
        "t": 1_000,
        "t1": 41_000,
        "agent": "RT1",
        "task": "RP0001",
        "node": "RS01",
        "action": "lift",
    },
    {"type": "vehicle", "t": 1_000, "vehicle": "RT1", "state": "taken", "driver": "W25"},
    {"type": "vehicle", "t": 2_000, "vehicle": "FL2", "state": "down"},
    {"type": "safety_check", "t": 1_000, "aisle": "A03", "truck": "RT2", "unseen": ["W14"]},
    {"type": "truck_arrive", "t": 1_800_000, "dock": "D4", "pallets": 18},
    {"type": "truck_depart", "t": 14_400_000, "dock": "D1", "orders_on_time": 40, "orders_late": 3},
    {"type": "task_cancelled", "t": 14_400_000, "task": "LD0007", "reason": "truck departed"},
]


@pytest.mark.parametrize("raw", NEW_EVENTS, ids=lambda r: f"{r['type']}")
def test_new_events_parse_from_the_union(raw):
    from pydantic import TypeAdapter

    from swarmshift.log.models import Event

    event = TypeAdapter(Event).validate_python(raw)
    assert event.model_dump(exclude_none=True) == raw


def test_task_created_takes_every_class_and_its_place():
    e = TaskCreatedEvent(
        t=0, task="RP0001", cls="replenish", lines=0, node="RS01", sku="S0001", due=None
    )
    assert (e.cls, e.node, e.sku, e.due, e.dock) == ("replenish", "RS01", "S0001", None, None)


def test_a_1_2_log_still_loads():
    log = read_log(Path("tests/fixtures/log-1.2.0.json.gz"))
    assert log.header.schema_version == "1.2.0"
    assert log.summary.idle_people_ms is None and log.summary.orders_due is None


EVENTS_1_4 = [
    {
        "type": "scan",
        "t": 1_000,
        "agent": "W03",
        "kind": "check_in",
        "location": "A02",
        "missing": False,
    },
    {
        "type": "scan",
        "t": 2_000,
        "agent": "W03",
        "kind": "pick",
        "location": "A02.s03.L1",
        "missing": True,
        "task": "T0001",
        "sku": "S0013",
        "truth": ["wrong_location", "duplicate"],
    },
    {
        "type": "scan",
        "t": 3_000,
        "agent": "W17",
        "kind": "count",
        "location": "A05.s00.R2",
        "missing": False,
        "task": "CC0004",
        "sku": "S0410",
        "qty": 17,
        "truth": ["mismatch"],
    },
    {
        "type": "override",
        "t": 4_000,
        "spec": {"t": "10:42", "type": "reassign", "task": "T0123", "worker": "W07"},
        "applied": False,
        "reason": "T0123 is already done",
    },
    {
        "type": "pick",
        "t": 5_000,
        "t1": 185_000,
        "agent": "W19",
        "task": "T0002",
        "sku": "S0007",
        "node": "A01.s02",
        "face": "A01.s02.L1",
        "wrong_location": True,
    },
    {
        "type": "wait",
        "t1": 186_000,
        "t": 6_000,
        "agent": "W04",
        "node": "D2",
        "reason": "radio",
    },
    {
        "type": "wait",
        "t1": 1_807_000,
        "t": 7_000,
        "agent": "W05",
        "node": "depot",
        "reason": "break",
    },
]


@pytest.mark.parametrize(
    "raw", EVENTS_1_4, ids=lambda r: f"{r['type']}-{r.get('kind', r.get('reason', ''))}"
)
def test_scan_and_override_events_round_trip(raw):
    from pydantic import TypeAdapter

    from swarmshift.log.models import Event

    event = TypeAdapter(Event).validate_python(raw)
    assert event.model_dump(exclude_none=True) == raw


def test_1_4_header_and_summary_fields():
    from swarmshift.log.models import AgentInfo, RunParams, RunSummary

    agent = AgentInfo(
        id="W09",
        kind="picker",
        licences=["pick"],
        group="permanent",
        start_node="depot",
        absent=True,
    )
    params = RunParams(
        orders_pct=100,
        absent_pct=15,
        scans_missing_pct=20,
        overrides=[{"t": "10:42", "type": "send_vehicle", "vehicle": "RT3", "to": "D2"}],
    )
    summary = RunSummary(
        idle_while_queued_ms=0,
        blocked_ms=0,
        tasks_created=0,
        tasks_done=0,
        tasks_unfinished=0,
        wrong_location_picks=12,
        unseen_picker_catches=3,
    )
    assert (agent.absent, params.absent_pct, params.scans_missing_pct) == (True, 15, 20)
    assert params.overrides[0]["vehicle"] == "RT3"
    assert (summary.wrong_location_picks, summary.unseen_picker_catches) == (12, 3)


def test_a_1_3_log_still_loads():
    log = read_log(Path("tests/fixtures/log-1.3.0.json.gz"))
    assert log.header.schema_version == "1.3.0"
    assert log.summary.wrong_location_picks is None and log.summary.unseen_picker_catches is None
    assert all(a.absent is None for a in log.header.agents)


def test_place_event_round_trips():
    from pydantic import TypeAdapter

    from swarmshift.log.models import Event

    raw = {
        "type": "place",
        "t": 40_000,
        "task": "PA0007",
        "sku": "S0412",
        "slots": ["A03.s04", "A11.s19"],
        "rule": "scatter",
        "reason": "A03 is busy: 3 pickers · split across A03 and A11",
    }
    event = TypeAdapter(Event).validate_python(raw)
    assert event.model_dump(exclude_none=True) == raw


def test_summary_groups_and_orders_file_round_trip():
    from swarmshift.log.models import GroupTasks, RunParams, RunSummary

    summary = RunSummary(
        idle_while_queued_ms=0,
        blocked_ms=0,
        tasks_created=0,
        tasks_done=0,
        tasks_unfinished=0,
        groups={"temporary": GroupTasks(tasks_done=40, heavy_done=6)},
    )
    again = RunSummary.model_validate_json(summary.model_dump_json())
    assert again.groups["temporary"] == GroupTasks(tasks_done=40, heavy_done=6)
    params = RunParams(orders_pct=100, orders_file="export.csv#1a2b3c4d")
    assert params.orders_file == "export.csv#1a2b3c4d"


def test_a_1_4_log_still_loads():
    log = read_log(Path("tests/fixtures/log-1.4.0.json.gz"))
    assert log.header.schema_version == "1.4.0"
    assert log.summary.groups is None and log.header.params.orders_file is None
