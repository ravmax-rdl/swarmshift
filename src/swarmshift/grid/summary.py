"""summary.json: a grid's runs, their stats over seeds, and each policy against FIFO.

It is the viewer's second contract, after the log: `swarmshift log schema --summary` writes
its JSON Schema, and the KPI board (§5.10) reads it. The same runs give the same bytes:
rows are sorted, numbers rounded to 4 decimals, and nothing records when or how fast it ran.
"""

from __future__ import annotations

import json
import statistics
from collections.abc import Iterable
from typing import Literal

from pydantic import BaseModel, ConfigDict

from swarmshift.grid.metrics import METRICS

SUMMARY_VERSION = "1.0.0"
LABEL = "In simulation, synthetic data: not a measured saving on a real floor."
BASELINE = "fifo"
# Each policy against FIFO in the same scenario and variant, on the KPIs and the figures a
# manager would ask after: pace and overtime.
COMPARED = (
    "idle_min",
    "blocked_min",
    "on_time_share",
    "wrong_location_picks",
    "lines_per_hour",
    "overtime_h",
)
# The proposal's targets (§5.6): Swarmshift against FIFO on the peak day.
TARGET_CELL = ("main", "peak", "base", "swarmshift")
TARGETS = {
    "idle_min": -0.20,
    "blocked_min": -0.30,
    "on_time_share": 5.0,  # percentage points
    "wrong_location_picks": -0.50,
}


class _Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, json_schema_serialization_defaults_required=True
    )


class MetricInfo(_Model):
    label: str
    unit: str
    better: Literal["lower", "higher"] | None  # null: reported, not a goal
    points: bool  # compared in percentage points


class Stats(_Model):
    mean: float
    sd: float | None  # sample standard deviation; null with one seed
    min: float
    max: float
    n: int  # seeds that measured it


class RunRow(_Model):
    id: str
    suite: str
    scenario: str
    variant: str  # "base", a sensitivity setting ("task_times_80") or an ablation ("untuned")
    policy: str
    seed: int
    params_hash: str
    metrics: dict[str, float | None]


class Cell(_Model):
    suite: str
    scenario: str
    variant: str
    policy: str
    seeds: list[int]
    stats: dict[str, Stats | None]  # null where no seed measured it


class Comparison(_Model):
    suite: str
    scenario: str
    variant: str
    policy: str
    metric: str
    fifo_mean: float
    policy_mean: float
    # Relative: (policy - FIFO) / FIFO, null when FIFO's mean is 0. Points: the difference
    # in percentage points.
    change: float | None
    unit: Literal["relative", "points"]
    better_seeds: int  # seeds where the policy beat FIFO's run with the same seed
    seeds: int  # seeds both measured


class Target(_Model):
    metric: str
    label: str
    goal: float  # relative change, or points for on-time
    unit: Literal["relative", "points"]
    change: float | None
    met: bool | None  # null when there is no change to judge
    better_seeds: int
    seeds: int


class GridSummary(_Model):
    version: str
    label: str
    suite: str
    command: str  # the command that reproduces it
    metrics: dict[str, MetricInfo]  # what each figure is, in report order
    runs: list[RunRow]
    cells: list[Cell]
    comparisons: list[Comparison]
    targets: list[Target]


def _r(x: float) -> float:
    return round(x, 4) + 0.0  # + 0.0 turns -0.0 into 0.0


def _stats(values: list[float]) -> Stats | None:
    if not values:
        return None
    sd = _r(statistics.stdev(values)) if len(values) > 1 else None
    return Stats(
        mean=_r(statistics.fmean(values)), sd=sd, min=min(values), max=max(values), n=len(values)
    )


def _key(r: RunRow | Cell) -> tuple[str, str, str, str]:
    return (r.suite, r.scenario, r.variant, r.policy)


def _compare(fifo: list[RunRow], other: list[RunRow], metric: str) -> Comparison | None:
    def by_seed(rows: list[RunRow]) -> dict[int, float]:
        return {r.seed: v for r in rows if (v := r.metrics.get(metric)) is not None}

    f, p = by_seed(fifo), by_seed(other)
    if not f or not p:
        return None
    f_mean, p_mean = _r(statistics.fmean(f.values())), _r(statistics.fmean(p.values()))
    spec = METRICS[metric]
    if spec.points:
        unit, change = "points", _r((p_mean - f_mean) * 100)
    else:
        unit, change = "relative", (_r((p_mean - f_mean) / f_mean) if f_mean else None)
    both = sorted(f.keys() & p.keys())
    lower = spec.better == "lower"
    better = sum(1 for s in both if (p[s] < f[s] if lower else p[s] > f[s]))
    head = other[0]
    return Comparison(
        suite=head.suite,
        scenario=head.scenario,
        variant=head.variant,
        policy=head.policy,
        metric=metric,
        fifo_mean=f_mean,
        policy_mean=p_mean,
        change=change,
        unit=unit,
        better_seeds=better,
        seeds=len(both),
    )


def _targets(comparisons: Iterable[Comparison]) -> list[Target]:
    found = {c.metric: c for c in comparisons if _key(c) == TARGET_CELL}  # type: ignore[arg-type]
    targets = []
    for metric, goal in TARGETS.items():
        c = found.get(metric)
        if c is None:
            continue
        met = None if c.change is None else (c.change <= goal if goal < 0 else c.change >= goal)
        targets.append(
            Target(
                metric=metric,
                label=METRICS[metric].label,
                goal=goal,
                unit=c.unit,
                change=c.change,
                met=met,
                better_seeds=c.better_seeds,
                seeds=c.seeds,
            )
        )
    return targets


def summarize(suite: str, command: str, rows: list[RunRow]) -> GridSummary:
    """Stats for each suite, scenario, variant and policy, and each policy against FIFO."""
    rounded = [
        r.model_copy(
            update={"metrics": {k: None if v is None else _r(v) for k, v in r.metrics.items()}}
        )
        for r in rows
    ]
    rounded.sort(key=lambda r: (*_key(r), r.seed))
    groups: dict[tuple[str, str, str, str], list[RunRow]] = {}
    for r in rounded:
        groups.setdefault(_key(r), []).append(r)

    cells = []
    for key, members in groups.items():
        stats = {
            m: _stats([v for r in members if (v := r.metrics.get(m)) is not None]) for m in METRICS
        }
        cells.append(
            Cell(
                suite=key[0],
                scenario=key[1],
                variant=key[2],
                policy=key[3],
                seeds=[r.seed for r in members],
                stats=stats,
            )
        )

    comparisons = []
    for key, members in groups.items():
        # A variant without FIFO of its own (the ablation's) is compared with the base's.
        fifo = groups.get((*key[:3], BASELINE)) or groups.get((*key[:2], "base", BASELINE))
        if key[3] == BASELINE or fifo is None:
            continue
        for metric in COMPARED:
            c = _compare(fifo, members, metric)
            if c is not None:
                comparisons.append(c)

    return GridSummary(
        version=SUMMARY_VERSION,
        label=LABEL,
        suite=suite,
        command=command,
        metrics={
            k: MetricInfo(label=m.label, unit=m.unit, better=m.better, points=m.points)
            for k, m in METRICS.items()
        },
        runs=rounded,
        cells=cells,
        comparisons=comparisons,
        targets=_targets(comparisons),
    )


def dump_summary(summary: GridSummary) -> str:
    return json.dumps(summary.model_dump(mode="json"), indent=1) + "\n"
