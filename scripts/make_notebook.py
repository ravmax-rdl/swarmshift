"""Write notebooks/rules_step_by_step.ipynb from the cells below and run it (spec §5.11).

The cells live here so they review as Python; the notebook keeps their outputs so it reads
on GitHub without running. `tests/test_notebook.py` checks the two match.

    uv run python scripts/make_notebook.py
"""

from __future__ import annotations

from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "rules_step_by_step.ipynb"

INTRO = """\
# Swarmshift's rules, step by step

This notebook walks through the rules Swarmshift uses on the floor, on one simulated peak \
shift:

1. **One dispatch decision:** each class of work's stimulus against the worker's threshold, \
and the class they were offered.
2. **One aisle-cap decision:** an aisle at its cap k\\*, and a picker's list re-sequenced \
around it.
3. **The measured flow-density curve:** picks an hour in an aisle against the people in it, \
beside the k\\* Swarmshift ran with.
4. **The KPI table:** every scenario and policy over the ten test seeds.

Everything here is simulated, on synthetic data, so no figure is a real-world saving. The \
notebook reads only committed files (`data/`, `models/models.json` and \
`results/summary.json`) and runs one shift in memory, which takes about half a minute. \
`uv run python scripts/make_notebook.py` rebuilds it."""

SETUP = """\
import json
import os
from pathlib import Path

import matplotlib.pyplot as plt
from IPython.display import Markdown, display

from swarmshift.sim.engine import RunSpec, run
from swarmshift.sim.scenario import find_scenario

ROOT = next(p for p in (Path.cwd(), *Path.cwd().parents) if (p / "pyproject.toml").is_file())
os.chdir(ROOT)  # every path below is the repository's

# The validated light palette's first slot, the text inks and a recessive grid.
BLUE, INK, MUTED, GRID = "#257de0", "#191919", "#666666", "#e5e5e5"
plt.rcParams.update(
    {
        "figure.dpi": 100,
        "font.size": 10,
        "axes.edgecolor": GRID,
        "axes.labelcolor": MUTED,
        "axes.titlecolor": INK,
        "axes.titlesize": 10,
        "axes.grid": True,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "grid.color": GRID,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "lines.linewidth": 2,
    }
)

log = run(RunSpec(scenario=find_scenario("peak"), policy="swarmshift", seed=0)).log
params = log.header.params.policy
start_h, start_m = map(int, log.header.shift_start.split(":"))


def clock(t_ms):
    s = start_h * 3600 + start_m * 60 + t_ms // 1000
    return f"{s // 3600:02d}:{s // 60 % 60:02d}"


models = ", ".join(log.header.params.models or []) or "none"
print(f"peak under Swarmshift, seed 0: {len(log.events):,} events; trained models: {models}")"""

DISPATCH_RULE = """\
## 1. One dispatch decision

When a worker is free, Swarmshift weighs each class of waiting work they hold a licence \
for. A class's **stimulus** grows with the work waiting:

s = a · (tasks waiting) + b · (oldest wait, minutes) + c · (urgency) + d · (forecast \
arrivals in the next 30 minutes)

where urgency sums, over the class's tasks due on a truck, how close each is to missing \
it. Each worker has a **threshold** θ for each class, low for the work they do most. The \
chance they take class j is

P = s² / (s² + θ²)

and Swarmshift offers the class with the highest P. Below is the first assignment after \
08:00 where the worker weighed two classes or more, the moment scene 2 of the video shows."""

DISPATCH = """\
eight = (8 - start_h) * 3_600_000 - start_m * 60_000  # 08:00, in ms from the shift's start
classes_of = {e.task: e.cls for e in log.events if e.type == "task_created"}


def weighed(e):
    return [k[2:] for k in e.scores if k.startswith("P.")]


decision = next(
    e for e in log.events if e.type == "assign" and e.t >= eight and len(weighed(e)) >= 2
)
taken = classes_of[decision.task]
ranked = sorted(weighed(decision), key=lambda c: -decision.scores[f"P.{c}"])
rows = ["| Class | Stimulus s | Threshold θ | P |", "| --- | ---: | ---: | ---: |"]
for c in ranked:
    s, theta, p = (decision.scores[f"{k}.{c}"] for k in ("s", "theta", "P"))
    name = f"**{c}**, offered" if c == taken else c
    rows.append(f"| {name} | {s:.1f} | {theta:.1f} | {p:.3f} |")
table = "\\n".join(rows)
display(
    Markdown(
        f"At {clock(decision.t)}, {decision.agent} was free, and Swarmshift offered "
        f"{taken} work, task {decision.task}. Its reason: *{decision.reason}*\\n\\n{table}"
    )
)"""

