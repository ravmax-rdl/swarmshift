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


def test_gate_priority_backout_truck_closed_open():
    every = state(occupancy={"A03": 3}, trucks={"A03": 1}, backout={"A03"})
    assert ctl.gate(every, "A03") == "backout"
    assert ctl.gate(state(occupancy={"A03": 3}, trucks={"A03": 1}), "A03") == "truck"
    assert ctl.gate(state(occupancy={"A03": 3}), "A03") == "closed"
    assert ctl.gate(state(), "A03") == "open"


def test_truck_gate_holds_pickers_without_t_hold():
    for held_by in (state(trucks={"A03": 1}), state(backout={"A03"})):
        assert all(ctl.admit(held_by, "A03", held) > 0 for held in (0, 60_000, 10**9))


def test_a_truck_gate_moves_the_aisle_later():
    assert ctl.next_aisle(state(trucks={"A03": 1}), ("A03", "A05")) == Route(
        "A05", "A03 truck gate → A05 first"
    )
    assert ctl.next_aisle(state(trucks={"A03": 1}, occupancy={"A05": 3}), ("A03", "A05")) == Route(
        "A03", "no aisle open → wait at A03"
    )


def test_admit_truck_waits_for_observed_pickers():
    assert ctl.admit_truck(state(occupancy={"A03": 1}), "A03", 0) > 0
    assert ctl.admit_truck(state(occupancy={"A03": 1}), "A03", 10**9) > 0  # no time limit
    assert ctl.admit_truck(state(backout={"A03"}), "A03", 0) > 0
    assert ctl.admit_truck(state(occupancy={"A05": 2}), "A03", 0) == 0


def test_only_swarmshift_separates_trucks_and_backs_out():
    from support import ctx

    from swarmshift.policies.base import get_policy

    swarm = get_policy("swarmshift", ctx())
    assert (swarm.separates_trucks, swarm.backout_after_s) == (True, 90.0)
    fifo = get_policy("fifo", ctx())
    assert (fifo.separates_trucks, fifo.backout_after_s) == (False, None)
    assert fifo.admit_truck(state(occupancy={"A03": 5}), "A03", 0) == 0


def test_a_picker_held_at_a_truck_gate_detours_to_an_open_aisle():
    held = state(trucks={"A03": 1}, occupancy={"A05": 3})
    assert ctl.detour(held, "A03", ("A03", "A05", "A07")) == Route(
        "A07", "A03 truck gate → A07 first"
    )


def test_no_detour_from_an_open_gate_or_with_no_open_aisle_left():
    assert ctl.detour(state(), "A03", ("A03", "A05")) is None
    assert ctl.detour(state(occupancy={"A03": 3, "A05": 3}), "A03", ("A03", "A05")) is None
    assert ctl.detour(state(backout={"A03"}), "A03", ("A03",)) is None


def test_swarmshift_defaults_cap_at_two_and_never_hold_at_a_closed_gate():
    from swarmshift.policies.swarmshift.params import SwarmshiftParams

    p = SwarmshiftParams()
    assert (p.k_star, p.t_hold_s) == (2, 0.0)
    fresh = AisleController(p.k_star, p.t_hold_s)
    assert fresh.gate(occ(A03=2), "A03") == "closed"
    assert fresh.admit(occ(A03=2), "A03", 0) == 0  # the cap re-sequences, it never holds
