import numpy as np
from support import estimator, person, state, task

from swarmshift.policies.swarmshift.dispatcher import Dispatcher
from swarmshift.policies.swarmshift.params import SwarmshiftParams

NOW = 1_800_000
open_all = lambda aisle: True  # noqa: E731
REACH = {"reach_truck": 1}


def disp():
    return Dispatcher(SwarmshiftParams(), np.random.default_rng(0), estimator())


def pallets(n):
    return [
        task(f"R{i:02d}", cls="replenish", vehicle="reach_truck", heavy=True, created_ms=i)
        for i in range(n)
    ]


def test_after_three_heavy_a_light_task_is_offered():
    st = state(*pallets(12), task("P01", created_ms=NOW - 60_000), now_ms=NOW, vehicles_free=REACH)
    fresh = person("W25", role="reach", licences=("reach", "pick"))
    tired = person("W25", role="reach", licences=("reach", "pick"), heavy_in_row=3)
    assert disp().choose(st, fresh, open_all).task_id == "R00"
    c = disp().choose(st, tired, open_all)
    assert c.task_id == "P01" and c.reason.endswith(" · fairness: 3 heavy in a row")


def test_a_reach_only_driver_still_gets_pallet_work():
    st = state(*pallets(2), now_ms=NOW, vehicles_free=REACH)
    driver = person("W27", role="reach", licences=("reach",), heavy_in_row=7)
    c = disp().choose(st, driver, open_all)
    assert c.task_id == "R00" and "fairness" not in c.reason


def test_no_heavy_task_that_would_end_after_the_shift():
    end = NOW + 60_000  # a pallet task takes longer than a minute
    st = state(*pallets(12), task("P01"), now_ms=NOW, vehicles_free=REACH, shift_end_ms=end)
    driver = person("W25", role="reach", licences=("reach", "pick"))
    c = disp().choose(st, driver, open_all)
    assert c.task_id == "P01" and c.reason.endswith(" · fairness: shift ends soon")
    only_heavy = state(*pallets(2), now_ms=NOW, vehicles_free=REACH, shift_end_ms=end)
    assert disp().choose(only_heavy, driver, open_all).task_id == "R00"
