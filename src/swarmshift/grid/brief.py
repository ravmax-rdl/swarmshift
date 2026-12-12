"""The brief's two test scenarios (spec §5.3, §5.6): the four fields it asks for.

For each, the brief wants the input, the baseline, the result and the metric "(how it was
measured, with limits)". The input is read from the scenario file, so it says what the
runs were given; the result is Swarmshift's headline KPIs beside FIFO's, from the summary.
"""

from __future__ import annotations

import json
from pathlib import Path, PurePath

from swarmshift.assumptions import load_assumptions
from swarmshift.floor.layout import load_layout
from swarmshift.grid.summary import BASELINE, GridSummary, Stats
from swarmshift.sim.scenario import SCENARIOS, find_scenario, load_scenario

POLICY = "swarmshift"
HEADLINE = ("idle_min", "blocked_min", "on_time_share", "wrong_location_picks")
ROLES = (
    ("pick", "pickers"),
    ("count", "counters"),
    ("reach", "reach-truck drivers"),
    ("forklift", "forklift drivers"),
)
UNITS = {"min": " min", "share": "%"}

BASELINE_TEXT = (
    "FIFO, today's practice (a fixed role per person, the oldest task first), run on the "
    "same scenario and the same seeds."
)
METRIC_TEXT = (
    "The proposal's four KPIs, measured on the true state in simulation, not on what the "
    "WMS saw. Idle while work waits: minutes people and vehicles sat free while work they "
    "could do waited. Blocked: minutes movers wanted to move along their route and could "
    "not, gate holds included. On their truck: the share of the shift's orders loaded "
    "before their truck left. Wrong-location picks: pick visits to a face the SKU is not "
    "at. Each is the mean ± standard deviation over the seeds, with how many seeds "
    "Swarmshift beat FIFO's run on the same seed. Limits: task times and speeds are "
    "assumed, demand is synthetic though shaped on real orders, and it is one 8-hour "
    "shift on a modelled floor, so no figure is a real-world saving."
)


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _seeds(seeds: list[int]) -> str:
    if len(seeds) == 1:
        return f"seed {seeds[0]}"
    if seeds == list(range(seeds[0], seeds[-1] + 1)):
        return f"seeds {seeds[0]} to {seeds[-1]}"
    return "seeds " + ", ".join(map(str, seeds))


def shown(path: PurePath, base: PurePath | None = None) -> str:
    """A path as the report prints it: from the working folder, with forward slashes on every
    system, so the README reads the same on Windows. A file outside it shows its name."""
    base = Path.cwd() if base is None else base
    full = path if path.is_absolute() else base / path
    try:
        return full.relative_to(base).as_posix()
    except ValueError:
        return full.name


def describe_input(name: str, seeds: list[int], scenarios_dir: Path = SCENARIOS) -> str:
    """What a scenario's runs were given, in one paragraph, read from its file."""
    spec = load_scenario(find_scenario(name, scenarios_dir))
    layout = load_layout(spec.layout)
    hours = spec.shift.length_s / 3600
    parts = [
        f"`{spec.name}`: the {len(layout.aisles)}-aisle {layout.name.replace('-', ' ')}, "
        f"{spec.shift.start} for {hours:g} hours"
    ]
    staff = []
    for role, words in ROLES:
        n = sum(1 for p in spec.people if p.role == role)
        if n:
            staff.append(f"{n} {words}")
    parts.append(_and(staff))
    orders = f"{spec.orders.lines_per_hour:g} order lines an hour"
    if spec.orders.demand is not None:
        source = json.loads(Path(spec.orders.demand).read_text(encoding="utf-8"))["source"]
        orders = f"orders shaped on UCI's {source['dataset']} data at {orders}"
    for surge in spec.orders.surges:
        orders += (
            f", {(surge.factor - 1) * 100:+.0f}% for {surge.minutes} minutes from {surge.from_}"
        )
    parts.append(orders)
    if spec.inbound is not None:
        parts.append(
            f"{spec.inbound.pallets} pallets on each inbound truck, every "
            f"{spec.inbound.every_min} minutes from {spec.inbound.first} to {spec.inbound.last}"
        )
    assumptions = load_assumptions(spec.assumptions)
    wrong = assumptions.wrong_location_share
    parts.append(f"{wrong * 100:g}% of SKUs recorded at the wrong face")
    if spec.absent:
        parts.append(f"{spec.absent * 100:g}% of people absent all shift")
    if spec.scans_missing:
        parts.append(f"{spec.scans_missing * 100:g}% of scans missing")
    for b in spec.breakdowns:
        parts.append(f"{b.vehicle} down from {b.from_} to {b.until}")
    parts.append(_seeds(seeds))
    return (
        "; ".join(parts)
        + f". Every speed, time and rate is in `{shown(Path(spec.assumptions))}`, labelled "
        "with its source or as an assumption."
    )


def _value(stats: Stats, unit: str) -> str:
    k = 100.0 if unit == "share" else 1.0
    text = (
        f"{stats.mean * k:.1f}"
        if stats.sd is None
        else (f"{stats.mean * k:.1f} ± {stats.sd * k:.1f}")
    )
    return text + UNITS.get(unit, "")


def _change(change: float | None, unit: str) -> str:
    if change is None:
        return "no change to judge, FIFO at 0"
    return f"{change:+.1f} pts" if unit == "points" else f"{change * 100:+.1f}%"


def brief_rows(
    summary: GridSummary, name: str, scenarios_dir: Path = SCENARIOS
) -> list[tuple[str, str]] | None:
    """The brief's four fields for one scenario, or None if the summary lacks Swarmshift's
    or FIFO's runs of it."""
    cells = {c.policy: c for c in summary.cells if (c.scenario, c.variant) == (name, "base")}
    if POLICY not in cells or BASELINE not in cells:
        return None
    found = {
        c.metric: c
        for c in summary.comparisons
        if (c.scenario, c.variant, c.policy) == (name, "base", POLICY)
    }
    lines = []
    for key in HEADLINE:
        ours, theirs = cells[POLICY].stats.get(key), cells[BASELINE].stats.get(key)
        if ours is None or theirs is None:
            continue
        m = summary.metrics[key]
        line = f"{m.label}: {_value(ours, m.unit)} against FIFO's {_value(theirs, m.unit)}"
        c = found.get(key)
        if c is not None:
            line += f", {_change(c.change, c.unit)}, better on {c.better_seeds} of {c.seeds} seeds"
        lines.append(line)
    return [
        ("Input", describe_input(name, cells[POLICY].seeds, scenarios_dir)),
        ("Baseline", BASELINE_TEXT),
        ("Result", "<br>".join(lines)),
        ("Metric", METRIC_TEXT),
    ]
