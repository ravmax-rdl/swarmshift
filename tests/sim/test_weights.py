from pathlib import Path

from support import bare_world

from swarmshift.floor.layout import load_layout
from swarmshift.sim.weights import is_heavy, unit_weights
from swarmshift.sim.work import CountTask, PickLine, PickTask, PutawayTask, ReplenishTask

KG, SHARES = (0.5, 2.0, 8.0), (0.6, 0.3, 0.1)
SKUS = sorted(load_layout(Path("data/layouts/scenario-warehouse.yaml")).faces)


def test_weights_are_the_same_for_every_run():
    assert unit_weights(SKUS, KG, SHARES) == unit_weights(list(reversed(SKUS)), KG, SHARES)
    small = unit_weights(SKUS[:10], KG, SHARES)
    assert small == {s: w for s, w in unit_weights(SKUS, KG, SHARES).items() if s in small}


def test_weights_follow_the_shares():
    weights = list(unit_weights(SKUS, KG, SHARES).values())
    for kg, share in zip(KG, SHARES, strict=True):
        assert abs(weights.count(kg) / len(weights) - share) < 0.02


def lines(*pairs):
    return tuple(PickLine(sku=s, slot="A01.s00", aisle="A01", units=u) for s, u in pairs)


def test_pallet_tasks_are_heavy_and_light_lists_are_not():
    kg = {"S1": 0.5, "S2": 8.0}
    assert is_heavy(ReplenishTask("R1", 0, "S1", "A01.s00", "A01", "RS01"), kg, 25)
    assert is_heavy(PutawayTask("P1", 0, "ST4", "PL1", "S1"), kg, 25)
    assert not is_heavy(CountTask("C1", 0, "A01", ("S1",)), kg, 25)
    assert not is_heavy(PickTask("T1", 0, lines(("S1", 3))), kg, 25)  # 1.5 kg
    assert not is_heavy(PickTask("T1", 0, lines(("S2", 3))), kg, 25)  # 24 kg


def test_a_list_over_25_kg_is_heavy():
    kg = {"S1": 0.5, "S2": 8.0}
    assert is_heavy(PickTask("T1", 0, lines(("S2", 3), ("S1", 3))), kg, 25)  # 25.5 kg


def test_heavy_in_row_counts_and_resets():
    w = bare_world()
    for _ in range(3):
        w.took("W01", heavy=True)
    assert w.heavy_run["W01"] == 3
    w.took("W01", heavy=False)
    assert w.heavy_run["W01"] == 0
    w.took("W01", heavy=True)
    w.rested("W01")
    assert w.heavy_run["W01"] == 0
