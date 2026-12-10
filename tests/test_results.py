"""The committed results (spec §5.6): current against the data, parameters and models,
and the README's Results section exactly what `swarmshift report --readme results` prints."""

from pathlib import Path

import pytest

from swarmshift.grid.current import missing_runs, stale_runs
from swarmshift.grid.readme import render_readme
from swarmshift.grid.summary import GridSummary
from swarmshift.ml.store import read_manifest

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
FILES = {"main": "summary.json", "sensitivity": "sensitivity.json", "ablation": "ablation.json"}
START, END = "<!-- results:start -->", "<!-- results:end -->"
REFRESH = "see Development in the README: run the grids and copy the summaries into results/"


def load(suite):
    return GridSummary.model_validate_json((RESULTS / FILES[suite]).read_bytes())


@pytest.mark.parametrize("suite", FILES)
def test_committed_results_are_current(suite, monkeypatch):
    monkeypatch.chdir(ROOT)  # the scenarios and models are found from the repository root
    summary = load(suite)
    assert summary.suite == suite
    seeds = sorted({r.seed for r in summary.runs})
    assert seeds == list(range(10)), "the results are on test seeds 0 to 9"
    missing = missing_runs(summary)
    assert not missing, f"{FILES[suite]}: {len(missing)} missing, first {missing[0]}; {REFRESH}"
    stale = stale_runs(summary)
    assert not stale, f"{FILES[suite]}: {len(stale)} runs stale, first {stale[0]}; {REFRESH}"


def test_readme_results_block_is_current(monkeypatch):
    monkeypatch.chdir(ROOT)
    text = (ROOT / "README.md").read_text()
    assert text.count(START) == 1 and text.count(END) == 1
    block = text[text.index(START) + len(START) : text.index(END)].strip("\n") + "\n"
    verdicts = read_manifest(ROOT / "models").get("verdicts")
    expected = render_readme(load("main"), load("sensitivity"), load("ablation"), verdicts)
    assert block == expected, (
        "paste `uv run swarmshift report --readme results` between the markers"
    )
