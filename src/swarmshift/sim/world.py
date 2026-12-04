"""The shared state of one run: the clock, the floor, the log, and what the system can see.

Processes (people, arrivals, exports, KPI ticks) all work on one `World`. It keeps the true
state the simulation needs (who is free, which tasks are assigned, aisle occupancy) and
builds the `ObservedState` snapshot that is all a policy ever sees.
"""

from __future__ import annotations

import math
from collections.abc import Iterator

import simpy

from swarmshift.assumptions import Assumptions
from swarmshift.floor.layout import Layout
from swarmshift.kpi.counters import KpiCounters
from swarmshift.log.models import (
    GateEvent,
    GateState,
    TaskCancelledEvent,
    TaskCreatedEvent,
    TaskVisibleEvent,
    WaitReason,
)
from swarmshift.log.writer import LogWriter, to_ms
from swarmshift.observe.state import TASK_VEHICLE, ObservedState, PersonView, TaskView
from swarmshift.policies.base import Policy
from swarmshift.sim.motion import Lanes
from swarmshift.sim.outbound import Outbound
from swarmshift.sim.rng import Streams
from swarmshift.sim.stock import Stock, Storage
from swarmshift.sim.vehicles import VehiclePool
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
        self.stops_by_aisle: dict[str, dict[str, list[PickLine]]] = {
            t.id: dict(group_by_aisle(s_shape_order(t.lines, layout))) for t in tasks
        }
        self.aisle_order = {tid: tuple(groups) for tid, groups in self.stops_by_aisle.items()}

        self.occupancy = {a.id: 0 for a in layout.aisles}  # observed: checked-in people
        self.inside: dict[str, set[str]] = {a.id: set() for a in layout.aisles}  # true
        self.seen: dict[str, set[str]] = {a.id: set() for a in layout.aisles}  # by scans
        self.trucks = {a.id: 0 for a in layout.aisles}  # trucks at the entry or inside
        self.backout = {a.id: 0 for a in layout.aisles}  # people backing out
        self.gate_state: dict[str, GateState] = {}
        self._floor_changed = env.event()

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
        """An export tick makes a task visible."""
        self.views[task.id] = self.view_of(task, tick_s)
        self._waiting = None
        self.writer.emit(TaskVisibleEvent(t=to_ms(tick_s), task=task.id))

    def view_of(self, task: Task, tick_s: float) -> TaskView:
        """What the WMS shows of a task."""
        common = {
            "id": task.id,
            "cls": task.cls,
            "created_ms": to_ms(task.created_s),
            "visible_ms": to_ms(tick_s),
            "vehicle": TASK_VEHICLE.get(task.cls),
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
                **common, first_aisle=task.aisle, aisles=(task.aisle,), lines=len(task.faces)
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
        face = self.layout.faces[sku]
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
        if isinstance(self.tasks[task_id], CountTask):
            self.release_count()  # the sweep keeps its window of lists waiting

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
        check-in to check-out; the system sees them by the scans that arrive, which in this
        model is every one, so the observed occupants are the true ones."""
        if delta > 0:
            self.inside[aisle_id].add(who)
        else:
            self.inside[aisle_id].discard(who)
        self._scan(aisle_id, who, delta)
        self.occupancy[aisle_id] = len(self.seen[aisle_id])
        self.refresh_gate(aisle_id)

    def _scan(self, aisle_id: str, who: str, delta: int) -> None:
        if delta > 0:
            self.seen[aisle_id].add(who)
        else:
            self.seen[aisle_id].discard(who)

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
