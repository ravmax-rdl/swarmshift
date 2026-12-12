from pathlib import Path

import pytest
import yaml

from swarmshift.sim.rng import Streams
from swarmshift.sim.scenario import load_scenario

TINY = Path("data/scenarios/tiny.yaml")

FULL = {
    "name": "t",
    "layout": str(Path("data/layouts/tiny-docks.yaml").resolve()),
    "assumptions": str(Path("data/assumptions.yaml").resolve()),
    "shift": {"start": "06:00", "length_s": 3600},
    "people": [
        {"id": "W01", "licences": ["pick"], "role": "pick", "group": "permanent"},
        {"id": "W02", "licences": ["reach"], "role": "reach", "group": "permanent"},
    ],
    "orders": {"lines_per_hour": 60, "lines_per_order": [1, 3]},
    "vehicles": {"reach_truck": 1, "forklift": 1},
    "replenish": {"face_capacity_units": 4, "replenish_at_units": 1},
    "inbound": {
        "first": "06:10",
        "every_min": 60,
        "last": "06:10",
        "pallets": 3,
        "docks": ["D2"],
        "reserve_free": 2,
    },
    "outbound": {"docks": ["D1"], "departures": [{"depart": "06:45", "orders_until": "06:30"}]},
    "counts": {"sweep": True},
}


def write(tmp_path, **changes):
    raw = {**FULL, **changes}
    p = tmp_path / "s.yaml"
    p.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return p


def test_tiny_scenario_has_no_new_work():
    s = load_scenario(TINY)
    assert (s.vehicles, s.replenish, s.inbound, s.outbound, s.counts) == (None,) * 5


def test_full_scenario_loads_every_section(tmp_path):
    s = load_scenario(write(tmp_path))
    assert (s.vehicles.reach_truck, s.vehicles.forklift) == (1, 1)
    assert s.inbound.docks == ["D2"] and s.inbound.reserve_free == 2
    assert s.at_s(s.outbound.departures[0].depart) == 45 * 60
    assert s.at_s("06:30") == 1800


def test_departure_must_follow_its_cutoff(tmp_path):
    late = {"docks": ["D1"], "departures": [{"depart": "06:30", "orders_until": "06:45"}]}
    with pytest.raises(ValueError, match="06:30.*06:45"):
        load_scenario(write(tmp_path, outbound=late))


def test_departure_must_be_inside_the_shift(tmp_path):
    after = {"docks": ["D1"], "departures": [{"depart": "07:30", "orders_until": "06:30"}]}
    with pytest.raises(ValueError, match="07:30"):
        load_scenario(write(tmp_path, outbound=after))


def test_dock_must_exist_in_the_layout(tmp_path):
    bad = {**FULL["outbound"], "docks": ["D9"]}
    with pytest.raises(ValueError, match="D9.*tiny-docks"):
        load_scenario(write(tmp_path, outbound=bad))


def test_inbound_and_outbound_docks_must_not_overlap(tmp_path):
    with pytest.raises(ValueError, match="D1"):
        load_scenario(write(tmp_path, inbound={**FULL["inbound"], "docks": ["D1"]}))


def test_role_must_be_held_as_a_licence(tmp_path):
    people = [{"id": "W01", "licences": ["pick"], "role": "reach", "group": "permanent"}]
    with pytest.raises(ValueError, match="W01.*reach"):
        load_scenario(write(tmp_path, people=people))


def test_reorder_level_must_be_below_capacity(tmp_path):
    with pytest.raises(ValueError, match="replenish_at_units"):
        load_scenario(
            write(tmp_path, replenish={"face_capacity_units": 4, "replenish_at_units": 4})
        )


def test_new_streams_leave_the_old_ones_unchanged():
    s = Streams(0)
    assert float(s.arrivals.exponential(1.0)) == 3.2935277908098275
    assert float(s.ties.random()) == 0.6529725757834846
    assert {"stock", "quantities", "routes", "inbound"} <= set(vars(s))


TINY_2_AISLE = str(Path("data/layouts/tiny-2-aisle.yaml").resolve())
FLOORLESS = ("vehicles", "replenish", "inbound", "outbound", "counts")


