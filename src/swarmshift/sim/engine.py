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
from pydantic import BaseModel, ConfigDict, Field, model_validator

from swarmshift.assumptions import load_assumptions
from swarmshift.demand.imports import Imported, read_locations, read_orders
from swarmshift.demand.orders import generate_orders
from swarmshift.demand.profile import load_profile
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
from swarmshift.ml.anomaly import ScanBook
from swarmshift.ml.flow import FlowTally
from swarmshift.ml.forecast import ArrivalBook
from swarmshift.ml.samples import Samples
from swarmshift.ml.store import MODEL_NAMES, ModelSet, file_label, load_models
from swarmshift.observe.state import PersonView
from swarmshift.policies.base import PolicyContext, get_policy, policy_params
from swarmshift.policies.estimate import Estimator
from swarmshift.sim.flows import (
    arrivals,
    breakdowns,
    departures,
    exports,
    inbound,
    kpi_ticks,
)
from swarmshift.sim.motion import Mover
from swarmshift.sim.outbound import Outbound
from swarmshift.sim.overrides import as_strings, overrides, resolve, run_overrides
from swarmshift.sim.people import absent_people, break_starts, worker
from swarmshift.sim.records import Records
from swarmshift.sim.rng import (
    MAX_FAULT_PCT,
    MAX_ORDERS_PCT,
    MAX_SCALE_PCT,
    MAX_SEED,
    MIN_ORDERS_PCT,
    MIN_SCALE_PCT,
    MIN_SEED,
    Streams,
)
from swarmshift.sim.scenario import Override, PersonSpec, load_scenario, scenario_sources
from swarmshift.sim.scenario import fleet as fleet_of
from swarmshift.sim.staffing import scale_staff, scale_task_times
from swarmshift.sim.stock import Stock, Storage
from swarmshift.sim.vehicles import Vehicle, VehiclePool
from swarmshift.sim.work import assign_routes, draw_units, generate_pick_tasks, sweep_lists
from swarmshift.sim.world import START_NODE, World


class RunSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    scenario: Path
    policy: str = "fifo"
    seed: int = Field(default=0, ge=MIN_SEED, le=MAX_SEED)
    orders_pct: int = Field(default=100, ge=MIN_ORDERS_PCT, le=MAX_ORDERS_PCT)
    policy_params: dict[str, float] = Field(default_factory=dict)  # overrides of the defaults
    overrides: tuple[Override, ...] = ()  # supervisor overrides, after the scenario's own
    absent_pct: int | None = Field(default=None, ge=0, le=MAX_FAULT_PCT)  # else the scenario's
    scans_missing_pct: int | None = Field(default=None, ge=0, le=MAX_FAULT_PCT)
    orders_csv: Path | None = None  # a WMS export of order lines, in place of generated orders
    locations_csv: Path | None = None  # its location master, mapping its codes to faces
    # The sensitivity check's knobs: task times, and each cohort of people, as a percentage
    # of the scenario's (None: as the scenario has them).
    task_time_pct: int | None = Field(default=None, ge=MIN_SCALE_PCT, le=MAX_SCALE_PCT)
    staff_pct: int | None = Field(default=None, ge=MIN_SCALE_PCT, le=MAX_SCALE_PCT)
    # The trained models to use (spec §5.7), by name; None: the ones `swarmshift keep` kept.
    models: tuple[str, ...] | None = None

    @model_validator(mode="after")
    def _models(self) -> RunSpec:
        if self.models is not None:
            unknown = sorted(set(self.models) - set(MODEL_NAMES))
            if unknown:
                raise ValueError(f"unknown model {', '.join(unknown)}: choose from {MODEL_NAMES}")
            object.__setattr__(self, "models", tuple(sorted(set(self.models))))
        return self

    @model_validator(mode="after")
    def _import(self) -> RunSpec:
        if self.orders_csv is not None and self.orders_pct != 100:
            raise ValueError("an imported orders file can't be scaled: leave the volume at 100%")
        if self.locations_csv is not None and self.orders_csv is None:
            raise ValueError("a location master needs an orders file")
        return self


