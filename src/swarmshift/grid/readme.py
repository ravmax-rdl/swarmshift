"""The README's Results section (spec §5.6, §5.12), from the three committed summaries.

`swarmshift report --readme results` prints it, and a test holds the README to that output,
so every figure in the README is reproduced by the command printed under its table.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from swarmshift.grid.brief import HEADLINE, _and, _seeds
from swarmshift.grid.report import (
    _order,
    _table,
    _variant,
    brief_section,
    gue_text,
    model_section,
    targets_table,
)
from swarmshift.grid.suites import SUITES
from swarmshift.grid.summary import GridSummary, Stats
from swarmshift.sim.scenario import SCENARIOS

UNIT_TEXT = {"min": "min", "share": "%"}


def _demote(lines: list[str]) -> list[str]:
    """Report headings one level down, to sit under the README's "## Results"."""
    return ["#" + line if line.startswith("#") else line for line in lines]


def _mean_sd(stats: Stats | None, unit: str) -> str:
    if stats is None:
        return "n/a"
    k = 100.0 if unit == "share" else 1.0
    if stats.sd is None:
        return f"{stats.mean * k:.1f}"
    return f"{stats.mean * k:.1f} ± {stats.sd * k:.1f}"


def _head(summary: GridSummary, first: str) -> list[str]:
    cols = []
    for key in HEADLINE:
        m = summary.metrics[key]
        unit = UNIT_TEXT.get(m.unit)
        cols.append(f"{m.label}, {unit}" if unit else m.label)
    return [first, "Policy", *cols]


def _kpi_rows(summary: GridSummary, by: str) -> list[list[str]]:
    """One row per scenario (or sensitivity setting) and policy: each headline KPI's mean ±
    standard deviation over the seeds."""
    suite = SUITES[summary.suite]
    groups = {getattr(c, by) for c in summary.cells}
    order = _order(groups, suite.scenarios if by == "scenario" else tuple(suite.variants))
    rows = []
    for group in order:
        here = {c.policy: c for c in summary.cells if getattr(c, by) == group}
        for policy in _order(set(here), suite.policies):
            name = group if by == "scenario" else _variant(group)
            cells = [_mean_sd(here[policy].stats.get(k), summary.metrics[k].unit) for k in HEADLINE]
            rows.append([name, policy, *cells])
    return rows


def kpi_table(summary: GridSummary) -> str:
    """The headline KPIs, mean ± standard deviation, by scenario (or setting) and policy."""
    by = "scenario" if summary.suite == "main" else "variant"
    first = "Scenario" if by == "scenario" else "Setting"
    return "\n".join(_table(_head(summary, first), _kpi_rows(summary, by)))


def hungarian_text(summary: GridSummary) -> str:
    """Where Hungarian assignment's mean beats Swarmshift's, KPI by KPI."""
    cells = {(c.scenario, c.policy): c for c in summary.cells if c.variant == "base"}
    scenarios = _order({c.scenario for c in summary.cells}, SUITES["main"].scenarios)
    found = []
    for key in HEADLINE:
        m = summary.metrics[key]
        wins = []
        for scenario in scenarios:
            h, s = cells.get((scenario, "hungarian")), cells.get((scenario, "swarmshift"))
            a = h.stats.get(key) if h else None
            b = s.stats.get(key) if s else None
            if a is None or b is None or a.mean == b.mean:
                continue
            if (a.mean < b.mean) == (m.better == "lower"):
                wins.append(scenario)
        if wins:
            label = m.label[0].lower() + m.label[1:]
            found.append(
                f"Hungarian assignment beats Swarmshift's mean on {label} in {_and(wins)}."
            )
    return " ".join(found) or "Hungarian assignment beats Swarmshift's mean on no headline KPI."


def render_readme(
    main: GridSummary,
    sensitivity: GridSummary,
    ablation: GridSummary,
    verdicts: Mapping[str, Mapping] | None,
    scenarios_dir: Path = SCENARIOS,
) -> str:
    seeds = sorted({s for c in main.cells for s in c.seeds})
    out = [
        "## Results",
        "",
        "Every figure here comes from the simulation, on synthetic data, so none is a "
        f"real-world saving. Each is the mean ± standard deviation over test {_seeds(seeds)}, "
        "which no model trained or tuned on, and the command under each table reproduces it. "
        "`swarmshift report` prints the full tables, with ranges and every other metric.",
        "",
    ]
    out += _demote(brief_section(main, scenarios_dir))
    out += ["### Targets on peak", ""]
    out += targets_table(main) + [""]
    gue = gue_text(main)
    if gue is not None:
        out += [gue, ""]
    out += [f"Reproduce: `{main.command}`", ""]
    out += ["### Every scenario and policy", ""]
    out += [kpi_table(main), "", hungarian_text(main), "", f"Reproduce: `{main.command}`", ""]
    out += [
        "### Sensitivity check",
        "",
        "Peak with the assumed task times, and then the staffing, at 80% and 120%: does the "
        "comparison hold when the assumptions are off?",
        "",
    ]
    out += [kpi_table(sensitivity), "", f"Reproduce: `{sensitivity.command}`", ""]
    out += _demote(model_section(ablation, verdicts))
    return "\n".join(out).rstrip() + "\n"
