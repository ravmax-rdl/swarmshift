"""The viewer's copies of simulation constants stay in step with the simulation."""

import re
from pathlib import Path

from swarmshift.policies.swarmshift.params import SwarmshiftParams

FLOORSTATE = Path(__file__).parents[1] / "web" / "src" / "replay" / "floorstate.ts"


def test_the_viewers_default_aisle_cap_is_swarmshifts():
    match = re.search(r"export const DEFAULT_K_STAR = (\d+);", FLOORSTATE.read_text())
    assert match, "DEFAULT_K_STAR not found in floorstate.ts"
    assert int(match.group(1)) == SwarmshiftParams().k_star
