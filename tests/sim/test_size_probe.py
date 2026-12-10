from pathlib import Path

from swarmshift.floor.layout import load_layout
from swarmshift.sim.scenario import load_scenario


def test_size_probe_scenario_loads():
    sc = load_scenario(Path("data/scenarios/size-probe.yaml"))
    assert len(sc.people) == 24 and sc.shift.length_s == 28_800
    assert sum(p.group == "temporary" for p in sc.people) == 6
    assert len(load_layout(sc.layout).faces) == 4000
