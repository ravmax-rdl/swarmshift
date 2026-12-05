"""Standard travel and task times, shared by every policy so none sees better estimates.

Travel follows the open graph (cross-aisles and side corridors); aisle lanes are never
shortcuts. A task's standard time runs from its start (the entry of its first aisle unless
the task names one): each lane walked or driven end to end, the open legs between, the leg
to its end (the depot for work on foot that names none), and the handling: the mean pick
time per line, the count time per location, or the pallet handling of the vehicle.

With the task-time model on (spec §5.7), a task's time is its standard time plus the
model's extra for it at the first aisle's observed occupancy, at least 1 s.
"""

from __future__ import annotations

from swarmshift.assumptions import Assumptions
from swarmshift.floor.layout import Layout
from swarmshift.ml.task_times import MAX_OCCUPANCY, MIN_TASK_S, task_features
from swarmshift.observe.state import TaskView


class Estimator:
    def __init__(
        self,
        layout: Layout,
        speed_mps: float,
        pick_mean_s: float,
        depot: str = "depot",
        *,
        reach_open_mps: float = 2.0,
        reach_aisle_mps: float = 1.0,
        reach_handle_s: float = 40.0,
        forklift_mps: float = 2.5,
        forklift_handle_s: float = 60.0,
        count_s: float = 90.0,
        model=None,
    ) -> None:
        self.layout = layout
        self.speed_mps = speed_mps
        self.pick_mean_s = pick_mean_s
        self.depot = depot
        # vehicle kind -> (open speed, aisle speed, handling per task)
        self._vehicles = {
            "reach_truck": (reach_open_mps, reach_aisle_mps, 2 * reach_handle_s),  # lift, lower
            "forklift": (forklift_mps, forklift_mps, forklift_handle_s),  # one pallet
        }
        self.count_s = count_s
        self._metres: dict[tuple[str, str], float] = {}
        self._task: dict[tuple[object, ...], float] = {}
        self._ends: dict[str, tuple[str, str, float]] = {}
        self.model = model  # the task-time model, or None for standard times
        self._extra: dict[tuple[object, ...], float] = {}

    @classmethod
    def from_assumptions(cls, layout: Layout, a: Assumptions) -> Estimator:
        return cls(
            layout,
            a.picker_speed_mps,
            a.pick_time_mean_s,
            reach_open_mps=a.reach_speed_open_mps,
            reach_aisle_mps=a.reach_speed_aisle_mps,
            reach_handle_s=a.reach_handle_s,
            forklift_mps=a.forklift_speed_mps,
            forklift_handle_s=a.forklift_handle_s,
            count_s=a.count_time_s,
        )

    def _aisle(self, aisle_id: str) -> tuple[str, str, float]:
        """Entry, exit and lane length of an aisle."""
        if aisle_id not in self._ends:
            a = self.layout.aisle(aisle_id)
            length = self.layout.path_length_m([a.entry, *a.slots, a.exit])
            self._ends[aisle_id] = (a.entry, a.exit, length)
        return self._ends[aisle_id]

    def entry(self, aisle_id: str) -> str:
        return self._aisle(aisle_id)[0]

    def start(self, task: TaskView) -> str:
        """Where a task begins: its named start, or the entry of its first aisle."""
        return task.start or self.entry(task.first_aisle)

    def metres(self, a: str, b: str) -> float:
        key = (a, b)
        if key not in self._metres:
            self._metres[key] = self.layout.path_length_m(self.layout.shortest_open_path(a, b))
        return self._metres[key]

    def travel_s(self, a: str, b: str, speed_mps: float | None = None) -> float:
        return self.metres(a, b) / (speed_mps or self.speed_mps)

    def feed_s(self, source: str, face: str) -> float:
        """Driving from an overflow pallet to the face it refills, at reach-truck speed.
        0 when the pallet sits before the face in the same lane, since one pass lifts and
        lowers; otherwise from the source lane's exit to the face lane's entry."""
        a, b = source.split(".")[0], face.split(".")[0]
        if a == b:
            slots = self.layout.aisle(a).slots
            if slots.index(source) <= slots.index(face):
                return 0.0
        return self.travel_s(self._aisle(a)[1], self.entry(b), self._vehicles["reach_truck"][0])

    def speed_for(self, vehicle: str | None) -> float:
        """Open-floor speed of the mover a task needs: its vehicle, or walking."""
        return self.speed_mps if vehicle is None else self._vehicles[vehicle][0]

    def to_start_s(self, node: str, task: TaskView) -> float:
        """Travel from a node to a task's start, at the speed of the mover the task needs."""
        return self.travel_s(node, self.start(task), self.speed_for(task.vehicle))

    def standard_s(self, task: TaskView) -> float:
        key = (task.cls, task.start, task.aisles, task.end, task.lines, task.vehicle)
        if key not in self._task:
            self._task[key] = self._route(task)[0]
        return self._task[key]

    def task_s(self, task: TaskView, occupancy: int = 0) -> float:
        """A task's time from its start: standard, or with the model its standard time plus
        the model's extra at `occupancy`, the people seen at its first aisle."""
        standard = self.standard_s(task)
        if self.model is None:
            return standard
        occupancy = min(occupancy, MAX_OCCUPANCY)
        key = (task.cls, task.start, task.aisles, task.end, task.lines, task.vehicle)
        key += (task.sku_rank, task.heavy, occupancy)
        if key not in self._extra:
            self._extra[key] = self.model.extra_s(task_features(task, self, occupancy))
        return max(MIN_TASK_S, standard + self._extra[key])

    def path_m(self, task: TaskView) -> float:
        """Metres along a task's standard route."""
        return self._route(task)[1]

    def _route(self, task: TaskView) -> tuple[float, float]:
        """Seconds and metres of a task's standard route, the seconds with its handling."""
        if task.vehicle is None:
            open_mps = aisle_mps = self.speed_mps
            per_line = self.count_s if task.cls == "count" else self.pick_mean_s
            handling = task.lines * per_line
            end = task.end or self.depot
        else:
            open_mps, aisle_mps, handling = self._vehicles[task.vehicle]
            end = task.end
        seconds, metres, at = 0.0, 0.0, (task.start or None)
        for aisle_id in task.aisles:
            entry, exit_, length = self._aisle(aisle_id)
            if at is not None:
                seconds += self.travel_s(at, entry, open_mps)
                metres += self.metres(at, entry)
            seconds += length / aisle_mps
            metres += length
            at = exit_
        if at is not None and end:
            seconds += self.travel_s(at, end, open_mps)
            metres += self.metres(at, end)
        return seconds + handling, metres
