import numpy as np
import pytest
import yaml
from support import docks_layout, estimator
from test_scenario import FULL

from swarmshift.sim.engine import RunSpec, run
from swarmshift.sim.stock import Stock, Storage

SKUS = ["S0001", "S0002", "S0003"]


def stock(capacity=10, reorder_at=3):
    return Stock(SKUS, capacity, reorder_at, np.random.default_rng(0))


def test_initial_stock_sits_above_the_reorder_level():
    s = stock()
    assert all(4 <= s.units(sku) <= 10 for sku in SKUS)


def test_crossing_the_reorder_level_raises_one_replenishment():
    s = stock()
    start = s.units("S0001")
    raised = [s.pick("S0001", 1) for _ in range(start)]
    assert raised.count(True) == 1
    assert raised.index(True) == start - 4  # the pick that leaves 3 units
    assert s.units("S0001") == 0  # short picks are not modelled; the face stops at 0


def test_refill_restores_capacity_and_allows_the_next():
    s = stock()
    while not s.pick("S0002", 2):
        pass
    s.refill("S0002")
    assert s.units("S0002") == 10
    raised = [s.pick("S0002", 1) for _ in range(10)]
    assert raised.count(True) == 1


def storage(free=3):
    est = estimator(docks_layout())
    return Storage(docks_layout(), free, est.metres)


def test_free_reserve_positions_are_spread_over_locations():
    st = storage(free=3)
    assert st.free_reserve() == 3
    assert st.nearest_free_reserve("ST1") == "RS01"
    st.put("RS01", "S0005")  # tiny-docks: RS01 gets 1 free position, RS02 gets 2
    assert st.free_reserve() == 2 and st.nearest_free_reserve("ST1") == "RS02"
    with pytest.raises(ValueError, match="RS01"):
        st.put("RS01", "S0006")


def test_home_reserve_location_is_deterministic():
    st = storage()
    assert st.source_for("S0001", "A01.f") == "RS01"
    assert st.source_for("S0002", "A01.f") == "RS02"
    assert st.source_for("S0003", "A01.f") == "RS01"


def test_source_prefers_the_nearest_tracked_pallet():
    st = storage()
    st.put("RS02", "S0001")
    st.put("A01.s02", "S0001")  # an overflow slot in the face's own aisle
    assert st.source_for("S0001", "A01.f") == "A01.s02"
    st.take("A01.s02", "S0001")
    assert st.source_for("S0001", "A01.f") == "RS02"
    assert st.free_overflow() == ("A01.s02", "A02.s02")


def test_a_split_pallet_feeds_two_replenishments():
    s = storage(free=0)
    for slot in ("A01.s02", "A02.s02"):
        s.claim(slot)
        s.store(slot, "S0015")
    first = s.source_for("S0015", "A02.b")
    assert first == "A02.s02"
    s.take(first, "S0015")
    assert s.source_for("S0015", "A02.b") == "A01.s02"


def test_taking_from_home_frees_nothing():
    st = storage(free=1)
    st.take("RS01", "S0001")
    assert st.free_reserve() == 1


def replenish_scenario(tmp_path, **changes):
    raw = {k: v for k, v in FULL.items() if k not in ("inbound", "outbound", "counts")}
    raw.update(changes)
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return path


@pytest.fixture
def replenish_log(tmp_path):
    return run(RunSpec(scenario=replenish_scenario(tmp_path))).log


def test_replenishment_runs_end_to_end(replenish_log):
    events = replenish_log.events
    created = [e for e in events if e.type == "task_created" and e.cls == "replenish"]
    assert created and created[0].task == "RP0001" and created[0].node in ("RS01", "RS02")
    rp = created[0]
    by = {e.type: e for e in events if getattr(e, "task", None) == rp.task}
    assert by["assign"].agent == "W02"
    taken = [e for e in events if e.type == "vehicle" and e.state == "taken"]
    assert (taken[0].vehicle, taken[0].driver) == ("RT1", "W02")
    handles = [
        (e.action, e.node, e.agent) for e in events if e.type == "handle" and e.task == rp.task
    ]
    face = docks_layout().faces[rp.sku].slot
    assert handles == [("lift", rp.node, "RT1"), ("lower", face, "RT1")]
    assert "task_done" in by
    lanes = [e for e in events if e.type == "move" and e.agent == "RT1" and face in e.path]
    assert lanes


def test_rider_at_shift_end_closes_cleanly(replenish_log):
    nodes = {n.id for n in replenish_log.header.layout.nodes}
    moves = [e for e in replenish_log.events if e.type == "move"]
    assert all(set(m.path) <= nodes for m in moves)
    states = [e.state for e in replenish_log.events if e.type == "vehicle"]
    assert states[-1] in ("taken", "parked") and states[0] == "taken"
    assert all(m.t1 <= replenish_log.header.shift_ms for m in moves)


def test_driver_parks_when_nothing_needs_the_vehicle(tmp_path):
    calm = {"face_capacity_units": 20, "replenish_at_units": 1}  # a few replenishments an hour
    log = run(RunSpec(scenario=replenish_scenario(tmp_path, replenish=calm))).log
    states = [e.state for e in log.events if e.type == "vehicle"]
    assert states[:2] == ["taken", "parked"]
    parked = next(e for e in log.events if e.type == "vehicle" and e.state == "parked")
    after = [e for e in log.events if e.type == "move" and e.agent == "W02" and e.t >= parked.t]
    assert after == [] or after[0].path[0] == "PK"  # the driver steps off at parking
