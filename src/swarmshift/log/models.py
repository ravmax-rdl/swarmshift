"""The event log: the one contract between the simulation and the viewer.

A run produces one self-contained `RunLog`: a header (run spec, resolved layout, agents),
a time-ordered list of events, and a summary. Every time is an integer number of
milliseconds since shift start. TypeScript types for the viewer are generated from
`RunLog.model_json_schema()`, so change these models, not the generated files.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.2.0"

WaitReason = Literal["slot", "entry", "truck", "gate", "assignment"]
GateState = Literal["open", "closed"]


class _Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, json_schema_serialization_defaults_required=True
    )


# --- header -------------------------------------------------------------------------------


class LayoutNode(_Model):
    id: str
    x: float
    y: float
    kind: Literal["slot", "end", "corridor", "depot"]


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


class AgentInfo(_Model):
    id: str
    kind: Literal["picker"]
    licences: list[str]
    group: Literal["permanent", "temporary"]
    start_node: str


class RunSpecInfo(_Model):
    scenario: str
    policy: str
    seed: int


class RunParams(_Model):
    orders_pct: int  # order volume as a percentage of the scenario's lines per hour
    # Added in 1.2.0: the policy's resolved parameters; null when the policy has none.
    policy: dict[str, float] | None = None


class RunHeader(_Model):
    schema_version: str
    shift_start: str
    shift_ms: int
    run: RunSpecInfo
    params_hash: str  # policy, seed, params and the exact scenario/layout/assumptions files
    assumptions: dict[str, float]  # the labelled assumptions in force for this run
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
    cls: Literal["pick"]
    lines: int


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


class GateEvent(_Model):
    type: Literal["gate"] = "gate"
    t: int
    aisle: str
    state: GateState


class KpiEvent(_Model):
    type: Literal["kpi"] = "kpi"
    t: int
    idle_while_queued_ms: int
    blocked_ms: int
    tasks_done: int
    tasks_waiting: int


Event = Annotated[
    MoveEvent
    | WaitEvent
    | TaskCreatedEvent
    | TaskVisibleEvent
    | AssignEvent
    | TaskStartEvent
    | TaskDoneEvent
    | PickEvent
    | GateEvent
    | KpiEvent,
    Field(discriminator="type"),
]


# --- summary and the whole log ------------------------------------------------------------


class RunSummary(_Model):
    idle_while_queued_ms: int
    blocked_ms: int
    tasks_created: int
    tasks_done: int
    tasks_unfinished: int


class RunLog(_Model):
    header: RunHeader
    events: list[Event]
    summary: RunSummary
