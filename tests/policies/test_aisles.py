from support import state

from swarmshift.policies.base import Route
from swarmshift.policies.swarmshift.aisles import AisleController

ctl = AisleController(k_star=3, t_hold_s=60)


def occ(**counts):
    return state(occupancy=counts)


def test_gate_closes_at_the_cap_and_opens_below_it():
    # Spec §5.5 says "closes at k*, reopens at k*-1": with whole-number counts that is one level.
    assert [ctl.gate(occ(A03=n), "A03") for n in (2, 3, 4, 2)] == [
        "open",
        "closed",
        "closed",
        "open",
    ]


def test_a_full_next_aisle_moves_later():
    # Fig 3: W12 was headed for A03, which is full, so it visits A05 first.
    assert ctl.next_aisle(occ(A03=3, A05=1), ("A03", "A05")) == Route(
        "A05", "A03 at cap 3/3 → A05 first"
    )


def test_an_open_next_aisle_keeps_the_order():
    assert ctl.next_aisle(occ(A03=2), ("A03", "A05")) == Route("A03")


def test_when_every_aisle_is_full_the_picker_heads_for_the_first():
    assert ctl.next_aisle(occ(A03=3, A05=3), ("A03", "A05")) == Route(
        "A03", "all aisles at cap → wait at A03"
    )


def test_a_hold_lasts_at_most_t_hold():
    full = occ(A03=3)
    assert [ctl.admit(full, "A03", held) for held in (0, 45_000, 60_000, 90_000)] == [
        60_000,
        15_000,
        0,
        0,
    ]
    assert ctl.admit(occ(A03=2), "A03", 0) == 0
