"""Vehicle breakdowns, reported two minutes late (spec §5.3, §5.4)."""

from test_vehicles import pool

from swarmshift.log.models import VehicleEvent


def states(w, vid="RT1"):
    return [(e.t, e.state) for e in w._events if isinstance(e, VehicleEvent) and e.vehicle == vid]


def test_a_parked_vehicle_breaks_down_and_is_reported_two_minutes_later():
    env, w, p = pool(("RT1", "reach_truck"))
    p.strike(p.vehicles[0])
    assert states(w) == [(0, "down")]
    assert p.free_count("reach_truck") == 1  # the system hasn't heard yet
    assert p.reserve("reach_truck") is None  # but nobody can take it
    env.run(until=200)
    assert states(w) == [(0, "down"), (120_000, "reported_down")]
    assert p.free_count("reach_truck") == 0


def test_a_vehicle_in_use_breaks_down_when_its_driver_parks_it():
    env, w, p = pool(("RT1", "reach_truck"))
    v = p.reserve("reach_truck")
    p.take(v, "W02")
    p.strike(v)
    assert states(w) == [(0, "taken")]
    env.run(until=50)
    p.park(v)
    env.run(until=200)
    assert states(w) == [
        (0, "taken"),
        (50_000, "parked"),
        (50_000, "down"),
        (170_000, "reported_down"),
    ]


def test_a_down_vehicle_is_not_idle_in_kpi_1():
    env, w, p = pool(("RT1", "reach_truck"))
    seen = []
    p.on_change = lambda vid, free: seen.append((vid, free))
    p.strike(p.vehicles[0])
    p.repair(p.vehicles[0])
    assert seen == [("RT1", False), ("RT1", True)]


def test_repair_brings_it_back_before_any_report():
    env, w, p = pool(("RT1", "reach_truck"))
    v = p.vehicles[0]
    p.strike(v)
    env.run(until=10)
    freed = p.freed()
    p.repair(v)
    env.run(until=200)
    assert states(w) == [(0, "down"), (10_000, "up")]
    assert freed.triggered and p.free_count("reach_truck") == 1 and p.reserve("reach_truck") is v


def test_a_failing_vehicle_repaired_before_it_is_parked_never_goes_down():
    env, w, p = pool(("RT1", "reach_truck"))
    v = p.reserve("reach_truck")
    p.take(v, "W02")
    p.strike(v)
    p.repair(v)
    p.park(v)
    assert states(w) == [(0, "taken"), (0, "parked")] and v.up


# --- in a run ------------------------------------------------------------------------------


def breakdown_log(tmp_path, frm, until):
    import yaml
    from test_scenario import FULL

    from swarmshift.sim.engine import RunSpec, run

    raw = {k: v for k, v in FULL.items() if k not in ("inbound", "outbound", "counts")}
    raw["orders"] = {"lines_per_hour": 240, "lines_per_order": [1, 3]}  # replenishments
    raw["breakdowns"] = [{"vehicle": "RT1", "from": frm, "until": until}]
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return run(RunSpec(scenario=path)).log


def rt1(log):
    return [(e.t, e.state) for e in log.events if e.type == "vehicle" and e.vehicle == "RT1"]


def test_a_parked_vehicle_goes_down_at_once_in_a_run(tmp_path):
    log = breakdown_log(tmp_path, "06:05", "06:20")
    assert [s for s in rt1(log) if s[1] != "taken" and s[1] != "parked"] == [
        (300_000, "down"),
        (420_000, "reported_down"),
        (1_200_000, "up"),
    ]


def test_the_only_reach_truck_down_with_its_only_driver_mid_task(tmp_path):
    log = breakdown_log(tmp_path, "06:20", "06:40")  # RT1 is in use at 06:20
    states = rt1(log)
    down = next(t for t, s in states if s == "down")
    assert down > 1_200_000 and (down, "parked") in states  # down when its driver parked it
    reported = next(t for t, s in states if s == "reported_down")
    assert reported == down + 120_000
    up = next(t for t, s in states if s == "up")
    assert up == 2_400_000
    # Before the report it still looked free, so the driver got reach work and waited for it.
    assigned = [e for e in log.events if e.type == "assign" and e.agent == "W02"]
    assert any(down <= a.t < reported for a in assigned)
    waits = [e for e in log.events if e.type == "wait" and e.reason == "vehicle"]
    assert [(w.t, w.t1) for w in waits] == [(down, up)]
    handles = [e for e in log.events if e.type == "handle" and e.agent == "RT1"]
    assert not [h for h in handles if down <= h.t < up]
    # The repair brings it back, and the work resumes on it.
    assert any(s == "taken" and t >= up for t, s in states)
    assert any(h.t >= up for h in handles)


def walking_to(fleet, until_repair=None):
    """W02 walks from the depot to take RT1, which breaks down on the way."""
    from support import bare_world

    from swarmshift.kpi.counters import KpiCounters
    from swarmshift.log.track import Track
    from swarmshift.sim.engine import _vehicle_pool
    from swarmshift.sim.motion import Mover
    from swarmshift.sim.people import collect
    from swarmshift.sim.scenario import PersonSpec

    w = bare_world()
    w.kpi = KpiCounters({}, vehicles=dict(fleet))
    w.pool = _vehicle_pool(w, fleet)
    driver = PersonSpec(id="W02", licences=["reach"], role="reach", group="permanent")
    foot = Mover(w.env, w.layout, w.lanes, Track(w.writer, "W02"), 1.0, "depot")
    rt1 = w.pool.reserve("reach_truck")
    taking = w.env.process(collect(w, driver, foot, "reach_truck", rt1))
    w.env.run(until=1)
    w.pool.strike(rt1)
    if until_repair is not None:
        w.env.run(until=until_repair)
        w.pool.repair(rt1)
    w.env.run()
    foot.close(w.env.now)
    return w, taking.value


def test_a_vehicle_that_breaks_while_its_driver_walks_over_is_swapped():
    _, taken = walking_to([("RT1", "reach_truck"), ("RT2", "reach_truck")])
    assert taken.id == "RT2" and taken.up


def test_with_no_other_vehicle_the_driver_waits_for_the_repair():
    w, taken = walking_to([("RT1", "reach_truck")], until_repair=600)
    assert taken.id == "RT1" and taken.up
    waits = [e for e in w.writer._events if e.type == "wait" and e.agent == "W02"]
    assert [(e.reason, e.t1) for e in waits] == [("vehicle", 600_000)]


def test_striking_a_vehicle_that_is_already_down_changes_nothing():
    env, w, p = pool(("RT1", "reach_truck"))
    p.strike(p.vehicles[0])
    env.run(until=10)
    p.strike(p.vehicles[0])
    env.run(until=200)
    assert states(w) == [(0, "down"), (120_000, "reported_down")]
