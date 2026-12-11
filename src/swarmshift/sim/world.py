"""The shared state of one run: the clock, the floor, the log, and what the system can see.

Processes (people, arrivals, exports, KPI ticks) all work on one `World`. It keeps the true
state the simulation needs (who is free, which tasks are assigned, aisle occupancy) and
builds the `ObservedState` snapshot that is all a policy ever sees.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import replace

import numpy as np
import simpy

from swarmshift.assumptions import Assumptions
from swarmshift.demand.orders import velocity_order
from swarmshift.floor.layout import Face, Layout
from swarmshift.kpi.counters import KpiCounters
from swarmshift.log.models import (
    FlagEvent,
    ForecastEvent,
    GateEvent,
    GateState,
    ScanEvent,
    TaskCancelledEvent,
    TaskCreatedEvent,
    TaskVisibleEvent,
    WaitReason,
)
from swarmshift.log.writer import LogWriter, to_ms
from swarmshift.ml.anomaly import Scan, ScanBook, ScanRow, rule_fires
from swarmshift.ml.flow import FlowTally
from swarmshift.ml.forecast import FORECAST_CLASSES, HORIZON_S, ArrivalBook, ForecastRow
from swarmshift.ml.samples import Samples
from swarmshift.ml.task_times import MAX_OCCUPANCY, TaskRow, task_features
from swarmshift.observe.state import TASK_VEHICLE, ObservedState, PersonView, TaskView
from swarmshift.policies.base import Policy
from swarmshift.sim.motion import Lanes
from swarmshift.sim.outbound import Outbound
from swarmshift.sim.records import Records
from swarmshift.sim.rng import Streams
from swarmshift.sim.stock import Stock, Storage
from swarmshift.sim.vehicles import VehiclePool
from swarmshift.sim.weights import is_heavy, unit_weights
from swarmshift.sim.work import (
    CountTask,
    LoadTask,
    PickLine,
    PickTask,
    PutawayTask,
    ReplenishTask,
    Task,
    UnloadTask,
    group_by_aisle,
    s_shape_order,
)

START_NODE = "depot"
BLOCKED_REASONS: frozenset[WaitReason] = frozenset({"slot", "entry", "truck", "gate"})
SEEN_INSIDE = frozenset({"check_in", "pick", "count"})  # scans that place a person in an aisle
SKU_SCANS = frozenset({"pick", "count"})  # the scans that can arrive twice
DUPLICATE_DELAY_MS = 1000


class World:
    def __init__(
        self,
        env: simpy.Environment,
        layout: Layout,
        assumptions: Assumptions,
        streams: Streams,
        writer: LogWriter,
        kpi: KpiCounters,
        policy: Policy,
        tasks: list[PickTask],
    ) -> None:
        self.env = env
        self.layout = layout
        self.assumptions = assumptions
        self.streams = streams
        self.writer = writer
        self.kpi = kpi
        self.policy = policy
        self.lanes = Lanes(env, layout)
        self.pick_sigma = assumptions.pick_time_sigma
        self.pick_mu = math.log(assumptions.pick_time_mean_s) - self.pick_sigma**2 / 2

        self.tasks: dict[str, Task] = {t.id: t for t in tasks}
        self._new: list[Task] = []  # created during the run, not yet visible
        self._ids: dict[str, int] = {}
        self.cancelled: set[str] = set()  # tasks that could not be done, each logged
        self.outbound: Outbound | None = None  # set when the scenario has outbound trucks
        self.sweep: Iterator[tuple[str, tuple[str, ...]]] | None = None  # the count sweep
        self.records = Records(layout)  # the engine draws the wrong ones
        # A pick list's route, by the records in force when it becomes visible.
        self.stops_by_aisle: dict[str, dict[str, list[PickLine]]] = {}
        self.aisle_order: dict[str, tuple[str, ...]] = {}

        self.occupancy = {a.id: 0 for a in layout.aisles}  # observed: people seen inside
        self.inside: dict[str, set[str]] = {a.id: set() for a in layout.aisles}  # true
        self.seen: dict[str, set[str]] = {a.id: set() for a in layout.aisles}  # by scans
        self.seen_at: dict[str, str | None] = {}  # the aisle each person's last seen scan put them
        self.scans_missing = 0.0  # share of scans the system never receives
        self.absent: frozenset[str] = frozenset()  # people absent all shift
        self.break_at: dict[str, float] = {}  # when each person's break is due
        self.break_s = 0.0
        self.licences: dict[str, frozenset[str]] = {}  # each person's licences
        self.done: set[str] = set()  # tasks finished
        self.assignee: dict[str, str] = {}  # task -> the person it went to
        self.held: dict[str, list[str]] = {}  # person -> tasks a supervisor gave them, in order
        self.sent: dict[str, str] = {}  # driver -> where a supervisor sent them
        self.shift_s: float | None = None  # the shift's length, set by the engine
        self.unit_kg = unit_weights(
            layout.faces, assumptions.sku_unit_kg, assumptions.sku_unit_kg_shares
        )
        self.heavy_run: dict[str, int] = {}  # person -> heavy tasks since a light one or a break
        self.trucks = {a.id: 0 for a in layout.aisles}  # trucks at the entry or inside
        self.backout = {a.id: 0 for a in layout.aisles}  # people backing out
        self.gate_state: dict[str, GateState] = {}
        self._floor_changed = env.event()

        # The models (spec §5.7), set by the engine when a run uses or collects for them.
        self.arrivals: ArrivalBook | None = None  # what the forecaster reads
        self.forecaster = None
        self.forecast: dict[str, float] = {}  # the last tick's forecast, per class
        self.aisle_share: dict[str, float] = {}
        self._forecasts: list[tuple[float, dict[str, float], dict[str, float]]] = []
        self._forecast_rows: list[tuple[float, object, dict[str, float]]] = []
        self.samples: Samples | None = None  # training rows, when the run collects them
        self.flow: FlowTally | None = None  # picks against people in each aisle, collected
        self.scan_book: ScanBook | None = None  # what the anomaly detector reads
        self.detector = None
        self._arrived: list[Scan] = []  # SKU scans that arrived, not yet scored
        self.hints: dict[str, str] = {}  # flagged SKU -> the face it was last scanned at
        self.flagged_counts: set[str] = set()  # count tasks a flag queued
        self._count_of: dict[str, str] = {}  # face -> the flagged count queued for it
        self._face = {f.id: f for f in layout.faces.values()}
        self.estimator = None  # the run's estimator, for the task-time rows
        self._started: dict[str, tuple[float, str, int]] = {}  # task -> (t, node, occupancy)
        rank = velocity_order(layout)
        self._rank = {sku: i / max(1, len(rank) - 1) for i, sku in enumerate(rank)}

        self.views: dict[str, TaskView] = {}  # what the WMS shows of each visible task
        self.assigned: set[str] = set()
        self._waiting: tuple[TaskView, ...] | None = None

        self.waiters: dict[str, simpy.Event] = {}  # people waiting for work, one event each
        self.free_since: dict[str, float] = {}
        self.free_people: dict[str, PersonView] = {}
        self.open_assignment: dict[str, float] = {}
        self.pool: VehiclePool | None = None  # set when the scenario has vehicles
        self.stock: Stock | None = None  # set when the scenario tracks face stock
        self.storage: Storage | None = None  # set when the floor has bulk reserve

    # --- time and KPIs -------------------------------------------------------------------

    def now_ms(self) -> int:
        return to_ms(self.env.now)

    def on_wait(self, reason: WaitReason, ms: int) -> None:
        if reason in BLOCKED_REASONS:
            self.kpi.add_blocked(ms)

    # --- what the system can see ---------------------------------------------------------

    def show(self, task: Task, tick_s: float) -> None:
        """An export tick makes a task visible. A pick list is routed now, by the records
        the WMS prints it with."""
        if isinstance(task, PickTask):
            self.route(task)
        view = self.view_of(task, tick_s)
        self.views[task.id] = view
        self._waiting = None
        self.writer.emit(TaskVisibleEvent(t=to_ms(tick_s), task=task.id))
        if self.arrivals is not None:
            self.arrivals.visible(task.cls, tick_s, view.aisles)

    # --- the forecaster --------------------------------------------------------------------

    def forecast_tick(self, tick_s: float) -> None:
        """At an export tick, after the new tasks show: forecast the next 30 minutes."""
        if self.arrivals is None:
            return
        backlog = sum(
            1
            for tid, v in self.views.items()
            if v.cls == "pick" and tid not in self.done and tid not in self.cancelled
        )
        features = self.arrivals.features(tick_s, backlog)
        baseline = self.arrivals.baseline(tick_s)
        if self.forecaster is not None:
            self.forecast = self.forecaster.predict(features)
            self.aisle_share = self.arrivals.aisle_share()
            self._forecasts.append((tick_s, self.forecast, baseline))
        if self.samples is not None:
            self._forecast_rows.append((tick_s, features, baseline))

    def finish_forecasts(self, end_s: float) -> None:
        """At shift end, when what arrived is known: log each tick's forecast beside it,
        and keep the training rows whose 30 minutes ended within the shift."""
        if self.arrivals is None:
            return
        for t, predicted, baseline in self._forecasts:
            self.writer.emit(
                ForecastEvent(
                    t=to_ms(t),
                    horizon_ms=HORIZON_S * 1000,
                    predicted=predicted,
                    baseline={k: round(v, 3) for k, v in baseline.items()},
                    actual=self.arrivals.actual(t, end_s),
                )
            )
        if self.samples is None:
            return
        for t, features, baseline in self._forecast_rows:
            if t + HORIZON_S > end_s:
                continue
            actual = self.arrivals.actual(t, end_s)
            for row, cls in zip(features, FORECAST_CLASSES, strict=True):
                self.samples.forecast.append(
                    ForecastRow(tuple(float(x) for x in row), actual[cls], baseline[cls])
                )

    def face_for(self, sku: str) -> Face:
        """Where a pick of a SKU is sent now: a flagged SKU to where it was last scanned,
        any other to its face in the records."""
        hint = self.hints.get(sku)
        return self._face[hint] if hint else self.records.recorded(sku)

    def route(self, task: PickTask) -> None:
        lines = []
        for ln in task.lines:
            face = self.face_for(ln.sku)
            lines.append(replace(ln, slot=face.slot, aisle=face.aisle, face=face.id))
        groups = group_by_aisle(s_shape_order(lines, self.layout))
        self.stops_by_aisle[task.id] = dict(groups)
        self.aisle_order[task.id] = tuple(a for a, _ in groups)

    def view_of(self, task: Task, tick_s: float) -> TaskView:
        """What the WMS shows of a task."""
        common = {
            "id": task.id,
            "cls": task.cls,
            "created_ms": to_ms(task.created_s),
            "visible_ms": to_ms(tick_s),
            "vehicle": TASK_VEHICLE.get(task.cls),
            "heavy": self.is_heavy(task),
            "sku_rank": self._sku_rank(task),
        }
        if isinstance(task, PickTask):
            order = self.aisle_order[task.id]
            return TaskView(
                **common,
                first_aisle=order[0],
                aisles=order,
                lines=len(task.lines),
                end=self.layout.staging[task.dock] if task.dock else "",
                due_ms=to_ms(task.due_s) if task.due_s is not None else None,
            )
        if isinstance(task, ReplenishTask):
            face_exit = self.layout.aisle(task.aisle).exit
            if task.source in self.layout.overflow:
                aisles = (task.source.split(".")[0], task.aisle)
                return TaskView(**common, first_aisle=aisles[0], aisles=aisles, end=face_exit)
            return TaskView(
                **common,
                first_aisle=task.aisle,
                aisles=(task.aisle,),
                start=task.source,
                end=face_exit,
            )
        if isinstance(task, UnloadTask):
            return TaskView(**common, first_aisle="", start=task.dock, end=task.staging)
        if isinstance(task, PutawayTask):
            return TaskView(**common, first_aisle="", start=task.staging)
        if isinstance(task, CountTask):
            return TaskView(
                **common,
                first_aisle=task.aisle,
                aisles=(task.aisle,),
                lines=len(task.faces),
                flagged=task.id in self.flagged_counts,
            )
        if isinstance(task, LoadTask):
            return TaskView(
                **common,
                first_aisle="",
                start=task.staging,
                end=task.dock,
                due_ms=to_ms(task.depart_s),
            )
        raise TypeError(f"no view for {type(task).__name__}")

    def _sku_rank(self, task: Task) -> float:
        """The mean velocity rank of a task's SKUs, 0 (fastest) to 1; -1 when it has none."""
        if isinstance(task, PickTask):
            skus = [ln.sku for ln in task.lines]
        elif isinstance(task, CountTask):
            skus = list(task.faces)
        else:
            skus = [s for s in (getattr(task, "sku", None),) if s]
        ranks = [self._rank[s] for s in skus if s in self._rank]
        return round(sum(ranks) / len(ranks), 4) if ranks else -1.0

    # --- task-time rows --------------------------------------------------------------------

    def task_started(self, task_id: str, node: str) -> None:
        """A task was assigned to someone at `node`: note what the model would have seen."""
        if self.samples is None:
            return
        view = self.views[task_id]
        occupancy = min(self.occupancy.get(view.first_aisle, 0), MAX_OCCUPANCY)
        self._started[task_id] = (self.env.now, node, occupancy)

    def task_finished(self, task_id: str) -> None:
        if self.samples is None or task_id not in self._started:
            return
        t, node, occupancy = self._started.pop(task_id)
        view, est = self.views[task_id], self.estimator
        standard = est.to_start_s(node, view) + est.standard_s(view)
        features = tuple(task_features(view, est, occupancy))
        self.samples.tasks.append(TaskRow(features, standard, self.env.now - t))

    def due_new(self, tick_s: float) -> list[Task]:
        """Tasks created during the run up to an export tick, now leaving the queue."""
        due = [t for t in self._new if t.created_s <= tick_s]
        self._new = [t for t in self._new if t.created_s > tick_s]
        return due

    # --- work created during the run -----------------------------------------------------

    def next_id(self, prefix: str) -> str:
        self._ids[prefix] = self._ids.get(prefix, 0) + 1
        return f"{prefix}{self._ids[prefix]:04d}"

    def add_task(self, task: Task, **created: object) -> None:
        """A task created during the run: logged now, visible at the next export tick."""
        self.tasks[task.id] = task
        self._new.append(task)
        if isinstance(task, PickTask):
            lines = len(task.lines)
        else:
            lines = len(task.faces) if isinstance(task, CountTask) else 0
        self.writer.emit(
            TaskCreatedEvent(t=self.now_ms(), task=task.id, cls=task.cls, lines=lines, **created)
        )
        self.kpi.task_waiting(self.env.now, task.cls, +1)

    def cancel(self, task_id: str, reason: str, *, waiting: bool) -> None:
        """Give up a task, with its reason. A waiting task leaves the queue unassigned."""
        task = self.tasks[task_id]
        self.cancelled.add(task_id)
        if waiting:
            self.assigned.add(task_id)  # never offered again
            self._new = [t for t in self._new if t.id != task_id]
            self._waiting = None
            self.kpi.task_waiting(self.env.now, task.cls, -1)
        self.writer.emit(TaskCancelledEvent(t=self.now_ms(), task=task_id, reason=reason))

    def stage_order(self, task: PickTask) -> None:
        """A finished pick list reaches its staging lane."""
        if self.outbound is None or task.dock is None or task.due_s is None:
            return
        orders = self.outbound.stage(task.id, task.dock, task.due_s, self.env.now)
        if orders is not None:
            self.add_load(task.dock, task.due_s, orders)

    def add_load(self, dock: str, depart_s: int, orders: tuple[str, ...]) -> None:
        load = LoadTask(
            id=self.next_id("LD"),
            created_s=self.env.now,
            dock=dock,
            staging=self.layout.staging[dock],
            depart_s=depart_s,
            orders=orders,
        )
        self.add_task(load, node=load.staging, due=to_ms(depart_s), dock=dock)

    def raise_replenish(self, sku: str) -> None:
        assert self.storage is not None
        face = self.records.true(sku)  # the driver reads the face label
        source = self.storage.source_for(sku, self.layout.aisle(face.aisle).entry)
        task = ReplenishTask(
            id=self.next_id("RP"),
            created_s=self.env.now,
            sku=sku,
            slot=face.slot,
            aisle=face.aisle,
            source=source,
        )
        self.add_task(task, node=source, sku=sku)

    def mark_assigned(self, task_id: str) -> None:
        self.assigned.add(task_id)
        self._waiting = None
        if isinstance(self.tasks[task_id], CountTask) and task_id not in self.flagged_counts:
            self.release_count()  # the sweep keeps its window of lists waiting

    def is_heavy(self, task: Task) -> bool:
        return is_heavy(task, self.unit_kg, self.assumptions.heavy_list_kg)

    def took(self, person: str, heavy: bool) -> None:
        """A person was given a task: the system counts heavy tasks in a row."""
        self.heavy_run[person] = self.heavy_run.get(person, 0) + 1 if heavy else 0

    def rested(self, person: str) -> None:
        """A break ends the run of heavy tasks."""
        self.heavy_run[person] = 0

    def hold(self, task_id: str, worker: str) -> None:
        """A supervisor gives a waiting task to a worker: it leaves the queue now, and the
        worker takes it as soon as they are free."""
        self.mark_assigned(task_id)
        self.kpi.task_waiting(self.env.now, self.tasks[task_id].cls, -1)
        self.assignee[task_id] = worker
        self.held.setdefault(worker, []).append(task_id)
        waiting = self.waiters.pop(worker, None)
        if waiting is not None:
            waiting.succeed()

    def release_count(self) -> None:
        """Release the sweep's next count list."""
        if self.sweep is None:
            return
        aisle, faces = next(self.sweep)
        task = CountTask(id=self.next_id("CC"), created_s=self.env.now, aisle=aisle, faces=faces)
        self.add_task(task, node=self.layout.aisle(aisle).entry)

    def observed_state(self) -> ObservedState:
        if self._waiting is None:  # rebuilt only after a task becomes visible or is assigned
            self._waiting = tuple(
                sorted(
                    (self.views[tid] for tid in self.views if tid not in self.assigned),
                    key=lambda tv: (tv.created_ms, tv.id),
                )
            )
        free = tuple(self.free_people[pid] for pid in sorted(self.free_people))
        pool, storage = self.pool, self.storage
        return ObservedState(
            now_ms=self.now_ms(),
            waiting=self._waiting,
            free=free,
            occupancy=dict(self.occupancy),
            trucks={a: n for a, n in self.trucks.items() if n},
            backout=frozenset(a for a, n in self.backout.items() if n),
            vehicles_free={k: pool.free_count(k) for k in pool.kinds()} if pool else {},
            free_reserve=storage.free_reserve() if storage else 0,
            free_overflow=storage.free_overflow() if storage else (),
            shift_end_ms=None if self.shift_s is None else to_ms(self.shift_s),
            forecast=self.forecast,
            aisle_share=self.aisle_share,
        )

    # --- people waiting for work ---------------------------------------------------------

    def wake(self) -> None:
        """Ask everyone waiting for work again: at export ticks, when someone becomes free,
        and after every assignment. A batch policy such as Hungarian can save a task for a
        person who is already waiting, and that person must hear about it at once.
        Waiting people are asked in the order they became free, so the longest idle asks first."""
        for pid in sorted(self.waiters, key=lambda p: (self.free_since[p], p)):
            self.waiters.pop(pid).succeed()

    # --- aisles --------------------------------------------------------------------------

    def floor_changed(self) -> simpy.Event:
        """Fires at the next change of aisle occupancy or gates."""
        return self._floor_changed

    def check(self, aisle_id: str, delta: int, who: str) -> None:
        """A person checks in (+1) to an aisle or out (-1). They are truly inside from
        check-in to check-out, and the system sees them by the scans that arrive. The gate
        is refreshed either way, because the driver's check waits on the true state."""
        if delta > 0:
            self.inside[aisle_id].add(who)
        else:
            self.inside[aisle_id].discard(who)
        if self.flow is not None:
            self.flow.level(aisle_id, len(self.inside[aisle_id]), self.env.now)
        kind = "check_in" if delta > 0 else "check_out"
        changed = self._place(who, kind, aisle_id) if self._log_scan(who, kind, aisle_id) else []
        for aisle in sorted({*changed, aisle_id}):
            self.refresh_gate(aisle)

    # --- scans ---------------------------------------------------------------------------

    def scan(
        self,
        agent: str,
        kind: str,
        location: str,
        *,
        aisle: str | None = None,
        task: str | None = None,
        sku: str | None = None,
        qty: int | None = None,
        truth: list[str] | None = None,
        at_ms: int | None = None,
    ) -> bool:
        """A scan, logged whether or not it arrives; True if the system received it.
        A scan that arrives moves the person's seen aisle: a check-in, pick or count scan
        puts them in `aisle`, and any other scan takes them out (spec §5.4)."""
        if self.flow is not None and kind == "pick" and aisle is not None:
            self.flow.pick(aisle)
        arrived = self._log_scan(agent, kind, location, task, sku, qty, truth, at_ms)
        if arrived:
            for changed in self._place(agent, kind, aisle):
                self.refresh_gate(changed)
        return arrived

    def _log_scan(
        self,
        agent: str,
        kind: str,
        location: str,
        task: str | None = None,
        sku: str | None = None,
        qty: int | None = None,
        truth: list[str] | None = None,
        at_ms: int | None = None,
    ) -> bool:
        # Both draws are made every time, so one rate never shifts the other stream.
        lost = bool(self.streams.scans.random() < self.scans_missing)
        twice = kind in SKU_SCANS and bool(
            self.streams.duplicates.random() < self.assumptions.duplicate_scan_share
        )
        t = self.now_ms() if at_ms is None else at_ms
        fields = {"agent": agent, "kind": kind, "location": location, "task": task, "sku": sku}
        self.writer.emit(
            ScanEvent(t=t, missing=lost, qty=qty, truth=list(truth) if truth else None, **fields)
        )
        if twice and not lost:
            copy = [*(truth or []), "duplicate"]
            self.writer.emit(
                ScanEvent(t=t + DUPLICATE_DELAY_MS, missing=False, qty=qty, truth=copy, **fields)
            )
        if self.scan_book is not None and kind in SKU_SCANS and not lost and sku is not None:
            book = None
            if kind == "count" and qty is not None and self.stock is not None:
                book = self.stock.units(sku)  # the units the WMS holds, as it is counted
            recorded = self.records.recorded(sku).id  # the record this scan is checked against
            arrived = Scan(t, agent, kind, location, sku, recorded, qty, book, tuple(truth or ()))
            self._arrived.append(arrived)
            if twice:
                copy_t = (*arrived.truth, "duplicate")
                self._arrived.append(replace(arrived, t=t + DUPLICATE_DELAY_MS, truth=copy_t))
        return not lost

    # --- the anomaly detector --------------------------------------------------------------

    def score_scans(self, tick_s: float) -> None:
        """At an export tick, before new tasks show: score the SKU scans that arrived by
        now, in time order, and act on each flag (spec §5.7)."""
        if self.scan_book is None:
            return
        tick_ms = to_ms(tick_s)
        ready = sorted(
            (s for s in self._arrived if s.t <= tick_ms),
            key=lambda s: (s.t, s.agent, s.kind, s.location, s.sku),
        )
        if not ready:
            return
        self._arrived = [s for s in self._arrived if s.t > tick_ms]
        rows: list[tuple[Scan, list[float], bool]] = []
        for scan in ready:
            rows.append((scan, self.scan_book.features(scan), rule_fires(scan)))
            self.scan_book.arrived(scan)
        if self.samples is not None:
            for scan, features, rule in rows:
                self.samples.scans.append(ScanRow(tuple(features), scan.truth, rule))
        if self.detector is None:
            return
        scores, flags = self.detector.judge(np.array([f for _, f, _ in rows], dtype=float))
        for (scan, _, rule), score, flag in zip(rows, scores, flags, strict=True):
            if scan.sku in self.hints:  # a flagged SKU's hint follows its last scan
                self.hints[scan.sku] = scan.location
            model = bool(flag)
            if rule or model:
                self._flag(scan, rule, model, float(score), tick_s)

    def _flag(self, scan: Scan, rule: bool, model: bool, score: float, tick_s: float) -> None:
        """A flagged scan: hint the SKU's picks to where it was scanned, if its record says
        otherwise, and queue one count of the face, unless one is queued for it already or
        a count has fixed the record since the scan.

        The SKU the records place at the scanned face can't be there too, and the likeliest
        place for it is the face the flagged SKU should have been at: wrong records are
        most often two SKUs swapped. So that SKU is hinted there, unless it has a hint of
        its own (spec §5.5)."""
        now = self.records.recorded(scan.sku).id
        hint = scan.location if scan.location != now else None
        if hint is not None:
            self.hints[scan.sku] = hint
            displaced = self.records.recorded_at(scan.location)
            if displaced is not None and displaced != scan.sku and displaced not in self.hints:
                self.hints[displaced] = now
        fixed = scan.recorded != scan.location and now == scan.location
        count = None
        queued = self._count_of.get(scan.location)
        pending = queued is not None and queued not in self.done and queued not in self.cancelled
        if not fixed and not pending and scan.location in self._face:
            count = self.next_id("CC")
            task = CountTask(
                id=count,
                created_s=tick_s,
                aisle=scan.aisle,
                faces=(self._face[scan.location].sku,),
            )
            self.flagged_counts.add(count)
            self._count_of[scan.location] = count
            self.add_task(task, node=self.layout.aisle(scan.aisle).entry)
        self.writer.emit(
            FlagEvent(
                t=to_ms(tick_s),
                scan_t=scan.t,
                agent=scan.agent,
                kind=scan.kind,
                location=scan.location,
                sku=scan.sku,
                rule=rule,
                model=model,
                score=round(score, 4),
                hint=hint,
                count=count,
            )
        )

    def _place(self, who: str, kind: str, aisle: str | None) -> list[str]:
        """Move a person's seen aisle after a scan that arrived; the aisles that changed."""
        now = aisle if kind in SEEN_INSIDE else None
        before = self.seen_at.get(who)
        if now == before:
            return []
        self.seen_at[who] = now
        changed = []
        if before is not None:
            self.seen[before].discard(who)
            self.occupancy[before] = len(self.seen[before])
            changed.append(before)
        if now is not None:
            self.seen[now].add(who)
            self.occupancy[now] = len(self.seen[now])
            changed.append(now)
        return changed

    def report_empty(self, aisle_id: str) -> list[str]:
        """A driver looked down an aisle the data says is occupied and saw no one there. The
        system takes those people out of it, as their lost check-outs would have."""
        stale = sorted(self.seen[aisle_id])
        for who in stale:
            self._place(who, "check_out", None)
        self.refresh_gate(aisle_id)
        return stale

    def truck_at(self, aisle_id: str, delta: int) -> None:
        """A truck arrives at an aisle's entry (+1), or leaves the aisle (-1)."""
        self.trucks[aisle_id] += delta
        self.refresh_gate(aisle_id)

    def set_backout(self, aisle_id: str, backing_out: bool) -> None:
        self.backout[aisle_id] += 1 if backing_out else -1
        self.refresh_gate(aisle_id)

    def refresh_gate(self, aisle_id: str) -> None:
        """Something changed on the floor: log the aisle's gate if the policy's view of it
        changed, and wake anyone held at a gate."""
        state = self.policy.gate(self.observed_state(), aisle_id)
        if state is not None and state != self.gate_state.get(aisle_id, "open"):
            self.gate_state[aisle_id] = state
            self.writer.emit(GateEvent(t=self.now_ms(), aisle=aisle_id, state=state))
        fired, self._floor_changed = self._floor_changed, self.env.event()
        fired.succeed()
