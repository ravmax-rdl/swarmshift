"""Staffing and task times scaled for the sensitivity check (spec §5.12).

Task times at p% multiply the assumptions that are times to do a task: the mean pick time,
the reach truck's and forklift's handling, the count time and the search penalty. Both the
floor and the policies' estimator read the scaled values, as a WMS's standard times would
follow a faster or slower floor. Speeds and reporting delays stay.

Staffing at p% scales each cohort of people with the same role and group to
floor(n·p/100 + 0.5), at least 1. The first by id stay. Extra people copy the cohort's
members in id order and take new ids after the highest. Vehicles stay as they are.
"""

from __future__ import annotations

import math
import re

from swarmshift.assumptions import Assumptions
from swarmshift.sim.scenario import PersonSpec

TASK_TIMES = (
    "pick_time_mean_s",
    "reach_handle_s",
    "forklift_handle_s",
    "count_time_s",
    "search_penalty_s",
)


def scale_task_times(assumptions: Assumptions, pct: int) -> Assumptions:
    return assumptions.model_copy(
        update={key: getattr(assumptions, key) * pct / 100 for key in TASK_TIMES}
    )


def _number(person: PersonSpec) -> tuple[int, str]:
    digits = re.sub(r"\D", "", person.id)
    return (int(digits) if digits else 0, person.id)


def scale_staff(people: list[PersonSpec], pct: int) -> list[PersonSpec]:
    if pct == 100 or not people:
        return list(people)
    cohorts: dict[tuple[str, str], list[PersonSpec]] = {}
    for person in sorted(people, key=_number):
        cohorts.setdefault((person.role, person.group), []).append(person)
    next_no = max(_number(p)[0] for p in people) + 1
    kept: set[str] = set()
    extra: list[PersonSpec] = []
    for members in cohorts.values():
        n = max(1, math.floor(len(members) * pct / 100 + 0.5))
        kept |= {p.id for p in members[:n]}
        for k in range(n - len(members)):
            extra.append(members[k % len(members)].model_copy(update={"id": f"W{next_no:02d}"}))
            next_no += 1
    return [p for p in people if p.id in kept] + extra
