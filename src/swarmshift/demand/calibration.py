"""Volume calibration (spec §5.3): how busy FIFO pickers are, and the peak month's factor.

A picker is busy from each assignment until that task is done or cancelled, or until the
shift ends if they still hold it. They are present for the shift less their break. The
share pools every listed person who was present: total busy over total present.

The peak factor is the busiest month's container handling over the mean month, from 12
consecutive months of the CBSL Monthly Economic Indicators' port table.
"""

from __future__ import annotations

from collections.abc import Collection
from pathlib import Path

import yaml

from swarmshift.log.models import RunLog


def busy_share(log: RunLog, people: Collection[str]) -> float:
    shift = log.header.shift_ms
    present = {a.id for a in log.header.agents if a.id in people and not a.absent}
    if not present:
        raise ValueError("no one present among the people to measure")
    held: dict[str, tuple[str, int]] = {}  # task -> (person, assigned at)
    busy = 0
    rest = 0

    def end(task: str, t: int) -> None:
        nonlocal busy
        person, since = held.pop(task)
        busy += t - since

    for e in log.events:
        if e.type == "assign" and e.agent in present:
            if e.task in held:
                end(e.task, e.t)
            held[e.task] = (e.agent, e.t)
        elif e.type in ("task_done", "task_cancelled") and e.task in held:
            end(e.task, e.t)
        elif e.type == "wait" and e.reason == "break" and e.agent in present:
            rest += e.t1 - e.t
    for task in list(held):
        end(task, shift)
    return busy / (len(present) * shift - rest)


def peak_factor(path: Path) -> float:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    months = sorted((str(m["month"]), float(m["teu"])) for m in raw["months"])
    years_months = [(int(m[:4]), int(m[5:7])) for m, _ in months]
    index = [y * 12 + m for y, m in years_months]
    if len(index) != 12 or index != list(range(index[0], index[0] + 12)):
        raise ValueError(f"{Path(path).name}: the peak factor needs 12 consecutive months")
    teu = [v for _, v in months]
    return max(teu) / (sum(teu) / len(teu))
