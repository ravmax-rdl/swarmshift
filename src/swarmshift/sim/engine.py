"""The run engine: one shift of one scenario under one policy, written as an event log.

Processes: order arrivals, WMS export ticks, one process per person, and KPI ticks. The
policy only ever sees an `ObservedState` built from export ticks; KPIs are measured on
the true state. `env.run(until=shift end)` means nothing scheduled exactly at shift end
runs; open waits are closed at shift end afterwards.
"""

from __future__ import annotations

import hashlib
import json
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
    LayoutAisle,
    LayoutNode,
    LogLayout,
    RunHeader,
    RunLog,
    RunParams,
    RunSpecInfo,
)
from swarmshift.log.track import Track
from swarmshift.log.writer import LogWriter
from swarmshift.policies.base import PolicyContext, get_policy, policy_params
from swarmshift.policies.estimate import Estimator
from swarmshift.sim.flows import arrivals, exports, kpi_ticks
from swarmshift.sim.motion import Mover
from swarmshift.sim.people import worker
from swarmshift.sim.rng import MAX_ORDERS_PCT, MAX_SEED, MIN_ORDERS_PCT, MIN_SEED, Streams
from swarmshift.sim.scenario import load_scenario
from swarmshift.sim.work import generate_pick_tasks
from swarmshift.sim.world import START_NODE, World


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
        overflow=list(layout.overflow) or None,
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
    kpi = KpiCounters({p.id: frozenset(p.licences) for p in people})
    world = World(env, layout, assumptions, streams, writer, kpi, policy, tasks)
    movers = {
        p.id: Mover(
            env,
            layout,
            world.lanes,
            Track(writer, p.id),
            speed_mps=assumptions.picker_speed_mps,
            start_node=START_NODE,
            on_wait=world.on_wait,
        )
        for p in people
    }

    env.process(arrivals(world, tasks))
    env.process(exports(world, tasks, shift_s))
    for person in people:
        env.process(worker(world, person, movers[person.id]))
    env.process(kpi_ticks(world))
    env.run(until=shift_s)

    for person in people:
        mover = movers[person.id]
        if person.id in world.open_assignment:
            mover.track.wait(
                mover.node, "assignment", world.open_assignment.pop(person.id), shift_s
            )
        mover.close(shift_s)

    created = sum(1 for t in tasks if t.created_s < shift_s)
    summary = kpi.summary(shift_s, tasks_created=created, tasks_unfinished=0)
    summary = summary.model_copy(update={"tasks_unfinished": created - summary.tasks_done})
    return RunResult(log=writer.finish(summary))
