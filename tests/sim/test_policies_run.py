"""All four policies on the engine: determinism, and gates only where there is a cap."""

from pathlib import Path

import pytest

from swarmshift.log.writer import write_log
from swarmshift.sim.engine import RunSpec, run

CROWDED = Path("tests/fixtures/scenarios/crowded-2-aisle.yaml")


@pytest.mark.parametrize("policy", ["fifo", "greedy", "hungarian", "swarmshift"])
def test_every_policy_reruns_byte_identical(policy, tmp_path):
    a, b = tmp_path / "a.json.gz", tmp_path / "b.json.gz"
    write_log(run(RunSpec(scenario=CROWDED, policy=policy)).log, a)
    write_log(run(RunSpec(scenario=CROWDED, policy=policy)).log, b)
    assert a.read_bytes() == b.read_bytes()


def test_swarmshift_caps_a_crowded_floor():
    log = run(RunSpec(scenario=CROWDED, policy="swarmshift", policy_params={"k_star": 2})).log
    assert log.header.params.policy["k_star"] == 2
    assert any(e.type == "gate" and e.state == "closed" for e in log.events)
    holds = [e for e in log.events if e.type == "wait" and e.reason == "gate"]
    assert all(e.t1 - e.t <= 60_000 for e in holds)


@pytest.mark.parametrize("policy", ["fifo", "greedy", "hungarian"])
def test_baselines_have_no_gates(policy):
    log = run(RunSpec(scenario=CROWDED, policy=policy)).log
    assert not any(e.type == "gate" or getattr(e, "reason", None) == "gate" for e in log.events)