DISPATCH_CHART = """\
top = 2.5 * max(decision.scores[f"{k}.{c}"] for c in ranked for k in ("s", "theta"))
xs = [max(top, 1.0) * i / 200 for i in range(201)]  # one stimulus scale for every panel
fig, axes = plt.subplots(1, len(ranked), figsize=(3.2 * len(ranked), 2.8), squeeze=False)
for ax, c in zip(axes[0], ranked, strict=True):  # one panel a class: its threshold's curve
    s, theta, p = (decision.scores[f"{k}.{c}"] for k in ("s", "theta", "P"))
    ax.plot(xs, [x * x / (x * x + theta * theta or 1e-9) for x in xs], color=BLUE)
    face = BLUE if c == taken else "white"  # filled: offered; hollow: weighed
    ax.plot([s], [p], "o", color=face, markeredgecolor=BLUE, markersize=8, markeredgewidth=2)
    ax.annotate(
        f"s = {s:.1f}, P = {p:.2f}",
        (s, p),
        xytext=(8, -14),
        textcoords="offset points",
        color=INK,
    )
    ax.set_title(f"{c}{', offered' if c == taken else ''} (θ = {theta:.1f})")
    ax.set_xlabel("stimulus s")
    ax.set_ylim(0, 1.05)
axes[0][0].set_ylabel("P = s² / (s² + θ²)")
fig.tight_layout()
plt.show()"""

AISLE_RULE = """\
## 2. One aisle-cap decision

Each aisle has a gate at its entry. It closes when the WMS sees k\\* pickers checked in, \
and opens below that. A picker whose next aisle is closed has their list re-sequenced to \
visit the first open aisle on it instead. A picker held at an entry, because the gate \
closed on the way or a truck is in the aisle, goes on to an open aisle on their list \
first. With none open, they wait at a closed gate for up to T_hold and then go in anyway, \
so a full floor never deadlocks. First the rule on its \
own, as in Fig 3 of the README, with the k\\* and T_hold this run used; then what it did \
over the shift."""

AISLE = """\
from swarmshift.observe.state import ObservedState
from swarmshift.policies.swarmshift.aisles import AisleController

k_star = int(params["k_star"])
gates = AisleController(k_star=k_star, t_hold_s=params["t_hold_s"])
seen = ObservedState(now_ms=0, waiting=(), occupancy={"A03": k_star, "A05": k_star - 1})
plan = ("A03", "A05", "A08")
route = gates.next_aisle(seen, plan)
print(f"k* = {k_star}, T_hold = {params['t_hold_s']:.0f} s")
for aisle in plan[:2]:
    print(f"{aisle}: {seen.occupancy[aisle]} checked in, gate {gates.gate(seen, aisle)}")
print(f"list {', '.join(plan)}: next {route.aisle}, because {route.reason}")

closes = [e for e in log.events if e.type == "gate" and e.state == "closed"]
held = [e for e in log.events if e.type == "wait" and e.reason == "gate"]
if closes:
    first, minutes = closes[0], sum(e.t1 - e.t for e in held) / 60_000
    print(f"\\nGates closed {len(closes)} times, the first in {first.aisle} at {clock(first.t)}.")
    print(f"Pickers waited at a gate {len(held)} times, {minutes:.0f} min in all (blocked time).")
else:
    print("\\nNo gate closed over the shift.")"""

FLOW_RULE = """\
## 3. The measured flow-density curve

The cap is a bet that past some number of people, an aisle picks less, not more, because \
pickers block each other. `swarmshift train` measured it in FIFO runs of the peak day on \
the training seeds: the time each aisle spent with each number of people on foot in it, \
and the picks made then. The curve measures throughput only. The cap also weighs blocked \
and idle minutes, so it can sit below the curve's peak."""

