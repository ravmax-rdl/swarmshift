from support import ctx, person, state, task

from swarmshift.policies.base import policy_params
from swarmshift.policies.hungarian import HungarianPolicy

# W01 waits at the depot, W02 at A01's entry. TA is a one-line list in A01 (41 s of work),
# TB a one-line list in A02 (32 s). Costs: W01 gets TA 46, TB 52; W02 gets TA 41, TB 53.
# The best total is 93: W01 takes TB and W02 takes TA.
W01 = person("W01", node="depot")
W02 = person("W02", node="A01.f")
TA = task("T0001", ("A01",))
TB = task("T0002", ("A02",))


def test_hungarian_gives_the_nearer_list_to_whoever_needs_it_more():
    st = state(TA, TB, free=(W01, W02))
    c = HungarianPolicy(ctx()).choose(st, W01)
    assert c.task_id == TB.id  # greedy would give W01 the list 5 s away, TA
    assert c.reason == "Hungarian · 2 free × 2 waiting · cost 52 s (20 travel + 32 work)"
    assert c.scores == {
        "cost": 52.0,
        "travel_s": 20.0,
        "task_s": 32.0,
        "late_min": 0.0,
        "late_if_left_min": 0.0,
        "free": 2.0,
        "waiting": 2.0,
    }
    assert HungarianPolicy(ctx()).choose(st, W02).task_id == TA.id


def test_an_unlicensed_pair_is_never_assigned():
    counter = person("W01", role="count", licences=("count",))
    st = state(TA, free=(counter, W02))
    assert HungarianPolicy(ctx()).choose(st, counter) is None
    assert HungarianPolicy(ctx()).choose(st, W02).task_id == TA.id


def test_more_people_than_tasks_leaves_someone_waiting():
    st = state(TA, free=(W01, W02))
    assert HungarianPolicy(ctx()).choose(st, W01) is None
    assert HungarianPolicy(ctx()).choose(st, W02).task_id == TA.id


def test_the_asking_person_is_solved_for_even_if_free_omits_them():
    assert HungarianPolicy(ctx()).choose(state(TA), W01).task_id == TA.id


def test_hungarian_parameters():
    assert policy_params("hungarian") == {"w_late_s_per_min": 60.0, "postpone_s": 300.0}


def test_hungarian_never_assigns_vehicle_work_with_no_vehicle_free():
    driver = person("W25", role="reach", licences=("pick", "reach"))
    rp = task("RP0001", ("A01",), cls="replenish", start="A01.f", vehicle="reach_truck")
    pol = HungarianPolicy(ctx())
    assert pol.choose(state(rp, free=[driver]), driver) is None
    pick = task("T0001", ("A02",))
    assert pol.choose(state(rp, pick, free=[driver]), driver).task_id == "T0001"


def test_hungarian_prefers_the_task_that_would_be_late():
    # Alone, W01 takes TA (46 s) over TB (52 s), until TB is due a minute from now:
    # left for later it would be late, done now it is not.
    assert HungarianPolicy(ctx()).choose(state(TA, TB, free=(W01,)), W01).task_id == TA.id
    tb_due = task("T0002", ("A02",), due_ms=60_000)
    c = HungarianPolicy(ctx()).choose(state(TA, tb_due, free=(W01,)), W01)
    assert c.task_id == tb_due.id
    assert c.scores["late_min"] == 0.0


def test_a_task_due_later_than_the_horizon_changes_nothing():
    far = task("T0002", ("A02",), due_ms=3_600_000)
    assert HungarianPolicy(ctx()).choose(state(TA, far, free=(W01,)), W01).task_id == TA.id


def test_a_task_whose_truck_has_left_is_not_favoured():
    # TB's truck left at 60 s; at 120 s doing TB can no longer save it, so W01 takes TA.
    gone = task("T0002", ("A02",), due_ms=60_000)
    c = HungarianPolicy(ctx()).choose(state(TA, gone, free=(W01,), now_ms=120_000), W01)
    assert c.task_id == TA.id
