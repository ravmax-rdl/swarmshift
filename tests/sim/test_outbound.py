import pytest
import yaml
from test_inbound import PEOPLE, of
from test_scenario import FULL

from swarmshift.sim.engine import RunSpec, run
from swarmshift.sim.outbound import Outbound, departure_for

DEPARTURES = [(9_000, 14_400), (21_600, 27_000)]  # (orders until, depart), s from 06:00


def test_order_takes_the_first_truck_whose_cutoff_is_later():
    assert departure_for(8_999.999, DEPARTURES) == 14_400  # 08:29:59.999 -> the 10:00 truck
    assert departure_for(9_000, DEPARTURES) == 27_000  # 08:30 -> the 13:30 truck
    assert departure_for(21_600, DEPARTURES) is None  # 12:00 -> no truck this shift


def outbound(*orders):
    out = Outbound(pallet_orders=8, close_lead_s=1_800)
    for o in orders:
        out.expect(o, "D1", 14_400)
    return out


def test_pallet_closes_at_eight_orders():
    orders = [f"T{i:04d}" for i in range(1, 9)]
    out = outbound(*orders)
    closed = [out.stage(o, "D1", 14_400, 1_000.0) for o in orders]
    assert closed[:7] == [None] * 7
    assert closed[7] == tuple(orders)


def test_partial_pallets_close_thirty_minutes_before_departure():
    out = outbound("T0001", "T0002", "T0003", "T0004")
    for o in ("T0001", "T0002", "T0003"):
        assert out.stage(o, "D1", 14_400, 1_000.0) is None
    assert out.close_due(12_600) == [("D1", 14_400, ("T0001", "T0002", "T0003"))]
    assert out.close_due(12_600) == []
    assert out.stage("T0004", "D1", 14_400, 13_000.0) == ("T0004",)  # after closing: alone


def test_order_is_on_time_only_if_loaded_before_departure():
    out = outbound("T0001", "T0002", "T0003")
    out.loaded(("T0001",), 14_399.0)
    out.loaded(("T0002",), 14_400.0)  # at the moment the truck leaves: late
    assert out.depart("D1", 14_400) == (1, 2)
    assert out.due() == 3


def test_staging_after_departure_raises_no_load():
    out = outbound("T0001")
    assert out.stage("T0001", "D1", 14_400, 14_401.0) is None
    assert out.close_due(14_401) == []


def outbound_log(tmp_path, people):
    raw = {k: v for k, v in FULL.items() if k not in ("replenish", "inbound", "counts")}
    raw["people"] = people
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return run(RunSpec(scenario=path)).log


def test_departure_cancels_unassigned_loads(tmp_path):
    no_forklift_driver = [p for p in PEOPLE if p["role"] != "forklift"]
    log = outbound_log(tmp_path, no_forklift_driver)
    departs = of(log, "truck_depart")
    assert [(e.t, e.dock, e.orders_on_time) for e in departs] == [(2_700_000, "D1", 0)]
    loads = of(log, "task_created", cls="load")
    assert loads and all(e.due == 2_700_000 and e.dock == "D1" for e in loads)
    cancelled = of(log, "task_cancelled", reason="truck departed")
    assert sorted(e.task for e in cancelled) == sorted(e.task for e in loads)
    s = log.summary
    assert (s.orders_on_time, s.orders_late) == (0, s.orders_due) and s.orders_due > 0


@pytest.fixture
def loaded_log(tmp_path):
    return outbound_log(tmp_path, PEOPLE)


def test_picks_end_at_their_staging_lane_and_carry_their_truck(loaded_log):
    picks = of(loaded_log, "task_created", cls="pick")
    early = [e for e in picks if e.t < 1_800_000]
    assert early and all((e.due, e.dock) == (2_700_000, "D1") for e in early)
    assert all(e.due is None for e in picks if e.t >= 1_800_000)
    done = {e.task: e.t for e in of(loaded_log, "task_done")}
    first = done[early[0].task]
    moves = of(loaded_log, "move", agent="W01")
    assert any("ST1" in e.path and e.t <= first <= e.t1 for e in moves)  # done on reaching ST1
    staged_at = [e for e in moves if e.t1 == first]
    assert staged_at == [] or staged_at[0].path[-1] == "ST1"


def test_loads_put_orders_on_the_truck_in_time(loaded_log):
    s = loaded_log.summary
    assert s.orders_on_time > 0 and s.orders_on_time + s.orders_late == s.orders_due
    handles = [(e.agent, e.action, e.node) for e in of(loaded_log, "handle", action="load")]
    assert handles and all(h == ("FL1", "load", "D1") for h in handles)  # onto the truck
    kpis = of(loaded_log, "kpi")
    assert kpis[-1].orders_on_time == s.orders_on_time