@dataclass(frozen=True)
class RunResult:
    log: RunLog
    imported: Imported | None = None  # what an orders import kept and left out
    samples: Samples | None = None  # training rows, when the run was asked to collect them


__all__ = ["RunResult", "RunSpec", "file_label", "params_hash", "run"]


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


def run_params(spec: RunSpec, models: ModelSet) -> dict[str, float]:
    """The policy parameters a run asks for: tuned values, then the run's own."""
    return {**(models.tuned or {}), **spec.policy_params}


def params_hash(spec: RunSpec, models: ModelSet | None = None) -> str:
    """Short, stable hash of what determines a run: policy, seed, params, models and the
    input files. `models` defaults to the ones the spec resolves to."""
    if models is None:
        models = load_models(spec.models, spec.policy, load=False)
    scenario = load_scenario(spec.scenario)
    resolved = policy_params(spec.policy, run_params(spec, models))
    key: dict[str, object] = {
        "policy": spec.policy,
        "seed": spec.seed,
        "orders_pct": spec.orders_pct,
    }
    if resolved is not None:  # policies without parameters keep their thin-slice hashes
        key["policy_params"] = resolved
    if models.files:  # runs without models keep their hashes
        key["models"] = models.files
    for name in ("absent_pct", "scans_missing_pct", "task_time_pct", "staff_pct"):  # when set
        if getattr(spec, name) is not None:
            key[name] = getattr(spec, name)
    scripted = resolve(scenario, spec.overrides)
    if scripted:  # runs without overrides keep their hashes
        key["overrides"] = [as_strings(o) for o in scripted]
    digest = hashlib.sha256(json.dumps(key).encode())
    for path in (spec.scenario, scenario.layout, scenario.assumptions):
        digest.update(b"\0" + Path(path).read_bytes())
    for path in scenario_sources(spec.scenario):  # none for a scenario that stands alone
        digest.update(b"\0" + path.read_bytes())
    for path in (spec.orders_csv, spec.locations_csv):  # only when importing
        if path is not None:
            digest.update(b"\0" + Path(path).read_bytes())
    return digest.hexdigest()[:16]


def roster(people: list[PersonSpec], absent: frozenset[str]) -> tuple[PersonView, ...]:
    """The people present at shift start, as the WMS lists them to a policy."""
    return tuple(
        PersonView(id=p.id, licences=frozenset(p.licences), role=p.role, node=START_NODE)
        for p in people
        if p.id not in absent
    )


def _vehicle_pool(world: World, fleet: list[tuple[str, str]]) -> VehiclePool:
    a, layout = world.assumptions, world.layout
    if layout.parking is None:
        raise ValueError(f"vehicles need a parking area, and layout {layout.name} has no docks")
    vehicles = []
    for vid, kind in fleet:
        if kind == "reach_truck":
            speed, aisle_speed, length = a.reach_speed_open_mps, a.reach_speed_aisle_mps, 2
        else:
            speed, aisle_speed, length = a.forklift_speed_mps, a.forklift_speed_mps, 1
        mover = Mover(
            world.env,
            layout,
            world.lanes,
            Track(world.writer, vid),
            speed_mps=speed,
            start_node=layout.parking,
            on_wait=world.on_wait,
            aisle_speed_mps=aisle_speed,
            length_slots=length,
            kind=kind,
        )
        vehicles.append(Vehicle(vid, kind, mover))
        world.kpi.set_vehicle_free(0, vid, True)

    def changed(vid: str, free: bool) -> None:
        world.kpi.set_vehicle_free(world.env.now, vid, free)

    return VehiclePool(
        world.env,
        world.writer,
        vehicles,
        layout.parking,
        on_change=changed,
        report_s=a.breakdown_report_s,
    )


