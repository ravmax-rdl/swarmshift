"""Golden logs pin the simulation's exact behaviour: the tiny pick-only scenario, and the
tiny full floor (every class of work) under FIFO and Swarmshift. They run the rules alone,
with every trained model off, so retraining a model never moves them.

If a change to the simulation is intended, regenerate them with
`UPDATE_GOLDEN=1 uv run pytest tests/test_golden.py` and say why in the commit.
"""

import os
import shutil
from pathlib import Path

import pytest

from swarmshift.cli import main

GOLDENS = [("tiny", "fifo"), ("tiny-full", "fifo"), ("tiny-full", "swarmshift")]


@pytest.mark.parametrize(("scenario", "policy"), GOLDENS)
def test_golden(tmp_path, scenario, policy):
    golden = Path(f"tests/golden/{scenario}-{policy}-0.json.gz")
    out = tmp_path / "g.json.gz"
    args = ["run", "--scenario", f"data/scenarios/{scenario}.yaml", "--policy", policy]
    args += ["--models", "none"]
    assert main([*args, "--seed", "0", "-o", str(out)]) == 0
    if os.environ.get("UPDATE_GOLDEN") == "1":
        shutil.copy(out, golden)
        pytest.skip("golden updated")
    assert out.read_bytes() == golden.read_bytes()
