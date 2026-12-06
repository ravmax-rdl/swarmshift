"""`swarmshift keep` (spec §5.7): which trained models a run uses by default.

A model is kept when it passed its offline test (`swarmshift train` or `tune` wrote
`passes`) and, in the ablation on the test seeds, Swarmshift with every model beats
Swarmshift with that model off on at least 8 of 10 seeds on one headline KPI while losing
on 8 of 10 on none. Each KPI is pooled over the scenarios seed by seed: minutes and picks
add up, on-time shares average. A tie is neither a win nor a loss.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from swarmshift.grid.suites import ALL_MODELS, WITHOUT
from swarmshift.grid.summary import GridSummary

POLICY = "swarmshift"
WITH = "base"
NEED = 0.8  # the share of seeds a model must win, or must not lose
# Headline KPIs, and whether lower is better.
HEADLINE = {
    "idle_min": True,
    "blocked_min": True,
    "on_time_share": False,
    "wrong_location_picks": True,
}
WORDS = {
    "idle_min": ("less idle time", "more idle time"),
    "blocked_min": ("less blocked time", "more blocked time"),
    "on_time_share": ("more orders on time", "fewer orders on time"),
    "wrong_location_picks": ("fewer wrong-location picks", "more wrong-location picks"),
}


@dataclass(frozen=True)
class Verdict:
    kept: bool
    offline: bool  # passed its offline test
    wins: dict[str, int]  # seeds where Swarmshift with the model did better, by KPI
    losses: dict[str, int]
    seeds: int  # seeds the ablation measured both ways
    reason: str


def _pooled(summary: GridSummary, variant: str) -> dict[int, dict[str, float | None]]:
    """Each seed's headline KPIs over the scenarios, for Swarmshift in one variant."""
    rows = [r for r in summary.runs if r.policy == POLICY and r.variant == variant]
    by_seed: dict[int, list] = {}
    for r in rows:
        by_seed.setdefault(r.seed, []).append(r.metrics)
    pooled = {}
    for seed, runs in by_seed.items():
        kpis: dict[str, float | None] = {}
        for key in HEADLINE:
            values = [m[key] for m in runs if m.get(key) is not None]
            if not values:
                kpis[key] = None
            elif key == "on_time_share":
                kpis[key] = sum(values) / len(values)
            else:
                kpis[key] = sum(values)
        pooled[seed] = kpis
    return pooled


@dataclass(frozen=True)
class Effect:
    """One headline KPI, Swarmshift in one variant against another, pooled seed by seed."""

    change: float | None  # relative, or percentage points for on-time; None if 0 without
    points: bool
    wins: int  # seeds where the first variant did better
    losses: int
    seeds: int  # seeds both variants measured


def effects(summary: GridSummary, without: str, with_: str = WITH) -> dict[str, Effect]:
    """What Swarmshift in `with_` changes against Swarmshift in `without`, by headline KPI:
    the change in the mean over seeds, and on how many seeds it did better or worse."""
    on, off = _pooled(summary, with_), _pooled(summary, without)
    seeds = sorted(set(on) & set(off))
    out = {}
    for key, lower in HEADLINE.items():
        wins = losses = 0
        a_values, b_values = [], []
        for seed in seeds:
            a, b = on[seed][key], off[seed][key]
            if a is None or b is None:
                continue
            a_values.append(a)
            b_values.append(b)
            if a != b:
                if (a < b) == lower:
                    wins += 1
                else:
                    losses += 1
        points = key == "on_time_share"
        change = None
        if a_values:
            a_mean, b_mean = sum(a_values) / len(a_values), sum(b_values) / len(b_values)
            if points:
                change = (a_mean - b_mean) * 100
            elif b_mean:
                change = (a_mean - b_mean) / b_mean
        out[key] = Effect(change, points, wins, losses, len(seeds))
    return out


def _verdict(summary: GridSummary, offline: bool, without: str) -> Verdict:
    found = effects(summary, without)
    wins = {k: e.wins for k, e in found.items()}
    losses = {k: e.losses for k, e in found.items()}
    n = next(iter(found.values())).seeds
    need = math.ceil(NEED * n) if n else 1
    won = [k for k in HEADLINE if wins[k] >= need]
    lost = [k for k in HEADLINE if losses[k] >= need]
    seeds = range(n)
    if not offline:
        reason = "dropped: it failed its offline test"
    elif not seeds:
        reason = "dropped: the ablation did not measure it"
    elif lost:
        reason = f"dropped: {WORDS[lost[0]][1]} on {losses[lost[0]]} of {n} seeds"
    elif not won:
        reason = f"dropped: no headline KPI better on {need} of {n} seeds"
    else:
        reason = "kept: " + ", ".join(f"{WORDS[k][0]} on {wins[k]} of {n} seeds" for k in won)
    kept = offline and bool(seeds) and bool(won) and not lost
    return Verdict(kept, offline, wins, losses, n, reason)


def verdicts(summary: GridSummary, manifest: Mapping) -> dict[str, Verdict]:
    """Each model's verdict from the ablation's summary and the offline tests' results."""
    return {
        name: _verdict(summary, bool(manifest.get(name, {}).get("passes")), WITHOUT[name])
        for name in ALL_MODELS
    }
