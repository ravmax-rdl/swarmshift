"""The WMS's recorded faces against the true ones (spec §5.3, scan and location errors)."""

from pathlib import Path

import numpy as np
from support import docks_layout

from swarmshift.floor.layout import load_layout
from swarmshift.sim.records import Records

FLOOR = Path("data/layouts/scenario-warehouse.yaml")


def test_five_percent_of_skus_are_swapped_in_pairs():
    layout = load_layout(FLOOR)
    r = Records(layout, 0.05, np.random.default_rng(0))
    wrong = r.wrong()
    assert len(layout.faces) == 4000 and len(wrong) == 200
    assert len({r.true(s).id for s in layout.faces}) == 4000  # a face holds one SKU
    for sku in wrong:
        partner = r.sku_at(r.recorded(sku).id)
        assert partner != sku and r.true(sku).id == r.recorded(partner).id


def test_a_floor_too_small_for_a_pair_has_no_wrong_records():
    assert Records(docks_layout(), 0.05, np.random.default_rng(0)).wrong() == ()


def test_fixing_one_face_fixes_both_records_of_its_pair():
    r = Records(docks_layout(), 0.3, np.random.default_rng(1))
    a = r.wrong()[0]
    b = r.sku_at(r.recorded(a).id)  # what a counter finds at a's recorded face
    assert r.fix_at(r.recorded(a).id) == tuple(sorted((a, b)))
    assert not r.is_wrong(a) and not r.is_wrong(b)
    assert r.recorded(a).id == r.true(a).id and r.recorded(b).id == r.true(b).id
    assert r.fix_at(r.true(a).id) == ()  # already fixed


def test_a_correct_face_fixes_nothing():
    r = Records(docks_layout(), 0.3, np.random.default_rng(1))
    right = next(s for s in sorted(docks_layout().faces) if not r.is_wrong(s))
    assert r.fix_at(r.recorded(right).id) == ()


def test_the_draw_depends_on_the_seed():
    def draw(seed):
        return Records(load_layout(FLOOR), 0.05, np.random.default_rng(seed)).wrong()

    assert draw(0) == draw(0) and draw(0) != draw(1)


def test_the_records_know_which_sku_they_place_at_a_face():
    r = Records(docks_layout(), 0.3, np.random.default_rng(1))
    a = r.wrong()[0]
    b = r.sku_at(r.recorded(a).id)
    assert r.recorded_at(r.recorded(a).id) == a  # a's record names b's true face
    r.fix_at(r.recorded(a).id)
    assert r.recorded_at(r.true(a).id) == a and r.recorded_at(r.true(b).id) == b
    assert r.recorded_at("nowhere") is None