def run(spec: RunSpec, *, models: ModelSet | None = None, collect: bool = False) -> RunResult:
    """Simulate one shift. `models` defaults to the ones the spec resolves to; `collect`
    also returns the models' training rows."""
    if models is None:
        models = load_models(spec.models, spec.policy)
    scenario = load_scenario(spec.scenario)
    layout = load_layout(scenario.layout)
    scripted = run_overrides(scenario, spec.overrides, layout)
    assumptions = load_assumptions(scenario.assumptions)
    if spec.task_time_pct is not None:
        assumptions = scale_task_times(assumptions, spec.task_time_pct)
    streams = Streams(spec.seed)
    estimator = Estimator.from_assumptions(layout, assumptions)
    estimator.model = models.task_times
    staffed = (
        scenario.people if spec.staff_pct is None else scale_staff(scenario.people, spec.staff_pct)
    )
    people = sorted(staffed, key=lambda p: p.id)
    absent_share = scenario.absent if spec.absent_pct is None else spec.absent_pct / 100
    absent = absent_people(people, absent_share, streams.absences)
    present = [p for p in people if p.id not in absent]
    context = PolicyContext(layout, estimator, streams.ties, roster(people, absent))
    policy = get_policy(spec.policy, context, run_params(spec, models))
    imported = None
    if spec.orders_csv is not None:  # the export's quantities are the lines' units
        codes = None
        if spec.locations_csv is not None:
            codes = read_locations(spec.locations_csv, layout)
        imported = read_orders(spec.orders_csv, layout, scenario, codes, assumptions.trolley_lines)
        tasks = imported.tasks
    elif scenario.orders.demand is None:
        tasks = generate_pick_tasks(scenario, layout, streams, orders_pct=spec.orders_pct)
    else:
        profile = load_profile(scenario.orders.demand)
        tasks = generate_orders(
            scenario, layout, streams, profile, assumptions.trolley_lines, spec.orders_pct
        )
    if scenario.replenish is not None and imported is None:
        tasks = draw_units(tasks, *scenario.replenish.line_units, streams.quantities)
    if scenario.outbound is not None:
        trucks = [
            (scenario.at_s(d.orders_until), scenario.at_s(d.depart))
            for d in scenario.outbound.departures
        ]
        tasks = assign_routes(tasks, scenario.outbound.docks, trucks, streams.routes)
    shift_s = scenario.shift.length_s
    fleet = fleet_of(scenario.vehicles)

    writer = LogWriter(
        RunHeader(
            schema_version=SCHEMA_VERSION,
            shift_start=scenario.shift.start,
            shift_ms=shift_s * 1000,
            run=RunSpecInfo(scenario=scenario.name, policy=policy.name, seed=spec.seed),
            params_hash=params_hash(spec, models),
            assumptions=assumptions.model_dump(),
            layout=_log_layout(layout),
            agents=[
                AgentInfo(
                    id=p.id,
                    kind="picker",
                    licences=list(p.licences),
                    group=p.group,
                    start_node=START_NODE,
                    absent=True if p.id in absent else None,
                )
                for p in people
            ]
            + [
                AgentInfo(id=vid, kind=kind, licences=[], group=None, start_node=layout.parking)
                for vid, kind in fleet
            ],
            params=RunParams(
                orders_pct=spec.orders_pct,
                policy=policy.params,
                absent_pct=spec.absent_pct,
                scans_missing_pct=spec.scans_missing_pct,
                overrides=[as_strings(o) for o in scripted] or None,
                orders_file=file_label(spec.orders_csv) if spec.orders_csv else None,
                task_time_pct=spec.task_time_pct,
                staff_pct=spec.staff_pct,
                models=models.names() or None,
                model_files=dict(models.files) or None,
            ),
        )
    )
    env = simpy.Environment()
    kpi = KpiCounters(
        {p.id: frozenset(p.licences) for p in people},
        vehicles=dict(fleet),
        groups={p.id: p.group for p in people},
    )
    world = World(env, layout, assumptions, streams, writer, kpi, policy, tasks)
    world.shift_s = shift_s
    world.estimator = estimator
    if collect:
        world.samples = Samples()
        world.flow = FlowTally(scenario.name, [a.id for a in layout.aisles])
    swarm = policy.name == "swarmshift"  # the forecaster and detector act only under it
    if (models.detector is not None and swarm) or collect:
        world.scan_book = ScanBook(layout)
        world.detector = models.detector if swarm else None
    if (models.forecaster is not None and swarm) or collect:
        if imported is None:
            planned_lph = scenario.orders.lines_per_hour * spec.orders_pct / 100
        else:
            planned_lph = sum(len(t.lines) for t in tasks) / (shift_s / 3600)
        start_min = -scenario.at_s("00:00") / 60  # the shift start, in minutes since midnight
        world.arrivals = ArrivalBook(start_min, planned_lph)
        world.forecaster = models.forecaster if swarm else None
    world.scans_missing = (
        scenario.scans_missing if spec.scans_missing_pct is None else spec.scans_missing_pct / 100
    )
    world.absent = absent
    world.licences = {p.id: frozenset(p.licences) for p in people}
    if scenario.breaks is not None:
        world.break_at = break_starts(people, scenario.breaks, scenario.at_s)
        world.break_s = scenario.breaks.length_min * 60.0
    world.records = Records(layout, assumptions.wrong_location_share, streams.wrong_locations)
    if fleet:
        world.pool = _vehicle_pool(world, fleet)
    if layout.reserve:
        reserve_free = scenario.inbound.reserve_free if scenario.inbound else 0
        world.storage = Storage(layout, reserve_free, estimator.metres)
    if scenario.replenish is not None:
        if world.storage is None:
            raise ValueError(f"replenishment needs bulk reserve, and {layout.name} has none")
        r = scenario.replenish
        world.stock = Stock(
            sorted(layout.faces), r.face_capacity_units, r.replenish_at_units, streams.stock
        )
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
        for p in present
    }

    env.process(arrivals(world, tasks))
    if scenario.inbound is not None:
        env.process(inbound(world, scenario))
    if scenario.breakdowns:
        env.process(breakdowns(world, scenario))
    if scenario.counts is not None and scenario.counts.sweep:
        world.sweep = sweep_lists(layout, assumptions.count_list_locations)
        for _ in range(assumptions.count_sweep_window):
            world.release_count()
    if scenario.outbound is not None:
        world.outbound = Outbound(
            assumptions.outbound_pallet_orders, assumptions.outbound_close_lead_s
        )
        for task in tasks:
            if task.dock is not None and task.due_s is not None and task.created_s < shift_s:
                world.outbound.expect(task.id, task.dock, task.due_s)
        kpi.track_orders()
        env.process(departures(world, scenario))
    env.process(exports(world, tasks, shift_s))
    for person in present:
        env.process(worker(world, person, movers[person.id]))
    env.process(kpi_ticks(world))
    if scripted:
        env.process(overrides(world, scripted, scenario.at_s))
    env.run(until=shift_s)

    if world.pool is not None:
        for vehicle in world.pool.vehicles:
            vehicle.mover.close(shift_s)
    for person in present:
        mover = movers[person.id]
        if person.id in world.open_assignment:
            mover.track.wait(
                mover.node, "assignment", world.open_assignment.pop(person.id), shift_s
            )
        mover.close(shift_s)

    world.finish_forecasts(shift_s)
    if world.flow is not None and world.samples is not None:
        world.flow.finish(shift_s)
        world.samples.flow.append(world.flow)
    created = sum(1 for t in world.tasks.values() if t.created_s < shift_s)
    orders_due = world.outbound.due() if world.outbound else None
    summary = kpi.summary(shift_s, created, tasks_unfinished=0, orders_due=orders_due)
    unfinished = created - summary.tasks_done - len(world.cancelled)
    summary = summary.model_copy(update={"tasks_unfinished": unfinished})
    return RunResult(log=writer.finish(summary), imported=imported, samples=world.samples)
