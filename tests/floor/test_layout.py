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
