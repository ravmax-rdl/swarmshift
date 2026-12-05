from pathlib import Path

import pytest

from swarmshift.floor.layout import load_layout

TINY = Path("data/layouts/tiny-2-aisle.yaml")
FULL = Path("data/layouts/scenario-warehouse.yaml")


def test_tiny_counts_and_faces():
    lay = load_layout(TINY)
    assert [a.id for a in lay.aisles] == ["A01", "A02"]
    assert all(len(a.slots) == 5 for a in lay.aisles)
    assert len(lay.faces) == 20
    assert (lay.faces["S0001"].slot, lay.faces["S0001"].side) == ("A01.s00", "L")
    assert (lay.faces["S0020"].slot, lay.faces["S0020"].side) == ("A02.s04", "R")


def test_alternating_direction():
    a1, a2 = load_layout(TINY).aisles
    assert (a1.entry, a1.exit, a1.slots[0]) == ("A01.f", "A01.b", "A01.s00")
    assert (a2.entry, a2.exit, a2.slots[0]) == ("A02.b", "A02.f", "A02.s04")


def test_open_path_uses_side_corridor_not_lanes():
    lay = load_layout(TINY)
    p = lay.shortest_open_path("depot", "A02.b")
    assert p == ["depot", "W.f", "W.b", "A01.b", "A02.b"]
    assert lay.path_length_m(p) == pytest.approx(20.0)
    around = lay.shortest_open_path("A01.f", "A01.b")
    assert around == ["A01.f", "W.f", "W.b", "A01.b"]
    assert not any(n.endswith(tuple(f".s{i:02d}" for i in range(5))) for n in around)


def test_full_layout_has_4000_faces():
    lay = load_layout(FULL)
    assert len(lay.aisles) == 20 and len(lay.aisles[0].slots) == 25
    assert len(lay.faces) == 4000
    assert lay.aisles[19].entry == "A20.b"


TINY_DOCKS = Path("data/layouts/tiny-docks.yaml")


def test_tiny_layout_has_no_dock_areas():
    lay = load_layout(TINY)
    assert {n.kind for n in lay.nodes.values()} == {"slot", "end", "corridor", "depot"}
    areas = (lay.docks, lay.staging, lay.parking, lay.reserve, lay.overflow)
    assert areas == ([], {}, None, [], [])


def test_docks_staging_and_parking_are_on_the_open_graph():
    lay = load_layout(FULL)
    assert lay.docks == [f"D{k}" for k in range(1, 7)]
    assert lay.staging == {f"D{k}": f"ST{k}" for k in range(1, 7)}
    assert lay.parking == "PK"
    assert len(lay.reserve) == 40 and lay.reserve_positions == 4
    for a, b in [("D1", "PK"), ("ST3", "A05.f"), ("D6", "RS40"), ("depot", "RS01")]:
        path = lay.shortest_open_path(a, b)
        assert path[0] == a and path[-1] == b
        assert not any(lay.nodes[n].kind == "slot" for n in path)
    kinds = {lay.nodes[n].kind for n in ("D1", "ST1", "PK", "RS01")}
    assert kinds == {"dock", "staging", "parking", "reserve"}


def test_docks_sit_in_front_of_the_floor_and_reserve_beside_it():
    lay = load_layout(FULL)
    assert lay.nodes["ST1"].y_m == -4.0 and lay.nodes["D1"].y_m == -8.0
    assert lay.nodes["D1"].x_m == lay.nodes["ST1"].x_m
    assert lay.nodes["PK"].x_m == lay.nodes["E.f"].x_m
    assert all(lay.nodes[r].x_m == 63.0 for r in lay.reserve)
    ys = [lay.nodes[r].y_m for r in lay.reserve]
    assert ys == sorted(ys) and 0 < ys[0] and ys[-1] < lay.nodes["E.b"].y_m


def test_overflow_slots_are_evenly_spaced():
    lay = load_layout(FULL)
    assert len(lay.overflow) == 80
    assert lay.overflow[:4] == ["A01.s04", "A01.s09", "A01.s14", "A01.s19"]
    assert all(lay.nodes[s].kind == "slot" for s in lay.overflow)


def test_tiny_docks_layout():
    lay = load_layout(TINY_DOCKS)
    assert lay.docks == ["D1", "D2"] and lay.reserve == ["RS01", "RS02"]
    assert lay.overflow == ["A01.s02", "A02.s02"]
    assert lay.nodes["ST1"].x_m == lay.nodes["A01.f"].x_m
    assert lay.nodes["ST2"].x_m == lay.nodes["A02.f"].x_m


def test_log_layout_lists_overflow_slots():
    from swarmshift.sim.engine import _log_layout

    assert _log_layout(load_layout(TINY)).overflow is None
    assert _log_layout(load_layout(TINY_DOCKS)).overflow == ["A01.s02", "A02.s02"]


def test_large_layout_has_8000_faces():
    lay = load_layout(Path("data/layouts/large-40-aisle.yaml"))
    assert len(lay.aisles) == 40 and len(lay.aisles[0].slots) == 25
    assert len(lay.faces) == 8000 and len(lay.docks) == 6
    assert len(lay.reserve) == 80 and len(lay.overflow) == 160
