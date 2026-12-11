"""Swarmshift's lists follow what the system learns while they are out (spec §5.5)."""

from dataclasses import dataclass, replace

from support import ctx

from swarmshift.policies.base import get_policy
from swarmshift.sim.jobs import relocate
from swarmshift.sim.work import PickLine


@dataclass(frozen=True)
class F:
    id: str
    slot: str
    aisle: str


class World:
    def __init__(self, faces):
        self.faces = faces

    def face_for(self, sku):
        return self.faces[sku]


def line(sku, aisle, n=0):
    return PickLine(sku=sku, slot=f"{aisle}.s{n:02d}", aisle=aisle, face=f"{aisle}.s{n:02d}.L1")


def face(aisle, n=0):
    return F(f"{aisle}.s{n:02d}.L1", f"{aisle}.s{n:02d}", aisle)


def test_a_line_moves_to_its_new_face_and_its_aisle_joins_the_list():
    owed = {"A01": [line("S1", "A01"), line("S2", "A01", 3)], "A02": [line("S3", "A02")]}
    remaining = ["A01", "A02"]
    world = World({"S1": face("A01"), "S2": face("A05", 7), "S3": face("A02")})
    relocate(world, owed, remaining, set())
    assert remaining == ["A01", "A02", "A05"]
    assert owed["A05"] == [replace(line("S2", "A05", 7))]
    assert [ln.sku for ln in owed["A01"]] == ["S1"]


def test_an_aisle_left_with_no_lines_drops_off_and_a_searched_line_stays():
    owed = {"A01": [line("S1", "A01")], "A02": [line("S2", "A02")]}
    remaining = ["A01", "A02"]
    world = World({"S1": face("A02", 4), "S2": face("A01", 9)})
    relocate(world, owed, remaining, searched={"S2"})
    assert remaining == ["A02"]
    assert [ln.sku for ln in owed["A02"]] == ["S2", "S1"]
    assert owed["A02"][0].face == "A02.s00.L1"  # found by searching: stays where it was found


def test_only_swarmshift_keeps_its_lists_live():
    assert get_policy("swarmshift", ctx()).live_lists
    for name in ("fifo", "greedy", "hungarian"):
        assert not get_policy(name, ctx()).live_lists
