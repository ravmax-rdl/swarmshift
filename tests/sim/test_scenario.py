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
    p.write_text(yaml.safe_dump(raw))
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
    p.write_text(yaml.safe_dump({**raw, "layout": TINY_2_AISLE}))
    with pytest.raises(ValueError, match=message):
        load_scenario(p)


def test_free_reserve_must_fit_the_floor(tmp_path):
    inbound = {**FULL["inbound"], "reserve_free": 5}  # tiny-docks: 2 locations x 2 positions
    with pytest.raises(ValueError, match="reserve_free 5 is more than the 4 reserve positions"):
        load_scenario(write(tmp_path, inbound=inbound))
