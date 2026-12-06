"""The grid's tables in markdown (spec §5.6, §5.12), from summary.json or sensitivity.json.

Every figure is the mean over seeds, with the sample standard deviation and the range, and
the report says first that all of it is simulated on synthetic data. Each table is followed
by the command that reproduces it.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from swarmshift.grid.brief import brief_rows
from swarmshift.grid.suites import BRIEF_SCENARIOS, SUITES, WITHOUT
from swarmshift.grid.summary import BASELINE, Cell, Comparison, GridSummary, Stats
from swarmshift.ml.keep import HEADLINE, Effect, effects
from swarmshift.sim.scenario import SCENARIOS

GUE_RANGE = (0.02, 0.11)  # Gue, Meller and Skufca (2006): picker blocking in narrow aisles
UNIT_TEXT = {"share": "%", "picks": "", "tasks": "", "catches": "", "records": ""}
TITLES = {"main": "main suite", "sensitivity": "sensitivity check", "ablation": "ablation"}
# The models in the viewer's order, with the ablation variant that switches each off.
MODELS = (
    ("forecaster", "Task-arrival forecaster"),
    ("task_times", "Task-time model"),
    ("anomaly", "Scan anomaly detector"),
    ("tuned", "Tuned parameters"),
)
RULES_ONLY = "rules_only"


def _order(names: set[str], preferred: tuple[str, ...]) -> list[str]:
    return [n for n in preferred if n in names] + sorted(names - set(preferred))


def _variant(name: str) -> str:
    for prefix, words in (("task_times_", "task times"), ("staff_", "staffing")):
        if name.startswith(prefix):
            return f"{words} {name.removeprefix(prefix)}%"
    return "" if name == "base" else name.replace("_", " ")


def _scale(unit: str) -> float:
    return 100.0 if unit == "share" else 1.0


def _stats(stats: Stats | None, unit: str, seeds: int) -> str:
    if stats is None:
        return "n/a"
    k = _scale(unit)
    if stats.sd is None:
        return f"{stats.mean * k:.1f}, 1 seed"
    text = f"{stats.mean * k:.1f} ± {stats.sd * k:.1f} ({stats.min * k:.1f} to {stats.max * k:.1f})"
    return text if stats.n == seeds else f"{text}, {stats.n} seeds"


def _change(change: float | None, unit: str) -> str:
    if change is None:
        return "n/a, FIFO at 0"
    return f"{change:+.1f} pts" if unit == "points" else f"{change * 100:+.1f}%"


def _goal(goal: float, unit: str) -> str:
    return f"{goal:+g} pts" if unit == "points" else f"{goal * 100:+.0f}%".replace("+-", "-")


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    return lines + ["| " + " | ".join(r) + " |" for r in rows]


def targets_table(summary: GridSummary) -> list[str]:
    """The targets, judged against FIFO on peak, as a markdown table."""
    rows = [
        [
            t.label,
            _goal(t.goal, t.unit),
            _change(t.change, t.unit),
            f"{t.better_seeds} of {t.seeds}",
            "n/a" if t.met is None else ("yes" if t.met else "no"),
        ]
        for t in summary.targets
    ]
    return _table(["KPI", "Goal", "Measured", "Seeds better", "Met"], rows)


def gue_text(summary: GridSummary) -> str | None:
    """FIFO's blocked share on peak set against Gue et al., or None without it."""
    cells = {(c.scenario, c.variant, c.policy): c for c in summary.cells}
    gue = cells.get(("peak", "base", BASELINE))
    share = gue.stats.get("blocked_share") if gue else None
    if share is None:
        return None
    lo, hi = GUE_RANGE
    where = "inside" if lo <= share.mean <= hi else ("below" if share.mean < lo else "above")
    return (
        f"FIFO's blocked share of time on foot on peak is {share.mean * 100:.1f}% (mean over "
        f"{share.n} seeds, {share.min * 100:.1f}% to {share.max * 100:.1f}%). Gue, Meller "
        f"and Skufca (2006) report 2 to 11% for pickers in narrow aisles; this is {where} "
        "that range."
    )


def brief_section(summary: GridSummary, scenarios_dir: Path = SCENARIOS) -> list[str]:
    """The brief's two test scenarios with its four fields, or one line naming the
    scenario the grid lacks."""
    names = [name for name, _ in BRIEF_SCENARIOS]
    out = ["## The brief's two test scenarios", ""]
    try:
        found = {name: brief_rows(summary, name, scenarios_dir) for name in names}
    except ValueError:  # find_scenario: no such file
        return out + [
            f"The brief's inputs are read from the scenario files, and {scenarios_dir} has no "
            f"{' or '.join(f'{n}.yaml' for n in names)}: run the report from the repository "
            "root.",
            "",
        ]
    missing = [name for name, rows in found.items() if rows is None]
    if missing:
        need = " and ".join(names)
        return out + [
            f"The brief's two test scenarios need {need}; this grid has no {' or '.join(missing)}.",
            "",
        ]
    out += [
        "Swarmshift against FIFO on the same seeds, mean ± standard deviation. In "
        "simulation, synthetic data.",
        "",
    ]
    for name, heading in BRIEF_SCENARIOS:
        rows = [[field, text] for field, text in found[name] or []]
        out += [f"### {heading}, `{name}`", ""] + _table(["Field", name], rows) + [""]
    return out + [f"Reproduce: `{summary.command}`", ""]


