import pytest

from swarmshift.observe.state import ObservedState, PersonView, TaskView
from swarmshift.policies.base import get_policy
from swarmshift.policies.fifo import FifoPolicy


def tv(task_id, created_ms=0, cls="pick"):
    return TaskView(
        id=task_id, cls=cls, created_ms=created_ms, visible_ms=300_000, first_aisle="A01"
    )


def state(*tasks, now_ms=420_000):
    return ObservedState(now_ms=now_ms, waiting=tuple(tasks))


def picker(role="pick", licences=("pick",)):
    return PersonView(id="W01", licences=frozenset(licences), role=role, node="depot")


def test_fifo_takes_oldest_visible():
    st = state(tv("T0002", created_ms=50_000), tv("T0001", created_ms=10_000))
    choice = FifoPolicy().choose(st, picker())
    assert choice.task_id == "T0001"
    assert choice.reason == "FIFO · oldest pick task in role pick · waited 6.8 min"
    assert choice.scores == {}


def test_fifo_ties_break_by_id():
    st = state(tv("T0009", created_ms=5), tv("T0003", created_ms=5))
    assert FifoPolicy().choose(st, picker()).task_id == "T0003"


def test_fifo_ignores_other_roles_and_empty_queue():
    assert FifoPolicy().choose(state(tv("T0001")), picker(role="count")) is None
    assert FifoPolicy().choose(state(), picker()) is None


def test_fifo_needs_the_licence_as_well_as_the_role():
    assert FifoPolicy().choose(state(tv("T0001")), picker(licences=("count",))) is None


def test_get_policy():
    assert get_policy("fifo").name == "fifo"
    with pytest.raises(ValueError, match="fifo"):
        get_policy("nope")
