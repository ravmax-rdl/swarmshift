"""The golden log pins the simulation's exact behaviour on the tiny scenario.

If a change to the simulation is intended, regenerate it with
`UPDATE_GOLDEN=1 uv run pytest tests/test_golden.py` and say why in the commit.
"""

import os
import shutil
from pathlib import Path

import pytest

from swarmshift.cli import main

GOLDEN = Path("tests/golden/tiny-fifo-0.json.gz")


def test_golden_tiny_fifo(tmp_path):
    out = tmp_path / "g.json.gz"
    assert (
        main(["run", "--scenario", "data/scenarios/tiny.yaml", "--seed", "0", "-o", str(out)]) == 0
    )
    if os.environ.get("UPDATE_GOLDEN") == "1":
        shutil.copy(out, GOLDEN)
        pytest.skip("golden updated")
    assert out.read_bytes() == GOLDEN.read_bytes()
