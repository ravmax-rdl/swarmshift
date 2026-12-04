import numpy as np
import pytest
from support import estimator, person, state, task

from swarmshift.policies.swarmshift.dispatcher import Dispatcher
from swarmshift.policies.swarmshift.params import SwarmshiftParams

NOW = 1_800_000  # 06:30
w07 = person("W07", role="pick", licences=("pick", "reach"))
everything_open = lambda aisle: True  # noqa: E731


def waiting(cls, n, oldest_min, prefix):
    """n tasks of a class; the oldest was created `oldest_min` ago, each next one 1 s later."""
    first = NOW - oldest_min * 60_000
    return [task(f"{prefix}{i + 1:02d}", created_ms=first + i * 1000, cls=cls) for i in range(n)]


def at_now(*tasks):
    return state(*tasks, now_ms=NOW)


def disp(ties=None):
    return Dispatcher(SwarmshiftParams(), ties or np.random.default_rng(0), estimator())


def test_stimulus():
    st = at_now(*waiting("replenish", 12, 18, "R"))
    assert disp().stimulus(st, "replenish") == 21.0  # 1 x 12 + 0.5 x 18
    assert disp().stimulus(st, "pick") == 0.0


def test_offers_the_class_with_the_highest_p():
    st = at_now(*waiting("replenish", 12, 18, "R"), *waiting("pick", 3, 6, "P"))
    c = disp().choose(st, w07, everything_open)
    assert c.task_id == "R01"
    assert c.reason == "Replenishment · 12 waiting · oldest 18 min · P 0.66 (next: Pick 0.59)"
    assert c.scores == pytest.approx(
        {
            "P.replenish": 441 / 666,
            "s.replenish": 21.0,
            "theta.replenish": 15.0,
            "P.pick": 36 / 61,
            "s.pick": 6.0,
            "theta.pick": 5.0,
        }
    )


def test_equal_p_is_settled_by_the_seeded_stream():
    st = at_now(*waiting("replenish", 12, 18, "R"), *waiting("pick", 4, 6, "P"))  # 441/666 == 49/74

    def first(seed):
        return disp(ties=np.random.default_rng(seed)).choose(st, w07, everything_open).task_id[0]

    assert first(3) == first(3)
    assert {first(s) for s in range(20)} == {"R", "P"}


def test_thresholds_learn_within_bounds():
    d = disp()
    d.record(w07, "replenish")
    assert (d.threshold(w07, "replenish"), d.threshold(w07, "pick")) == (14.0, 5.5)
    for _ in range(50):
        d.record(w07, "replenish")
    assert (d.threshold(w07, "replenish"), d.threshold(w07, "pick")) == (1.0, 30.0)


def test_unlicensed_classes_are_never_offered():
    picker_only = person("W01", licences=("pick",))
    assert (
        disp().choose(at_now(*waiting("replenish", 5, 10, "R")), picker_only, everything_open)
        is None
    )


def test_lists_starting_at_a_capped_aisle_are_skipped_unless_all_are():
    st = at_now(task("P01", ("A01",), created_ms=0), task("P02", ("A02",), created_ms=60_000))
    assert disp().choose(st, w07, lambda a: a != "A01").task_id == "P02"
    assert disp().choose(st, w07, lambda a: False).task_id == "P01"


def test_reason_without_a_runner_up():
    c = disp().choose(at_now(*waiting("pick", 3, 6, "P")), w07, everything_open)
    assert c.reason == "Pick · 3 waiting · oldest 6 min · P 0.59"


def test_dispatcher_offers_only_classes_it_can_take():
    rps = [
        task(f"R{i:02d}", cls="replenish", created_ms=NOW - 30 * 60_000, vehicle="reach_truck")
        for i in range(12)
    ]
    st = at_now(*rps, task("T0001", created_ms=NOW - 60_000))  # no reach truck is free
    c = disp().choose(st, w07, everything_open)
    assert c.task_id == "T0001"
    assert not any(k.endswith(".replenish") for k in c.scores)


def due_in(slack_min, tid="P01", created_ms=NOW):
    """A one-line A01 pick due `slack_min` minutes after it could be finished from now."""
    work_s = estimator().task_s(task("X", ("A01",)))
    return task(
        tid, ("A01",), created_ms=created_ms, due_ms=NOW + round((slack_min * 60 + work_s) * 1000)
    )


def test_urgency_rises_as_the_due_time_nears():
    d = disp()
    # -0.5: due 30 s sooner than the task can be done, but the truck is still here
    urgency = [d.urgency(at_now(), [due_in(m)]) for m in (45, 30, 15, 0, -0.5)]
    assert urgency == pytest.approx([0.0, 0.0, 0.5, 1.0, 1 + 0.5 / 30])
    two = [due_in(15, "P01"), due_in(0, "P02")]
    assert d.urgency(at_now(*two), two) == pytest.approx(1.5)
    assert d.stimulus(at_now(due_in(15)), "pick") == pytest.approx(1.0 + 0.5)  # a + c·0.5


def test_tasks_without_due_times_add_no_urgency():
    st = at_now(*waiting("pick", 3, 6, "P"))
    assert disp().urgency(st, list(st.waiting)) == 0.0
    assert "due soon" not in disp().choose(st, w07, everything_open).reason


def test_due_soon_shows_in_the_reason():
    st = at_now(due_in(15, "P01"), due_in(60, "P02"))
    reason = disp().choose(st, w07, everything_open).reason
    assert reason.startswith("Pick · 2 waiting · oldest 0 min · 1 due soon · P ")


def test_a_task_whose_truck_has_left_adds_no_urgency():
    gone = task("P01", ("A01",), created_ms=0, due_ms=NOW - 1)  # its truck left a moment ago
    assert disp().urgency(at_now(gone), [gone]) == 0.0
    assert "due soon" not in disp().choose(at_now(gone), w07, everything_open).reason
