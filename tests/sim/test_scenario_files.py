from pathlib import Path

import pytest

from swarmshift.sim.scenario import load_scenario

FILES = sorted(Path("data/scenarios").glob("*.yaml"))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_every_scenario_file_loads(path):
    assert load_scenario(path).name == path.stem


def test_fault_scenarios_change_only_their_fault():
    peak = load_scenario(Path("data/scenarios/peak.yaml"))
    absent = load_scenario(Path("data/scenarios/absent15.yaml"))
    scans = load_scenario(Path("data/scenarios/scans20.yaml"))
    down = load_scenario(Path("data/scenarios/breakdown.yaml"))
    faults = load_scenario(Path("data/scenarios/faults.yaml"))
    assert absent.model_copy(update={"name": "peak", "absent": 0.0}) == peak
    assert scans.model_copy(update={"name": "peak", "scans_missing": 0.0}) == peak
    assert [(b.vehicle, b.from_, b.until) for b in down.breakdowns] == [("RT3", "09:30", "11:30")]
    assert down.model_copy(update={"name": "peak", "breakdowns": []}) == peak
    assert faults.scans_missing == 0.2 and faults.breakdowns == down.breakdowns
