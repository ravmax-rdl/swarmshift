"""The step-by-step notebook (spec §5.11): built from its script, committed with its
outputs, and it runs from committed files in under a minute."""

import importlib.util
import time
from pathlib import Path

import nbformat
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "rules_step_by_step.ipynb"
_spec = importlib.util.spec_from_file_location(
    "make_notebook", ROOT / "scripts" / "make_notebook.py"
)
make_notebook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_notebook)


def errors(nb):
    return [
        o for c in nb.cells if c.cell_type == "code" for o in c.outputs if o.output_type == "error"
    ]


def test_notebook_is_built_from_its_script():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    assert [(c.cell_type, c.source) for c in nb.cells] == make_notebook.cells()


def test_notebook_is_committed_with_its_outputs():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = [c for c in nb.cells if c.cell_type == "code"]
    assert code and all(c.outputs for c in code)  # so it reads on GitHub without running
    assert not errors(nb)
    assert sum(1 for c in code for o in c.outputs if "image/png" in o.get("data", {})) == 2


def test_notebook_reads_only_committed_files():
    text = "\n".join(source for _, source in make_notebook.cells())
    assert "runs/" not in text  # generated output, gitignored
    for path in ("models/models.json", "results/summary.json"):
        assert path in text and (ROOT / path).is_file()


@pytest.mark.slow
def test_notebook_runs_in_under_a_minute():
    start = time.monotonic()
    nb = make_notebook.build(write=False)
    assert time.monotonic() - start < 60
    assert not errors(nb)
