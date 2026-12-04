"""The shared state of one run: the clock, the floor, the log, and what the system can see.

Processes (people, arrivals, exports, KPI ticks) all work on one `World`. It keeps the true
state the simulation needs (who is free, which tasks are assigned, aisle occupancy) and
builds the `ObservedState` snapshot that is all a policy ever sees.
"""

from __future__ import annotations

import math

import simpy

from swarmshift.assumptions import Assumptions
from swarmshift.floor.layout import Layout
from swarmshift.kpi.counters import KpiCounters
from swarmshift.log.models import GateEvent, GateState, TaskVisibleEvent, WaitReason
from swarmshift.log.writer import LogWriter, to_ms
from swarmshift.observe.state import ObservedState, PersonView, TaskView
from swarmshift.policies.base import Policy
from swarmshift.sim.motion import Lanes
from swarmshift.sim.rng import Streams
from swarmshift.sim.vehicles import VehiclePool
from swarmshift.sim.work import PickLine, PickTask, group_by_aisle, s_shape_order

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

        self.tasks: dict[str, PickTask] = {t.id: t for t in tasks}
        self.stops_by_aisle: dict[str, dict[str, list[PickLine]]] = {
            t.id: dict(group_by_aisle(s_shape_order(t.lines, layout))) for t in tasks
        }
        self.aisle_order = {tid: tuple(groups) for tid, groups in self.stops_by_aisle.items()}

        self.occupancy = {a.id: 0 for a in layout.aisles}  # check-ins minus check-outs, per aisle
        self.gate_state: dict[str, GateState] = {}
        self._floor_changed = env.event()

        self.views: dict[str, TaskView] = {}  # what the WMS shows of each visible task
        self.assigned: set[str] = set()
        self._waiting: tuple[TaskView, ...] | None = None

        self.waiters: dict[
            str, simpy.Event
        ] = {}  # people waiting for work, each on their own event
        self.free_since: dict[str, float] = {}
        self.free_people: dict[str, PersonView] = {}
        self.open_assignment: dict[str, float] = {}
        self.pool: VehiclePool | None = None  # set when the scenario has vehicles

    # --- time and KPIs -------------------------------------------------------------------

    def now_ms(self) -> int:
        return to_ms(self.env.now)

    def on_wait(self, reason: WaitReason, ms: int) -> None:
        if reason in BLOCKED_REASONS:
            self.kpi.add_blocked(ms)

    # --- what the system can see ---------------------------------------------------------

    def show(self, task: PickTask, tick_s: float) -> None:
        """An export tick makes a task visible."""
        order = self.aisle_order[task.id]
        self.views[task.id] = TaskView(
            id=task.id,
            cls=task.cls,
            created_ms=to_ms(task.created_s),
            visible_ms=to_ms(tick_s),
            first_aisle=order[0],
            aisles=order,
            lines=len(task.lines),
        )
        self._waiting = None
        self.writer.emit(TaskVisibleEvent(t=to_ms(tick_s), task=task.id))

    def mark_assigned(self, task_id: str) -> None:
        self.assigned.add(task_id)
        self._waiting = None

    def observed_state(self) -> ObservedState:
        if self._waiting is None:  # rebuilt only after a task becomes visible or is assigned
            self._waiting = tuple(
                sorted(
                    (self.views[tid] for tid in self.views if tid not in self.assigned),
                    key=lambda tv: (tv.created_ms, tv.id),
                )
            )
        free = tuple(self.free_people[pid] for pid in sorted(self.free_people))
        return ObservedState(
            now_ms=self.now_ms(), waiting=self._waiting, free=free, occupancy=dict(self.occupancy)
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

    def check(self, aisle_id: str, delta: int) -> None:
        """A check-in (+1) or check-out (-1) scan. Every scan arrives in this model, so the
        observed occupancy is the true one. Logs the aisle's gate if the policy's view of it
        changed, and wakes anyone held at a gate."""
        self.occupancy[aisle_id] += delta
        state = self.policy.gate(self.observed_state(), aisle_id)
        if state is not None and state != self.gate_state.get(aisle_id, "open"):
            self.gate_state[aisle_id] = state
            self.writer.emit(GateEvent(t=self.now_ms(), aisle=aisle_id, state=state))
        fired, self._floor_changed = self._floor_changed, self.env.event()
        fired.succeed()