FLOW = """\
manifest = json.loads(Path("models/models.json").read_text(encoding="utf-8"))
flow = manifest["flow_density"]
tuned = "tuned" in manifest.get("kept", [])
levels, rate, hours = flow["levels"], flow["picks_per_hour"], flow["aisle_hours"]
fig, ax = plt.subplots(figsize=(6.4, 3.2))
ax.plot(levels, rate, color=BLUE, marker="o", markersize=7)
ax.axvline(k_star, color=MUTED, linewidth=1, linestyle="--")
ax.annotate(
    f"k* = {k_star}, the cap this run used",
    (k_star, max(rate) * 0.1),
    xytext=(6, 0),
    textcoords="offset points",
    color=INK,
)
ax.set_title(f"Picks an hour in one aisle, FIFO on {flow['scenario']}, training seeds")
ax.set_xlabel("people on foot in the aisle")
ax.set_ylabel("picks an hour")
ax.set_ylim(0, max(rate) * 1.1)
fig.tight_layout()
plt.show()
cells = " | ".join(f"{h:,.1f}" for h in hours)
display(
    Markdown(
        f"Most picks an hour at {flow['k_measured']} people. This run capped each aisle at "
        f"k* = {k_star}, "
        + ("as tuned. " if tuned else "the default, as `swarmshift keep` dropped the tuning. ")
        + "Each point rests on the "
        "aisle-hours spent at that level, so the right of the curve is thin:\\n\\n"
        f"| People | {' | '.join(map(str, levels))} |\\n|{' --- |' * (len(levels) + 1)}\\n"
        f"| Aisle-hours | {cells} |"
    )
)"""

KPI_RULE = """\
## 4. The KPI table

Every scenario under every policy, from `results/summary.json`: the mean ± standard \
deviation of the four headline KPIs over test seeds 0 to 9, and the targets judged against \
FIFO on peak. `swarmshift report results/summary.json` prints the full tables, and \
`swarmshift grid` reproduces them."""

KPI = """\
from swarmshift.grid.readme import hungarian_text, kpi_table
from swarmshift.grid.report import targets_table
from swarmshift.grid.summary import GridSummary

summary = GridSummary.model_validate_json(Path("results/summary.json").read_bytes())
targets = "\\n".join(targets_table(summary))
parts = [summary.label, targets, kpi_table(summary), hungarian_text(summary)]
display(Markdown("\\n\\n".join(parts)))"""

CELLS: list[tuple[str, str]] = [
    ("markdown", INTRO),
    ("code", SETUP),
    ("markdown", DISPATCH_RULE),
    ("code", DISPATCH),
    ("code", DISPATCH_CHART),
    ("markdown", AISLE_RULE),
    ("code", AISLE),
    ("markdown", FLOW_RULE),
    ("code", FLOW),
    ("markdown", KPI_RULE),
    ("code", KPI),
]


def cells() -> list[tuple[str, str]]:
    return list(CELLS)


def build(path: Path = NOTEBOOK, write: bool = True, timeout: int = 300) -> nbformat.NotebookNode:
    """Make the notebook from CELLS, run it from the repository root, and write it."""
    nb = nbformat.v4.new_notebook()
    nb.metadata["kernelspec"] = {
        "name": "python3",
        "display_name": "Python 3",
        "language": "python",
    }
    for i, (kind, source) in enumerate(CELLS):
        cell = (
            nbformat.v4.new_code_cell(source)
            if kind == "code"
            else nbformat.v4.new_markdown_cell(source)
        )
        cell.id = f"cell-{i}"  # stable ids keep the diff small
        nb.cells.append(cell)
    client = NotebookClient(
        nb,
        timeout=timeout,
        kernel_name="python3",
        record_timing=False,
        resources={"metadata": {"path": str(ROOT)}},
    )
    client.execute()
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        nbformat.write(nb, path)
    return nb


if __name__ == "__main__":
    build()
    print(f"wrote {NOTEBOOK.relative_to(ROOT)}")
