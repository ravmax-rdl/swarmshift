from pathlib import Path

import simpy
from test_motion import SUMMARY, writer

from swarmshift.floor.layout import load_layout
from swarmshift.log.models import VehicleEvent
from swarmshift.log.track import Track
from swarmshift.sim.motion import Lanes, Mover
from swarmshift.sim.vehicles import Vehicle, VehiclePool

DOCKS = Path("data/layouts/tiny-docks.yaml")


def pool(*ids_kinds):
    env = simpy.Environment()
    layout = load_layout(DOCKS)
    lanes, w = Lanes(env, layout), writer()
    vehicles = [
        Vehicle(vid, kind, Mover(env, layout, lanes, Track(w, vid), 2.0, "PK"))
        for vid, kind in ids_kinds
    ]
    return env, w, VehiclePool(env, w, vehicles, "PK")


def test_reserve_gives_lowest_free_id_and_skips_reserved():
    _, _, p = pool(("RT2", "reach_truck"), ("RT1", "reach_truck"), ("FL1", "forklift"))
    assert p.free_count("reach_truck") == 2
    first = p.reserve("reach_truck")
    assert first.id == "RT1" and p.free_count("reach_truck") == 1
    assert p.reserve("reach_truck").id == "RT2"
    assert p.reserve("reach_truck") is None and p.free_count("reach_truck") == 0
    p.release(first)
    assert p.free_count("reach_truck") == 1


def test_take_and_park_emit_vehicle_events():
    env, w, p = pool(("RT1", "reach_truck"))
    rt = p.reserve("reach_truck")
    p.take(rt, "W25")
    p.park(rt)
    events = [e for e in w.finish(SUMMARY).events if isinstance(e, VehicleEvent)]
    assert [(e.vehicle, e.state, e.driver) for e in events] == [
        ("RT1", "taken", "W25"),
        ("RT1", "parked", None),
    ]
    assert p.free_count("reach_truck") == 1


def test_freed_fires_when_a_vehicle_is_parked():
    env, _, p = pool(("RT1", "reach_truck"))
    rt = p.reserve("reach_truck")
    p.take(rt, "W25")
    freed = p.freed()
    assert not freed.triggered
    p.park(rt)
    assert freed.triggered


def test_vehicles_are_agents_in_the_header(tmp_path):
    import yaml
    from test_scenario import FULL

    from swarmshift.sim.engine import RunSpec, run

    raw = {k: v for k, v in FULL.items() if k not in ("replenish", "inbound", "outbound", "counts")}
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    log = run(RunSpec(scenario=path)).log
    vehicles = [
        (a.id, a.kind, a.start_node, a.group) for a in log.header.agents if a.licences == []
    ]
    assert vehicles == [("FL1", "forklift", "PK", None), ("RT1", "reach_truck", "PK", None)]
    assert log.summary.idle_vehicles_ms == 0  # no vehicle work waits on this floor
