"""The run engine: one shift of one scenario under one policy, written as an event log.

Processes: order arrivals, WMS export ticks, one process per person, and KPI ticks. The
policy only ever sees an `ObservedState` built from export ticks; KPIs are measured on
the true state. `env.run(until=shift end)` means nothing scheduled exactly at shift end
runs; open waits are closed at shift end afterwards.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import simpy
from pydantic import BaseModel, ConfigDict, Field

from swarmshift.assumptions import load_assumptions
from swarmshift.floor.layout import Layout, load_layout
from swarmshift.kpi.counters import KpiCounters
from swarmshift.log.models import (
    SCHEMA_VERSION,
    AgentInfo,
    AssignEvent,
    GateEvent,
    GateState,
    LayoutAisle,
    LayoutNode,
    LogLayout,
    PickEvent,
    RunHeader,
    RunLog,
    RunParams,
    RunSpecInfo,
    TaskCreatedEvent,
    TaskDoneEvent,
    TaskStartEvent,
    TaskVisibleEvent,
    WaitReason,
)
from swarmshift.log.track import Track
from swarmshift.log.writer import LogWriter, to_ms
from swarmshift.observe.state import ObservedState, PersonView, TaskView
from swarmshift.observe.wms import visible_at_s
from swarmshift.policies.base import PolicyContext, get_policy, policy_params
from swarmshift.policies.estimate import Estimator
from swarmshift.sim.motion import Lanes, Mover, SimGen
from swarmshift.sim.rng import MAX_ORDERS_PCT, MAX_SEED, MIN_ORDERS_PCT, MIN_SEED, Streams
from swarmshift.sim.scenario import PersonSpec, load_scenario
from swarmshift.sim.work import PickLine, PickTask, generate_pick_tasks, s_shape_order

START_NODE = "depot"
BLOCKED_REASONS: frozenset[WaitReason] = frozenset({"slot", "entry", "truck", "gate"})


class RunSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    scenario: Path
    policy: str = "fifo"
    seed: int = Field(default=0, ge=MIN_SEED, le=MAX_SEED)
    orders_pct: int = Field(default=100, ge=MIN_ORDERS_PCT, le=MAX_ORDERS_PCT)
    policy_params: dict[str, float] = Field(default_factory=dict)  # overrides of the defaults


@dataclass(frozen=True)
class RunResult:
    log: RunLog


def _log_layout(layout: Layout) -> LogLayout:
    return LogLayout(
        name=layout.name,
        bay_width_m=layout.bay_width_m,
        nodes=[LayoutNode(id=n.id, x=n.x_m, y=n.y_m, kind=n.kind) for n in layout.nodes.values()],
        aisles=[
            LayoutAisle(id=a.id, entry=a.entry, exit=a.exit, slots=list(a.slots))
            for a in layout.aisles
        ],
    )


def params_hash(spec: RunSpec) -> str:
    """Short, stable hash of what determines a run: policy, seed, params and the input files."""
    scenario = load_scenario(spec.scenario)
    resolved = policy_params(spec.policy, spec.policy_params)
    key: dict[str, object] = {
        "policy": spec.policy,
        "seed": spec.seed,
        "orders_pct": spec.orders_pct,
    }
    if resolved is not None:  # policies without parameters keep their thin-slice hashes
        key["policy_params"] = resolved
    digest = hashlib.sha256(json.dumps(key).encode())
    for path in (spec.scenario, scenario.layout, scenario.assumptions):
        digest.update(b"\0" + Path(path).read_bytes())
    return digest.hexdigest()[:16]


def _group_by_aisle(lines: list[PickLine]) -> list[tuple[str, list[PickLine]]]:
    groups: list[tuple[str, list[PickLine]]] = []
    for ln in lines:
        if groups and groups[-1][0] == ln.aisle:
            groups[-1][1].append(ln)
        else:
            groups.append((ln.aisle, [ln]))
    return groups


def run(spec: RunSpec) -> RunResult:
    scenario = load_scenario(spec.scenario)
    layout = load_layout(scenario.layout)
    assumptions = load_assumptions(scenario.assumptions)
    streams = Streams(spec.seed)
    estimator = Estimator(layout, assumptions.picker_speed_mps, assumptions.pick_time_mean_s)
    policy = get_policy(
        spec.policy, PolicyContext(layout, estimator, streams.ties), spec.policy_params
    )
    tasks = generate_pick_tasks(scenario, layout, streams, orders_pct=spec.orders_pct)
    shift_s = scenario.shift.length_s
    interval_s = assumptions.wms_export_interval_s
    people = sorted(scenario.people, key=lambda p: p.id)

    writer = LogWriter(
        RunHeader(
            schema_version=SCHEMA_VERSION,
            shift_start=scenario.shift.start,
            shift_ms=shift_s * 1000,
            run=RunSpecInfo(scenario=scenario.name, policy=policy.name, seed=spec.seed),
            params_hash=params_hash(spec),
            assumptions=assumptions.model_dump(),
            layout=_log_layout(layout),
            agents=[
                AgentInfo(
                    id=p.id,
                    kind="picker",
                    licences=list(p.licences),
                    group=p.group,
                    start_node=START_NODE,
                )
                for p in people
            ],
            params=RunParams(orders_pct=spec.orders_pct, policy=policy.params),
        )
    )
    env = simpy.Environment()
    lanes = Lanes(env, layout)
    kpi = KpiCounters({p.id: frozenset(p.licences) for p in people})

    by_id = {t.id: t for t in tasks}
    stops_by_aisle = {t.id: dict(_group_by_aisle(s_shape_order(t.lines, layout))) for t in tasks}
    aisle_order = {tid: tuple(groups) for tid, groups in stops_by_aisle.items()}
    occupancy = {a.id: 0 for a in layout.aisles}  # check-ins minus check-outs, per aisle
    occupancy_changed = [env.event()]
    gate_state: dict[str, GateState] = {}
    views: dict[str, TaskView] = {}  # what the WMS shows of each visible task
    waiting_now: list[tuple[TaskView, ...] | None] = [None]
    assigned: set[str] = set()
    waiters: dict[str, simpy.Event] = {}  # people waiting for work, each on their own event
    free_since: dict[str, float] = {}
    free_people: dict[str, PersonView] = {}
    open_assignment: dict[str, float] = {}

    mu = math.log(assumptions.pick_time_mean_s) - assumptions.pick_time_sigma**2 / 2

    def on_wait(reason: WaitReason, ms: int) -> None:
        if reason in BLOCKED_REASONS:
            kpi.add_blocked(ms)

    movers = {
        p.id: Mover(
            env,
            layout,
            lanes,
            Track(writer, p.id),
            speed_mps=assumptions.picker_speed_mps,
            start_node=START_NODE,
            on_wait=on_wait,
        )
        for p in people
    }

    def wake() -> None:
        """Ask everyone waiting for work again: at export ticks, when someone becomes free,
        and after every assignment. A batch policy such as Hungarian can save a task for a
        person who is already waiting, and that person must hear about it at once.
        Waiting people are asked in the order they became free, so the longest idle asks first."""
        for pid in sorted(waiters, key=lambda p: (free_since[p], p)):
            waiters.pop(pid).succeed()

    def arrivals() -> SimGen:
        for task in tasks:
            yield env.timeout(max(0.0, task.created_s - env.now))
            writer.emit(
                TaskCreatedEvent(
                    t=to_ms(task.created_s), task=task.id, cls="pick", lines=len(task.lines)
                )
            )
            kpi.task_waiting(task.created_s, "pick", +1)

    def exports() -> SimGen:
        due: dict[float, list[PickTask]] = defaultdict(list)
        for task in tasks:
            due[visible_at_s(task.created_s, interval_s)].append(task)
        tick = 0
        while tick < shift_s:
            yield env.timeout(tick - env.now)
            for task in due.get(tick, []):
                views[task.id] = TaskView(
                    id=task.id,
                    cls=task.cls,
                    created_ms=to_ms(task.created_s),
                    visible_ms=to_ms(tick),
                    first_aisle=aisle_order[task.id][0],
                    aisles=aisle_order[task.id],
                    lines=len(task.lines),
                )
                waiting_now[0] = None
                writer.emit(TaskVisibleEvent(t=to_ms(tick), task=task.id))
            wake()
            tick += interval_s

    def observed_state() -> ObservedState:
        if waiting_now[0] is None:  # rebuilt only after a task becomes visible or is assigned
            waiting_now[0] = tuple(
                sorted(
                    (views[tid] for tid in views if tid not in assigned),
                    key=lambda tv: (tv.created_ms, tv.id),
                )
            )
        free = tuple(free_people[pid] for pid in sorted(free_people))
        return ObservedState(
            now_ms=to_ms(env.now), waiting=waiting_now[0], free=free, occupancy=dict(occupancy)
        )

    def check(aisle_id: str, delta: int) -> None:
        """A check-in (+1) or check-out (-1) scan. Every scan arrives in this model, so the
        observed occupancy is the true one. Logs the aisle's gate if the policy's view of it
        changed, and wakes anyone held at a gate."""
        occupancy[aisle_id] += delta
        state = policy.gate(observed_state(), aisle_id)
        if state is not None and state != gate_state.get(aisle_id, "open"):
            gate_state[aisle_id] = state
            writer.emit(GateEvent(t=to_ms(env.now), aisle=aisle_id, state=state))
        fired, occupancy_changed[0] = occupancy_changed[0], env.event()
        fired.succeed()

    def do_pick_task(person: PersonSpec, mover: Mover, task: PickTask) -> SimGen:
        licences = frozenset(person.licences)

        def view() -> PersonView:
            return PersonView(id=person.id, licences=licences, role=person.role, node=mover.node)

        remaining = list(aisle_order[task.id])
        while remaining:
            route = policy.next_aisle(observed_state(), view(), tuple(remaining))
            if route.aisle not in remaining:
                raise ValueError(
                    f"policy {policy.name} routed {person.id} to {route.aisle}, "
                    f"which is not on its list {tuple(remaining)}"
                )
            aisle = layout.aisle(route.aisle)
            yield from mover.walk_open(aisle.entry)
            arrived_ms = to_ms(env.now)
            while hold_ms := policy.admit(
                observed_state(), view(), aisle.id, to_ms(env.now) - arrived_ms
            ):
                mover.start_wait("gate")
                yield env.any_of([occupancy_changed[0], env.timeout(hold_ms / 1000)])
            mover.end_wait()
            lines = stops_by_aisle[task.id][aisle.id]
            per_slot: dict[str, list[tuple[PickLine, float]]] = defaultdict(list)
            for ln in lines:
                dur = round(float(streams.task_times.lognormal(mu, assumptions.pick_time_sigma)), 3)
                per_slot[ln.slot].append((ln, dur))
            stops = {slot: round(sum(d for _, d in items), 3) for slot, items in per_slot.items()}

            def on_stop(slot: str, t0: float, _t1: float, slot_lines=per_slot) -> None:
                cursor = t0
                for ln, dur in slot_lines[slot]:
                    writer.emit(
                        PickEvent(
                            t=to_ms(cursor),
                            t1=to_ms(cursor + dur),
                            agent=person.id,
                            task=task.id,
                            sku=ln.sku,
                            node=slot,
                        )
                    )
                    cursor += dur

            yield from mover.traverse(
                aisle,
                stops,
                on_stop,
                on_enter=lambda a=aisle.id: check(a, +1),
                on_exit=lambda a=aisle.id: check(a, -1),
            )
            remaining.remove(aisle.id)
        yield from mover.walk_open(START_NODE)

    def worker(person: PersonSpec) -> SimGen:
        mover = movers[person.id]
        kpi.set_free(env.now, person.id, True)
        licences = frozenset(person.licences)
        just_freed = True
        while True:
            view = PersonView(id=person.id, licences=licences, role=person.role, node=mover.node)
            free_people[person.id] = view
            if just_freed:
                just_freed = False
                free_since[person.id] = env.now
                wake()
            choice = policy.choose(observed_state(), view)
            if choice is None:
                open_assignment[person.id] = env.now
                waiters[person.id] = env.event()
                yield waiters[person.id]
                mover.track.wait(mover.node, "assignment", open_assignment.pop(person.id), env.now)
                continue
            if choice.task_id not in views or choice.task_id in assigned:
                raise ValueError(
                    f"policy {policy.name} chose {choice.task_id}, which is not waiting"
                )
            task = by_id[choice.task_id]
            assigned.add(task.id)
            waiting_now[0] = None
            del free_people[person.id]
            kpi.task_waiting(env.now, task.cls, -1)
            kpi.set_free(env.now, person.id, False)
            now_ms = to_ms(env.now)
            writer.emit(
                AssignEvent(
                    t=now_ms,
                    task=task.id,
                    agent=person.id,
                    policy=policy.name,
                    reason=choice.reason,
                    scores=dict(choice.scores),
                )
            )
            writer.emit(TaskStartEvent(t=now_ms, task=task.id, agent=person.id))
            wake()
            yield from do_pick_task(person, mover, task)
            writer.emit(TaskDoneEvent(t=to_ms(env.now), task=task.id, agent=person.id))
            kpi.task_done()
            kpi.set_free(env.now, person.id, True)
            just_freed = True

    def kpi_ticks() -> SimGen:
        while True:
            yield env.timeout(assumptions.kpi_tick_s)
            writer.emit(kpi.snapshot(env.now))

    env.process(arrivals())
    env.process(exports())
    for person in people:
        env.process(worker(person))
    env.process(kpi_ticks())
    env.run(until=shift_s)

    for person in people:
        mover = movers[person.id]
        if person.id in open_assignment:
            mover.track.wait(mover.node, "assignment", open_assignment.pop(person.id), shift_s)
        mover.close(shift_s)

    created = sum(1 for t in tasks if t.created_s < shift_s)
    summary = kpi.summary(shift_s, tasks_created=created, tasks_unfinished=0)
    summary = summary.model_copy(update={"tasks_unfinished": created - summary.tasks_done})
    return RunResult(log=writer.finish(summary))
