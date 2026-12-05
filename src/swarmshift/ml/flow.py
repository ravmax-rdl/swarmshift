"""The measured flow-density curve (spec §5.7): picks an hour in an aisle against the
people on foot in it. A run's tally times each aisle at each level of true occupancy and
counts the picks made at it; `swarmshift train` pools the FIFO training runs on peak.
"""

from __future__ import annotations

from collections.abc import Iterable


class FlowTally:
    def __init__(self, scenario: str, aisles: Iterable[str]) -> None:
        self.scenario = scenario
        self.aisles = tuple(aisles)
        self.seconds: dict[int, float] = {}  # level -> aisle-seconds at it, every aisle
        self.picks: dict[int, int] = {}  # level -> picks made at it
        self._level = dict.fromkeys(self.aisles, 0)
        self._since = dict.fromkeys(self.aisles, 0.0)

    def _close(self, aisle: str, now_s: float) -> None:
        level = self._level[aisle]
        self.seconds[level] = self.seconds.get(level, 0.0) + now_s - self._since[aisle]
        self._since[aisle] = now_s

    def level(self, aisle: str, people: int, now_s: float) -> None:
        """`aisle` holds `people` on foot from `now_s`."""
        self._close(aisle, now_s)
        self._level[aisle] = people

    def pick(self, aisle: str) -> None:
        level = self._level[aisle]
        self.picks[level] = self.picks.get(level, 0) + 1

    def finish(self, end_s: float) -> None:
        for aisle in self.aisles:
            self._close(aisle, end_s)


MIN_AISLE_HOURS = 1.0  # a level needs this much time on the floor to count


def flow_density(tallies: Iterable[FlowTally], scenario: str) -> dict:
    """Picks an hour per aisle at each level, pooled, and the level where it peaks."""
    seconds: dict[int, float] = {}
    picks: dict[int, int] = {}
    for tally in tallies:
        for level, s in tally.seconds.items():
            seconds[level] = seconds.get(level, 0.0) + s
        for level, n in tally.picks.items():
            picks[level] = picks.get(level, 0) + n
    levels = sorted(lv for lv, s in seconds.items() if s / 3600 >= MIN_AISLE_HOURS)
    hours = [seconds[lv] / 3600 for lv in levels]
    rate = [picks.get(lv, 0) / h for lv, h in zip(levels, hours, strict=True)]
    best = max(range(len(levels)), key=lambda i: (rate[i], -levels[i])) if levels else None
    return {
        "scenario": scenario,
        "levels": levels,
        "aisle_hours": hours,
        "picks_per_hour": rate,
        "k_measured": levels[best] if best is not None else None,
    }
