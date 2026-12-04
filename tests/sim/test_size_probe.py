from pathlib import Path

from swarmshift.floor.layout import load_layout
from swarmshift.sim.scenario import load_scenario


def test_size_probe_scenario_loads():
    sc = load_scenario(Path("data/scenarios/size-probe.yaml"))
    assert len(sc.people) == 24 and sc.shift.length_s == 28_800
    assert sum(p.group == "temporary" for p in sc.people) == 6
    assert len(load_layout(sc.layout).faces) == 4000


def test_a_full_shift_runs_within_the_speed_target():
    """Spec §5.9: a full shift on the 20-aisle floor runs in under 20 s. The engine once
    rebuilt the observed task list on every aisle check-in, which took 60 s here."""
    import time

    from swarmshift.sim.engine import RunSpec, run

    t0 = time.perf_counter()
    run(RunSpec(scenario=Path("data/scenarios/size-probe.yaml")))
    assert time.perf_counter() - t0 < 20