@pytest.mark.parametrize(
    ("section", "message"),
    [
        ("vehicles", "vehicles: layout 'tiny-2-aisle' has no parking area"),
        ("replenish", "replenish: layout 'tiny-2-aisle' has no bulk reserve"),
    ],
)
def test_work_that_needs_an_area_the_floor_lacks_is_refused(tmp_path, section, message):
    raw = {k: v for k, v in FULL.items() if k not in FLOORLESS or k == section}
    p = tmp_path / "s.yaml"
    p.write_text(yaml.safe_dump({**raw, "layout": TINY_2_AISLE}), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_scenario(p)


def test_free_reserve_must_fit_the_floor(tmp_path):
    inbound = {**FULL["inbound"], "reserve_free": 5}  # tiny-docks: 2 locations x 2 positions
    with pytest.raises(ValueError, match="reserve_free 5 is more than the 4 reserve positions"):
        load_scenario(write(tmp_path, inbound=inbound))


FAULTS = {
    "absent": 0.15,
    "scans_missing": 0.2,
    "breaks": {"starts": ["06:20", "06:40"], "length_min": 10},
    "breakdowns": [{"vehicle": "RT1", "from": "06:15", "until": "06:35"}],
    "overrides": [
        {"t": "06:30", "type": "reassign", "task": "T0003", "worker": "W01"},
        {"t": "06:31", "type": "send_vehicle", "vehicle": "FL1", "to": "D2"},
    ],
}


def test_data_quality_sections_load(tmp_path):
    s = load_scenario(write(tmp_path, **FAULTS))
    assert (s.absent, s.scans_missing) == (0.15, 0.2)
    assert [s.at_s(t) for t in s.breaks.starts] == [1200, 2400] and s.breaks.length_min == 10
    down = s.breakdowns[0]
    assert (down.vehicle, s.at_s(down.from_), s.at_s(down.until)) == ("RT1", 900, 2100)
    assert [o.type for o in s.overrides] == ["reassign", "send_vehicle"]
    assert (s.overrides[0].task, s.overrides[0].worker) == ("T0003", "W01")
    assert (s.overrides[1].vehicle, s.overrides[1].to) == ("FL1", "D2")


def test_no_faults_by_default(tmp_path):
    s = load_scenario(write(tmp_path))
    assert (s.absent, s.scans_missing, s.breaks, s.breakdowns, s.overrides) == (0, 0, None, [], [])


def test_temporary_staff_hold_only_the_pick_licence(tmp_path):
    people = [{"id": "W01", "licences": ["pick", "count"], "role": "pick", "group": "temporary"}]
    with pytest.raises(ValueError, match="W01: temporary staff hold only the pick licence"):
        load_scenario(write(tmp_path, people=people))


def test_a_breakdown_names_a_vehicle_in_the_fleet(tmp_path):
    down = [{"vehicle": "RT2", "from": "06:15", "until": "06:35"}]
    with pytest.raises(ValueError, match="breakdowns: RT2 is not in the fleet"):
        load_scenario(write(tmp_path, breakdowns=down))


def test_a_breakdown_ends_after_it_starts(tmp_path):
    down = [{"vehicle": "RT1", "from": "06:35", "until": "06:15"}]
    with pytest.raises(ValueError, match="breakdowns: RT1 must be repaired after 06:35"):
        load_scenario(write(tmp_path, breakdowns=down))


@pytest.mark.parametrize(
    ("override", "message"),
    [
        (
            {"t": "06:30", "type": "reassign", "task": "T0001", "worker": "W09"},
            "overrides: worker W09 is not one of the people",
        ),
        (
            {"t": "06:30", "type": "send_vehicle", "vehicle": "RT4", "to": "D2"},
            "overrides: vehicle RT4 is not in the fleet",
        ),
        (
            {"t": "06:30", "type": "send_vehicle", "vehicle": "RT1", "to": "D7"},
            "overrides: node D7 is not on layout 'tiny-docks'",
        ),
        (
            {"t": "06:30", "type": "send_vehicle", "vehicle": "RT1", "to": "A01.s01"},
            "overrides: node A01.s01 is inside an aisle; send vehicles to the open floor",
        ),
    ],
    ids=["worker", "vehicle", "node", "slot"],
)
def test_an_override_names_a_known_worker_vehicle_and_node(tmp_path, override, message):
    with pytest.raises(ValueError, match=message):
        load_scenario(write(tmp_path, overrides=[override]))


@pytest.mark.parametrize(
    "section",
    [
        {"breaks": {"starts": ["07:15"], "length_min": 30}},
        {"breakdowns": [{"vehicle": "RT1", "from": "06:15", "until": "07:15"}]},
        {"overrides": [{"t": "07:15", "type": "reassign", "task": "T0001", "worker": "W01"}]},
    ],
    ids=["break", "breakdown", "override"],
)
def test_times_outside_the_shift_are_refused(tmp_path, section):
    with pytest.raises(ValueError, match="time 07:15 is outside the shift"):
        load_scenario(write(tmp_path, **section))


def test_at_most_twenty_overrides(tmp_path):
    many = [{"t": "06:30", "type": "reassign", "task": "T0001", "worker": "W01"}] * 21
    with pytest.raises(ValueError, match="at most 20 overrides"):
        load_scenario(write(tmp_path, overrides=many))


@pytest.mark.parametrize("field", ["absent", "scans_missing"])
def test_shares_above_half_are_refused(tmp_path, field):
    with pytest.raises(ValueError, match=field):
        load_scenario(write(tmp_path, **{field: 0.6}))


def test_new_streams_come_last_so_old_ones_stay_put():
    from swarmshift.sim.rng import STREAM_NAMES

    assert STREAM_NAMES[-2:] == ("duplicates", "mismatches")
    assert Streams(3).arrivals.random() == Streams(3).arrivals.random()


def test_breakdowns_of_one_vehicle_may_not_overlap(tmp_path):
    down = [
        {"vehicle": "RT1", "from": "06:10", "until": "06:40"},
        {"vehicle": "RT1", "from": "06:20", "until": "06:30"},
    ]
    with pytest.raises(ValueError, match="breakdowns: RT1 is already down at 06:20"):
        load_scenario(write(tmp_path, breakdowns=down))
    back_to_back = [down[0], {"vehicle": "RT1", "from": "06:40", "until": "06:50"}]
    assert len(load_scenario(write(tmp_path, breakdowns=back_to_back)).breakdowns) == 2


PEAK = Path("data/scenarios/peak.yaml").resolve()


def child(tmp_path, name="c", **fields):
    p = tmp_path / f"{name}.yaml"
    p.write_text(yaml.safe_dump({"name": name, **fields}), encoding="utf-8")
    return p


def test_a_scenario_extends_its_base(tmp_path):
    s = load_scenario(child(tmp_path, extends=str(PEAK), absent=0.15))
    assert s.name == "c" and s.absent == 0.15
    assert s.people == load_scenario(PEAK).people
    assert s.layout == load_scenario(PEAK).layout


def test_mappings_merge_and_lists_replace(tmp_path):
    down = [{"vehicle": "RT1", "from": "07:00", "until": "07:30"}]
    s = load_scenario(child(tmp_path, extends=str(PEAK), orders={"lines_per_hour": 10}))
    base = load_scenario(PEAK)
    assert s.orders.lines_per_hour == 10
    assert s.orders.lines_per_order == base.orders.lines_per_order
    base_file = child(tmp_path, "b", extends=str(PEAK), breakdowns=down)
    s2 = load_scenario(
        child(tmp_path, "c2", extends="b.yaml", breakdowns=[down[0] | {"vehicle": "RT2"}])
    )
    assert [b.vehicle for b in s2.breakdowns] == ["RT2"] and base_file.exists()


def test_paths_resolve_against_each_file(tmp_path):
    other = tmp_path / "elsewhere"
    other.mkdir()
    s = load_scenario(child(other, extends=str(PEAK), absent=0.1))
    assert s.layout == Path("data/layouts/scenario-warehouse.yaml").resolve()
    assert s.assumptions == Path("data/assumptions.yaml").resolve()


def test_a_missing_base_is_named(tmp_path):
    with pytest.raises(ValueError, match="c.yaml extends nowhere.yaml, which does not exist"):
        load_scenario(child(tmp_path, extends="nowhere.yaml"))


def test_a_cycle_is_named(tmp_path):
    child(tmp_path, "a", extends="b.yaml")
    child(tmp_path, "b", extends="a.yaml")
    with pytest.raises(ValueError, match="a.yaml -> b.yaml -> a.yaml"):
        load_scenario(tmp_path / "a.yaml")


def test_a_child_must_name_itself(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump({"extends": str(PEAK), "absent": 0.1}), encoding="utf-8")
    with pytest.raises(ValueError, match="c.yaml extends peak.yaml and must give its own name"):
        load_scenario(p)


def test_a_child_that_drops_a_worker_its_base_overrides_name_is_refused(tmp_path):
    override = [{"t": "07:00", "type": "reassign", "task": "T0001", "worker": "W34"}]
    child(tmp_path, "b", extends=str(PEAK), overrides=override)
    people = [p.model_dump() for p in load_scenario(PEAK).people if p.id != "W34"]
    with pytest.raises(ValueError, match="overrides: worker W34 is not one of the people"):
        load_scenario(child(tmp_path, extends="b.yaml", people=people))


def test_scenario_sources_lists_the_bases(tmp_path):
    from swarmshift.sim.scenario import scenario_sources

    child(tmp_path, "b", extends=str(PEAK))
    profile = Path("data/demand/uci-online-retail-ii.json").resolve()  # peak's demand
    assert scenario_sources(child(tmp_path, extends="b.yaml")) == [
        tmp_path / "b.yaml",
        PEAK,
        profile,
    ]
    assert scenario_sources(TINY) == []
