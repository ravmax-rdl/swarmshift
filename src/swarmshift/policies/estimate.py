"""Standard travel and task times, shared by every policy so none sees better estimates.

Travel follows the open graph (cross-aisles and side corridors); aisle lanes are never
shortcuts. A task's standard time starts at its first aisle's entry: each lane walked end
to end, the open path between aisles and back to the depot, plus the mean pick time per line.
"""

from __future__ import annotations

from swarmshift.floor.layout import Layout
from swarmshift.observe.state import TaskView


class Estimator:
    def __init__(
        self, layout: Layout, speed_mps: float, pick_mean_s: float, depot: str = "depot"
    ) -> None:
        self.layout = layout
        self.speed_mps = speed_mps
        self.pick_mean_s = pick_mean_s
        self.depot = depot
        self._travel: dict[tuple[str, str], float] = {}
        self._task: dict[tuple[tuple[str, ...], int], float] = {}
        self._ends: dict[str, tuple[str, str, float]] = {}

    def _aisle(self, aisle_id: str) -> tuple[str, str, float]:
        """Entry, exit and lane length of an aisle."""
        if aisle_id not in self._ends:
            a = self.layout.aisle(aisle_id)
            length = self.layout.path_length_m([a.entry, *a.slots, a.exit])
            self._ends[aisle_id] = (a.entry, a.exit, length)
        return self._ends[aisle_id]

    def entry(self, aisle_id: str) -> str:
        return self._aisle(aisle_id)[0]

    def travel_s(self, a: str, b: str) -> float:
        key = (a, b)
        if key not in self._travel:
            path = self.layout.shortest_open_path(a, b)
            self._travel[key] = self.layout.path_length_m(path) / self.speed_mps
        return self._travel[key]

    def task_s(self, task: TaskView) -> float:
        key = (task.aisles, task.lines)
        if key not in self._task:
            walk_s, at = 0.0, None
            for aisle_id in task.aisles:
                entry, exit_, length = self._aisle(aisle_id)
                if at is not None:
                    walk_s += self.travel_s(at, entry)
                walk_s += length / self.speed_mps
                at = exit_
            if at is not None:
                walk_s += self.travel_s(at, self.depot)
            self._task[key] = walk_s + task.lines * self.pick_mean_s
        return self._task[key]
