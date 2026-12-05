from pathlib import Path

from support import docks_layout, estimator, state, task

from swarmshift.floor.layout import load_layout
from swarmshift.observe.state import ObservedState
from swarmshift.policies.swarmshift.overflow import OverflowPlacer

BOTH = ("A01.s02", "A02.s02")  # tiny-docks: one overflow slot per aisle
A02_SKU = "S0015"  # its face is A02.s02; ST1 sits in front of A01


def placer(layout=None, congestion_s=30.0):
    layout = layout or docks_layout()
    return OverflowPlacer(layout, estimator(layout), congestion_s)


def floor(free=BOTH, occupancy=None, waiting=()) -> ObservedState:
    st = state(*waiting, occupancy=occupancy)
    return ObservedState(
        now_ms=0, waiting=st.waiting, occupancy=st.occupancy, free_overflow=tuple(free)
    )


def test_feeding_a_face_from_overflow_costs_the_drive_between_lanes():
    est = estimator(docks_layout())
    assert est.feed_s("A02.s02", "A02.s00") == 0  # before the face in A02's lane: one pass
    assert est.feed_s("A02.s02", "A02.s02") == 0  # the overflow position above the face
    assert est.feed_s("A02.s02", "A02.s04") == 9.0  # after it: round from A02.f to A02.b, 18 m
    assert est.feed_s("A01.s02", "A02.s02") == 1.5  # A01.b to A02.b, 3 m at 2 m/s


def test_quiet_floor_keeps_the_pallet_in_one_slot_near_its_face():
    placed = placer().place(floor(), A02_SKU, "ST1")
    assert (placed.slots, placed.rule) == (("A02.s02",), "larder")
    assert placed.reason == "larder by A02: saves 2 s a replenishment, risk 0 s"


def test_busy_larder_aisle_splits_the_pallet_across_two_quiet_aisles():
    busy = floor(occupancy={"A02": 2}, waiting=[task("T1", aisles=("A02",))])  # load 3
    placed = placer().place(busy, A02_SKU, "ST1")
    assert (placed.slots, placed.rule) == (("A01.s02", "A02.s02"), "scatter")
    assert placed.reason == "scatter: A02 is busy (load 3, risk 90 s > 2 s saved) · A01 and A02"


def test_one_free_slot_means_larder():
    busy = floor(free=("A02.s02",), occupancy={"A02": 3})
    assert placer().place(busy, A02_SKU, "ST1").slots == ("A02.s02",)
    assert placer().place(floor(free=()), A02_SKU, "ST1") is None


def test_never_splits_within_one_aisle():
    layout = load_layout(Path("data/layouts/scenario-warehouse.yaml"))
    free = [s for s in layout.overflow if s.startswith("A05.")]
    sku = next(f.sku for f in layout.faces.values() if f.aisle == "A05")
    placed = placer(layout).place(floor(free=free, occupancy={"A05": 4}), sku, "ST1")
    assert placed.rule == "larder" and len(placed.slots) == 1
