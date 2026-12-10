"""The event log: the one contract between the simulation and the viewer.

A run produces one self-contained `RunLog`: a header (run spec, resolved layout, agents),
a time-ordered list of events, and a summary. Every time is an integer number of
milliseconds since shift start. TypeScript types for the viewer are generated from
`RunLog.model_json_schema()`, so change these models, not the generated files.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.7.0"

# "vehicle" (waiting for a free vehicle) was added in 1.3.0; it is not blocked time.
# "break" and "radio" were added in 1.4.0: a person on break, and a free person the system
# hasn't seen finish (their done scan was lost) until they radio in.
WaitReason = Literal["slot", "entry", "truck", "gate", "assignment", "vehicle", "break", "radio"]
# "truck" (a truck waits at or works in the aisle) and "backout" were added in 1.3.0.
GateState = Literal["open", "closed", "truck", "backout"]
TaskClass = Literal["pick", "replenish", "putaway", "unload", "load", "count"]


class _Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, json_schema_serialization_defaults_required=True
    )


# --- header -------------------------------------------------------------------------------


class LayoutNode(_Model):
    id: str
    x: float
    y: float
    # "dock", "staging", "parking" and "reserve" were added in 1.3.0.
    kind: Literal["slot", "end", "corridor", "depot", "dock", "staging", "parking", "reserve"]


class LayoutAisle(_Model):
    id: str
    entry: str
    exit: str
    slots: list[str]


class LogLayout(_Model):
    name: str
    bay_width_m: float
    nodes: list[LayoutNode]
    aisles: list[LayoutAisle]
    overflow: list[str] | None = None  # added in 1.3.0: slots with an overflow pallet position


class AgentInfo(_Model):
    id: str
    # "picker" means any person; vehicles ("reach_truck", "forklift") were added in 1.3.0.
    kind: Literal["picker", "reach_truck", "forklift"]
    licences: list[str]
    group: Literal["permanent", "temporary"] | None  # null for vehicles (1.3.0)
    start_node: str
    absent: bool | None = None  # added in 1.4.0: true for a person absent all shift


class RunSpecInfo(_Model):
    scenario: str
    policy: str
    seed: int


class RunParams(_Model):
    orders_pct: int  # order volume as a percentage of the scenario's lines per hour
    # Added in 1.2.0: the policy's resolved parameters; null when the policy has none.
    policy: dict[str, float] | None = None
    # Added in 1.4.0: shares that replace the scenario's (null: the scenario's own), and the
    # overrides in force, the scenario's and the run's (null: none).
    absent_pct: int | None = None
    scans_missing_pct: int | None = None
    overrides: list[dict[str, str]] | None = None
    # Added in 1.5.0: an imported order file, as "name#<8 hex digits of its SHA-256>".
    orders_file: str | None = None
    # Added in 1.6.0: task times and staffing as a percentage of the scenario's (null: as
    # the scenario has them), for the sensitivity check.
    task_time_pct: int | None = None
    staff_pct: int | None = None
    # Added in 1.7.0: the trained models the run used (null: none), and each one's file as
    # "name#<8 hex digits of its SHA-256>"; tuned parameters are named by their values.
    models: list[str] | None = None
    model_files: dict[str, str] | None = None


class RunHeader(_Model):
    schema_version: str
    shift_start: str
    shift_ms: int
    run: RunSpecInfo
    params_hash: str  # policy, seed, params and the exact scenario/layout/assumptions files
    # The labelled assumptions in force for this run. Lists (unit weights and their
    # shares) were added in 1.5.0.
    assumptions: dict[str, float | list[float]]
    layout: LogLayout
    agents: list[AgentInfo]
    params: RunParams | None = None  # added in 1.1.0; 1.0.0 logs lack it, so null means default


# --- events -------------------------------------------------------------------------------


class MoveEvent(_Model):
    type: Literal["move"] = "move"
    t: int
    t1: int
    agent: str
    path: list[str]


class WaitEvent(_Model):
    type: Literal["wait"] = "wait"
    t: int
    t1: int
    agent: str
    reason: WaitReason
    node: str


class TaskCreatedEvent(_Model):
    type: Literal["task_created"] = "task_created"
    t: int
    task: str
    cls: TaskClass  # every class from 1.3.0; "pick" only before
    lines: int
    # Added in 1.3.0; null where they do not apply.
    node: str | None = None  # where the task starts
    sku: str | None = None
    due: int | None = None  # ms: the departure the work must make
    dock: str | None = None


class TaskVisibleEvent(_Model):
    type: Literal["task_visible"] = "task_visible"
    t: int
    task: str


class AssignEvent(_Model):
    type: Literal["assign"] = "assign"
    t: int
    task: str
    agent: str
    policy: str
    reason: str
    scores: dict[str, float]


class TaskStartEvent(_Model):
    type: Literal["task_start"] = "task_start"
    t: int
    task: str
    agent: str


class TaskDoneEvent(_Model):
    type: Literal["task_done"] = "task_done"
    t: int
    task: str
    agent: str


class PickEvent(_Model):
    type: Literal["pick"] = "pick"
    t: int
    t1: int
    agent: str
    task: str
    sku: str
    node: str
    # Added in 1.4.0: the face visited, and whether the SKU was truly there. A visit to a
    # wrong record spans the search penalty, and KPI 4 counts it.
    face: str | None = None
    wrong_location: bool | None = None


ScanKind = Literal["check_in", "check_out", "pick", "count", "done"]
Truth = Literal["wrong_location", "duplicate", "mismatch"]


class ScanEvent(_Model):
    """Added in 1.4.0. Every scan is logged, including those the system never received
    (`missing`). `truth` labels the injected errors a scan carries, as ground truth."""

    type: Literal["scan"] = "scan"
    t: int
    agent: str
    kind: ScanKind
    location: str  # an aisle for check-in and check-out, a face for pick and count, a node
    missing: bool
    task: str | None = None
    sku: str | None = None
    qty: int | None = None  # units counted, on a count scan with face stock
    truth: list[Truth] | None = None


class OverrideEvent(_Model):
    """Added in 1.4.0: a supervisor override, applied or rejected with its reason."""

    type: Literal["override"] = "override"
    t: int
    spec: dict[str, str]
    applied: bool
    reason: str


class PlaceEvent(_Model):
    """Added in 1.5.0: where an overflow pallet goes. `nearest` is the baselines' slot;
    Swarmshift keeps it in one `larder` slot near its face or splits it (`scatter`)."""

    type: Literal["place"] = "place"
    t: int
    task: str
    sku: str
    slots: list[str]
    rule: Literal["nearest", "larder", "scatter"]
    reason: str


class GateEvent(_Model):
    type: Literal["gate"] = "gate"
    t: int
    aisle: str
    state: GateState


class HandleEvent(_Model):
    """Added in 1.3.0: a person or vehicle handling a pallet or counting, in place."""

    type: Literal["handle"] = "handle"
    t: int
    t1: int
    agent: str
    task: str
    node: str
    action: Literal["lift", "lower", "count", "load", "unload"]


class VehicleEvent(_Model):
    """Added in 1.3.0. A driver rides the vehicle between `taken` and `parked`."""

    type: Literal["vehicle"] = "vehicle"
    t: int
    vehicle: str
    state: Literal["taken", "parked", "up", "down", "reported_down"]
    driver: str | None = None


class SafetyCheckEvent(_Model):
    """Added in 1.3.0: the driver's look down the aisle found pickers the data missed. Since
    1.5.0 it can also find the aisle empty while the data still places pickers in it (a lost
    check-out): those are `stale`, and the system takes them out of the aisle."""

    type: Literal["safety_check"] = "safety_check"
    t: int
    aisle: str
    truck: str
    unseen: list[str]
    stale: list[str] | None = None


class TruckArriveEvent(_Model):
    """Added in 1.3.0: an inbound truck at a dock."""

    type: Literal["truck_arrive"] = "truck_arrive"
    t: int
    dock: str
    pallets: int


class TruckDepartEvent(_Model):
    """Added in 1.3.0: an outbound truck leaves; its orders are on time or late."""

    type: Literal["truck_depart"] = "truck_depart"
    t: int
    dock: str
    orders_on_time: int
    orders_late: int


class TaskCancelledEvent(_Model):
    """Added in 1.3.0: a task that can no longer be done, and why."""

    type: Literal["task_cancelled"] = "task_cancelled"
    t: int
    task: str
    reason: str


class KpiEvent(_Model):
    type: Literal["kpi"] = "kpi"
    t: int
    idle_while_queued_ms: int
    blocked_ms: int
    tasks_done: int
    tasks_waiting: int
    # Added in 1.3.0. idle_while_queued_ms is people plus vehicles.
    idle_people_ms: int | None = None
    idle_vehicles_ms: int | None = None
    orders_on_time: int | None = None
    orders_late: int | None = None
    wrong_location_picks: int | None = None  # added in 1.4.0: KPI 4


class FlagEvent(_Model):
    """Added in 1.7.0: a scan the anomaly detector flagged at a WMS export tick."""

    type: Literal["flag"] = "flag"
    t: int  # the export tick that scored it
    scan_t: int  # when the scan was made
    agent: str
    kind: str  # the scan's kind: pick or count
    location: str  # the face scanned
    sku: str
    rule: bool  # the SKU was scanned outside the aisle of its recorded face
    model: bool  # the model's score passed its threshold
    score: float | None = None  # the model's anomaly score, 0 to 1; null when the model is off
    hint: str | None = None  # the face the SKU's picks now go to, when not its recorded one
    count: str | None = None  # the count task queued for the face, if a new one was


class ForecastEvent(_Model):
    """Added in 1.7.0: the forecaster's arrivals for the next `horizon_ms`, per class, made
    at `t`, beside the last hour's moving average and what then arrived (cut at shift end)."""

    type: Literal["forecast"] = "forecast"
    t: int
    horizon_ms: int
    predicted: dict[str, float]
    baseline: dict[str, float]
    actual: dict[str, int]


