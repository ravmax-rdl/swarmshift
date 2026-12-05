from pathlib import Path

import pytest

from swarmshift.floor.layout import load_layout
from swarmshift.sim.rng import Streams
from swarmshift.sim.scenario import load_scenario
from swarmshift.sim.work import PickLine, generate_pick_tasks, s_shape_order

TINY = Path("data/scenarios/tiny.yaml")


def tiny_layout():
    return load_layout(load_scenario(TINY).layout)


def gen(seed, lines_per_hour=None):
    sc = load_scenario(TINY)
    if lines_per_hour is not None:
        sc = sc.model_copy(
            update={"orders": sc.orders.model_copy(update={"lines_per_hour": lines_per_hour})}
        )
    return generate_pick_tasks(sc, load_layout(sc.layout), Streams(seed))


def line(sku):
    face = tiny_layout().faces[sku]
    return PickLine(sku=sku, slot=face.slot, aisle=face.aisle)


def test_scenario_paths_resolve_relative_to_the_file():
    sc = load_scenario(TINY)
    assert sc.layout == Path("data/layouts/tiny-2-aisle.yaml").resolve()
    assert sc.assumptions == Path("data/assumptions.yaml").resolve()
    assert [p.id for p in sc.people] == ["W01", "W02", "W03"]
    assert sc.orders.lines_per_order == (1, 5)


def test_streams_are_independent():
    a, b = Streams(0), Streams(0)
    b.task_times.random(100)
    assert a.arrivals.random() == b.arrivals.random()


@pytest.mark.parametrize("seed", [-1, 1000])
def test_seed_bounds(seed):
    with pytest.raises(ValueError):
        Streams(seed)


def test_generation_is_deterministic_and_inside_shift():
    t0, t0b, t1 = gen(0), gen(0), gen(1)
    assert t0 == t0b and t0 != t1
    assert [t.id for t in t0][:3] == ["T0001", "T0002", "T0003"]
    assert all(t.created_s < 3600 and 1 <= len(t.lines) <= 5 for t in t0)
    assert all(len({ln.sku for ln in t.lines}) == len(t.lines) for t in t0)


def test_arrival_times_are_whole_milliseconds():
    assert all(round(t.created_s * 1000) == pytest.approx(t.created_s * 1000) for t in gen(0))


def test_zero_rate_gives_no_tasks():
    assert gen(0, lines_per_hour=0) == []


def test_s_shape_order():
    lines = [line("S0012"), line("S0003"), line("S0020"), line("S0001")]
    assert [ln.sku for ln in s_shape_order(lines, tiny_layout())] == [
        "S0001",
        "S0003",
        "S0020",
        "S0012",
    ]
