import pytest
from support import ctx, person, state, task

from swarmshift.policies.base import get_policy
from swarmshift.policies.swarmshift.params import SwarmshiftParams

w07 = person("W07", role="pick", licences=("pick", "replenish"))


def test_swarmshift_is_registered_with_its_parameters():
    assert get_policy("swarmshift", ctx()).params == SwarmshiftParams().model_dump()
    assert get_policy("swarmshift", ctx(), {"k_star": 2}).params["k_star"] == 2
    with pytest.raises(ValueError, match="unknown parameter 'kstar' for policy swarmshift"):
        get_policy("swarmshift", ctx(), {"kstar": 2})


def test_choosing_teaches_the_threshold():
    p = get_policy("swarmshift", ctx())
    p.choose(state(task("P01"), now_ms=360_000), w07)
    assert p.dispatcher.threshold(w07, "pick") == 4.0


def test_gates_follow_the_cap():
    p = get_policy("swarmshift", ctx(), {"k_star": 2})
    assert (
        p.gate(state(occupancy={"A01": 1}), "A01"),
        p.gate(state(occupancy={"A01": 2}), "A01"),
    ) == (
        "open",
        "closed",
    )
