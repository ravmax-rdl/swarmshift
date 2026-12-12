"""The viewer's copies of simulation constants stay in step with the simulation."""

import re
from pathlib import Path

from swarmshift.grid.summary import TARGETS
from swarmshift.policies.swarmshift.params import SwarmshiftParams
from swarmshift.sim.world import BLOCKED_REASONS

REPLAY = Path(__file__).parents[1] / "web" / "src" / "replay"
FLOORSTATE = REPLAY / "floorstate.ts"
TIMELINE = REPLAY / "timeline.ts"
PANELS = Path(__file__).parents[1] / "web" / "src" / "panels" / "model.ts"


def test_the_viewers_default_aisle_cap_is_swarmshifts():
    match = re.search(
        r"export const DEFAULT_K_STAR = (\d+);", FLOORSTATE.read_text(encoding="utf-8")
    )
    assert match, "DEFAULT_K_STAR not found in floorstate.ts"
    assert int(match.group(1)) == SwarmshiftParams().k_star


def test_the_viewer_reads_the_same_waits_as_blocked():
    match = re.search(
        r"export const BLOCKED_REASONS[^=]*= \[([^\]]*)\];", TIMELINE.read_text(encoding="utf-8")
    )
    assert match, "BLOCKED_REASONS not found in timeline.ts"
    assert set(re.findall(r'"(\w+)"', match.group(1))) == BLOCKED_REASONS


def test_the_viewers_kpi_goals_are_the_targets():
    match = re.search(r"export const KPI_GOALS = \{([^}]*)\}", PANELS.read_text(encoding="utf-8"))
    assert match, "KPI_GOALS not found in model.ts"
    goals = {k: float(v) for k, v in re.findall(r"(\w+): (-?[\d.]+)", match.group(1))}
    assert goals == TARGETS
