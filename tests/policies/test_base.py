import pytest
from support import ctx, person, state

from swarmshift.policies.base import Route, get_policy, policy_names, policy_params


def test_registry():
    assert policy_names() == ["fifo", "greedy", "hungarian", "swarmshift"]
    assert get_policy("fifo", ctx()).name == "fifo"
    with pytest.raises(ValueError, match="known policies: fifo"):
        get_policy("nope", ctx())


def test_fifo_takes_no_parameters():
    assert policy_params("fifo") is None
    assert get_policy("fifo", ctx()).params is None
    with pytest.raises(ValueError, match="policy fifo takes no parameters"):
        get_policy("fifo", ctx(), {"k_star": 2})


def test_without_aisle_control_the_list_order_stands():
    p, st = get_policy("fifo", ctx()), state()
    assert p.next_aisle(st, person(), ("A02", "A01")) == Route("A02")
    assert p.admit(st, person(), "A02", held_ms=0) == 0
    assert p.gate(st, "A02") is None