def _effect(e: Effect) -> str:
    if e.seeds == 0:
        return "not measured"
    seeds = f"{e.wins} of {e.seeds} seeds better, {e.losses} worse"
    if e.change is None:
        return f"n/a, 0 without it ({seeds})"
    change = f"{e.change:+.1f} pts" if e.points else f"{e.change * 100:+.1f}%"
    return f"{change} ({seeds})"


def model_section(summary: GridSummary, verdicts: Mapping[str, Mapping] | None) -> list[str]:
    """What each model adds: Swarmshift with every model against it with that one off,
    pooled over the scenarios as `swarmshift keep` pools them, and the verdict if given."""
    head = ["Model", *(summary.metrics[k].label for k in HEADLINE)]
    if verdicts is not None:
        head.append("Verdict")
    rows = []
    for name, words in (*MODELS, (None, "Every model, against rules only")):
        found = effects(summary, WITHOUT[name] if name else RULES_ONLY)
        cells = [words, *(_effect(found[k]) for k in HEADLINE)]
        if verdicts is not None:
            cells.append("" if name is None else verdicts.get(name, {}).get("reason", "not judged"))
        rows.append(cells)
    return [
        "## What each model adds",
        "",
        "Swarmshift with every model against Swarmshift with one switched off, each KPI "
        "pooled over the scenarios seed by seed (minutes and picks summed, on-time shares "
        "averaged). A model is kept when it passed its offline test and is better on at "
        "least 8 of 10 seeds on one KPI, and worse on 8 of 10 on none. In simulation, "
        "synthetic data.",
        "",
        *_table(head, rows),
        "",
        f"Reproduce: `{summary.command}`",
        "",
    ]


def render(
    summary: GridSummary,
    wage_lkr: float | None = None,
    scenarios_dir: Path = SCENARIOS,
    verdicts: Mapping[str, Mapping] | None = None,
) -> str:
    suite = SUITES.get(summary.suite)
    reproduce = f"Reproduce: `{summary.command}`"
    title = TITLES.get(summary.suite, summary.suite)
    out = [f"# Swarmshift grid: {title}", "", summary.label, ""]
    if summary.suite == "main":
        out += brief_section(summary, scenarios_dir)
    if summary.suite == "ablation":
        out += model_section(summary, verdicts)

    if summary.targets:
        out += ["## Targets: Swarmshift against FIFO on peak", ""]
        out += targets_table(summary) + ["", reproduce, ""]
    gue = gue_text(summary)
    if gue is not None:
        out += ["## Blocked time against the literature", "", gue, ""]

    scenarios = _order({c.scenario for c in summary.cells}, suite.scenarios if suite else ())
    variants = _order(
        {c.variant for c in summary.cells}, tuple(suite.variants) if suite else ("base",)
    )
    for scenario in scenarios:
        for variant in variants:
            here = [c for c in summary.cells if (c.scenario, c.variant) == (scenario, variant)]
            if here:
                out += _section(summary, scenario, variant, here, suite, reproduce)

    if wage_lkr is not None:
        out += _overtime(summary, wage_lkr, scenarios, reproduce)
    return "\n".join(out).rstrip() + "\n"


def _section(
    summary: GridSummary,
    scenario: str,
    variant: str,
    here: list[Cell],
    suite: object,
    reproduce: str,
) -> list[str]:
    preferred = getattr(suite, "policies", ())
    policies = _order({c.policy for c in here}, preferred)
    by_policy = {c.policy: c for c in here}
    heading = scenario if variant == "base" else f"{scenario}, {_variant(variant)}"
    rows = []
    for key, m in summary.metrics.items():
        unit = UNIT_TEXT.get(m.unit, m.unit)
        cells = [
            _stats(by_policy[p].stats.get(key), m.unit, len(by_policy[p].seeds)) for p in policies
        ]
        rows.append([f"{m.label}, {unit}" if unit else m.label, *cells])
    out = [f"## {heading}", ""] + _table(["Metric", *policies], rows) + [""]

    others = [p for p in policies if p != BASELINE]
    found: dict[tuple[str, str], Comparison] = {
        (c.policy, c.metric): c
        for c in summary.comparisons
        if (c.scenario, c.variant) == (scenario, variant)
    }
    if others and found:
        compared = list(dict.fromkeys(metric for _, metric in found))
        rows = []
        for metric in compared:
            row = [summary.metrics[metric].label]
            for p in others:
                c = found.get((p, metric))
                row.append(
                    "n/a"
                    if c is None
                    else f"{_change(c.change, c.unit)} ({c.better_seeds} of {c.seeds} seeds better)"
                )
            rows.append(row)
        out += _table(["Against FIFO", *others], rows) + [""]
    return out + [reproduce, ""]


def _overtime(
    summary: GridSummary, wage_lkr: float, scenarios: list[str], reproduce: str
) -> list[str]:
    out = [
        "## Overtime priced",
        "",
        f"Overtime priced at LKR {wage_lkr:,.0f} an hour (an assumption: the team has not set "
        "the wage figure yet, spec §8). Overtime is the picker-hours it would take to pick the "
        "lists due that are left at shift end, at the last hour's pace.",
        "",
    ]
    rows = []
    for scenario in scenarios:
        for c in summary.cells:
            stats = c.stats.get("overtime_h")
            if c.scenario != scenario or c.variant != "base" or stats is None:
                continue
            rows.append(
                [scenario, c.policy, f"{stats.mean:.1f}", f"LKR {stats.mean * wage_lkr:,.0f}"]
            )
    if not rows:
        return []
    return out + _table(["Scenario", "Policy", "Overtime, h", "Price"], rows) + ["", reproduce, ""]
