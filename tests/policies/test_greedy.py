from support import ctx, person, state, task

from swarmshift.policies.greedy import GreedyPolicy


def test_greedy_takes_the_nearest_list_not_the_oldest():
    st = state(task("T0001", ("A02",), created_ms=0), task("T0002", ("A01",), created_ms=60_000))
    c = GreedyPolicy(ctx()).choose(st, person(node="depot"))
    assert c.task_id == "T0002"
    assert c.reason == "Greedy · nearest pick task · 5 s away (first aisle A01)"
    assert c.scores == {"travel_s": 5.0}


def test_greedy_ties_go_to_the_oldest_then_the_lowest_id():
    st = state(
        task("T0003", created_ms=10), task("T0002", created_ms=5), task("T0001", created_ms=5)
    )
    assert GreedyPolicy(ctx()).choose(st, person()).task_id == "T0001"


def test_greedy_ignores_role_but_not_licences():
    st = state(task("T0001"))
    counter = person(role="count", licences=("pick", "count"))
    assert GreedyPolicy(ctx()).choose(st, counter).task_id == "T0001"
    assert GreedyPolicy(ctx()).choose(st, person(role="count", licences=("count",))) is None


def test_greedy_takes_nearest_task_across_classes():
    driver = person("W25", role="reach", licences=("pick", "reach"))
    st = state(
        task("T0001", ("A02",), created_ms=0),
        task("RP0001", ("A01",), cls="replenish", start="A01.f", vehicle="reach_truck"),
        vehicles_free={"reach_truck": 1},
    )
    c = GreedyPolicy(ctx()).choose(st, driver)
    assert c.task_id == "RP0001"
    assert c.scores == {"travel_s": 2.5}  # 5 m from the depot at 2.0 m/s