Event = Annotated[
    MoveEvent
    | WaitEvent
    | TaskCreatedEvent
    | TaskVisibleEvent
    | AssignEvent
    | TaskStartEvent
    | TaskDoneEvent
    | PickEvent
    | ScanEvent
    | OverrideEvent
    | PlaceEvent
    | GateEvent
    | HandleEvent
    | VehicleEvent
    | SafetyCheckEvent
    | TruckArriveEvent
    | TruckDepartEvent
    | TaskCancelledEvent
    | KpiEvent
    | FlagEvent
    | ForecastEvent,
    Field(discriminator="type"),
]


# --- summary and the whole log ------------------------------------------------------------


class GroupTasks(_Model):
    """Added in 1.5.0: tasks one worker group finished, and how many were heavy."""

    tasks_done: int
    heavy_done: int


class RunSummary(_Model):
    idle_while_queued_ms: int
    blocked_ms: int
    tasks_created: int
    tasks_done: int
    tasks_unfinished: int
    # Added in 1.3.0. idle_while_queued_ms is people plus vehicles; orders_due counts the
    # orders with a truck that shift.
    idle_people_ms: int | None = None
    idle_vehicles_ms: int | None = None
    orders_due: int | None = None
    orders_on_time: int | None = None
    orders_late: int | None = None
    # Added in 1.4.0: KPI 4, and how often the driver's check caught pickers the observed
    # state missed.
    wrong_location_picks: int | None = None
    unseen_picker_catches: int | None = None
    # Added in 1.5.0: tasks done and heavy tasks done by worker group (the fairness check).
    groups: dict[str, GroupTasks] | None = None


class RunLog(_Model):
    header: RunHeader
    events: list[Event]
    summary: RunSummary
