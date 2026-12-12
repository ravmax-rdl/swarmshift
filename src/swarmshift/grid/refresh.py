"""`swarmshift refresh`: rerun the committed results in one command (spec §5.6).

The steps, in order, each as its own command would run it:

1. `swarmshift tune`, only with `--tune`, since it takes hours;
2. `swarmshift grid --suite ablation`, then `swarmshift keep`, because the kept models are
   what the other two suites run with;
3. `swarmshift grid --suite main` and `--suite sensitivity`;
4. the three summaries copied into `results/`;
5. the README's Results block replaced with what `swarmshift report --readme` prints;
6. the notebook rebuilt by `scripts/make_notebook.py`;
7. the check `tests/test_results.py` makes: every committed run current against the data,
   parameters and models, and the README block exactly the report's.

`swarmshift refresh --check` runs step 7 alone.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from swarmshift.grid.current import missing_runs, stale_runs
from swarmshift.grid.readme import render_readme
from swarmshift.grid.summary import GridSummary
from swarmshift.ml.store import read_manifest

# Each suite's summary, in the order the README reads them.
RESULT_FILES = {
    "main": "summary.json",
    "sensitivity": "sensitivity.json",
    "ablation": "ablation.json",
}
START, END = "<!-- results:start -->", "<!-- results:end -->"


def readme_block(text: str) -> str:
    """The README's Results block, between its markers, as `render_readme` prints it."""
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise ValueError(f"the README needs one {START} and, after it, one {END}")
    return text[text.index(START) + len(START) : text.index(END)].strip("\n") + "\n"


def paste_readme(readme: Path, block: str) -> bool:
    """Put `block` between the README's results markers. True when the README changed."""
    text = readme.read_text(encoding="utf-8")
    readme_block(text)  # the markers are there, once each
    head, rest = text.split(START)
    _, tail = rest.split(END)
    new = f"{head}{START}\n{block.strip(chr(10))}\n{END}{tail}"
    if new == text:
        return False
    readme.write_text(new, encoding="utf-8")
    return True


def load_results(results: Path) -> dict[str, GridSummary]:
    """The three summaries in a results folder, by suite. ValueError names a file that is
    missing or is not a grid summary."""
    loaded = {}
    for suite, name in RESULT_FILES.items():
        path = results / name
        try:
            loaded[suite] = GridSummary.model_validate_json(path.read_bytes())
        except OSError as exc:
            raise ValueError(f"{path}: {exc.strerror or exc}") from None
        except ValidationError:
            raise ValueError(f"{path} is not a grid summary") from None
    return loaded


def problems(results: Path, readme: Path, models_dir: Path) -> list[str]:
    """What keeps the committed results from being current, one line each; none when
    they are. The same checks as `tests/test_results.py`."""
    try:
        loaded = load_results(results)
    except ValueError as exc:
        return [str(exc)]
    found = []
    for suite, summary in loaded.items():
        name = RESULT_FILES[suite]
        if summary.suite != suite:
            found.append(f"{name} holds the {summary.suite} suite, not {suite}")
            continue
        if sorted({r.seed for r in summary.runs}) != list(range(10)):
            found.append(f"{name} is not on test seeds 0 to 9")
        if missing := missing_runs(summary):
            found.append(f"{name}: {len(missing)} runs missing, first {missing[0]}")
        if stale := stale_runs(summary, models_dir=models_dir):
            found.append(f"{name}: {len(stale)} runs stale, first {stale[0]}")
    verdicts = read_manifest(models_dir).get("verdicts")
    expected = render_readme(
        loaded["main"], loaded["sensitivity"], loaded["ablation"], verdicts=verdicts
    )
    try:
        current = readme_block(readme.read_text(encoding="utf-8")) == expected
    except (OSError, ValueError) as exc:
        found.append(f"{readme}: {exc}")
    else:
        if not current:
            found.append(f"{readme}: the Results block differs from `swarmshift report --readme`")
    return found
