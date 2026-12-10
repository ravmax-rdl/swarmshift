from pathlib import Path

import pytest
from pydantic import ValidationError
from support import tiny_layout

from swarmshift.demand.orders import generate_orders, sku_weights, velocity_order
from swarmshift.demand.profile import DemandProfile
from swarmshift.sim.rng import Streams
from swarmshift.sim.scenario import OrderSpec, load_scenario

TINY = Path("data/scenarios/tiny.yaml")
SEEDS = range(20)


def profile(skus=None, sizes=None, intraday=(1.0,)) -> DemandProfile:
    return DemandProfile(
        source={},
        skus=skus or [(f"{10000 + i}", 100 - i) for i in range(40)],
        lines_per_order=sizes or {1: 1, 2: 1, 3: 1},
        intraday=list(intraday),
        orders=3,
    )


def scenario(lines_per_hour=1200, surges=()):
    base = load_scenario(TINY)
    orders = OrderSpec(lines_per_hour=lines_per_hour, demand=Path("p.json"), surges=list(surges))
    return base.model_copy(update={"orders": orders})


def orders(seed=0, prof=None, trolley=20, pct=100, **spec):
    prof = prof or profile()
    return generate_orders(scenario(**spec), tiny_layout(), Streams(seed), prof, trolley, pct)


def total_lines(**kw):
    return sum(len(t.lines) for seed in SEEDS for t in orders(seed, **kw)) / len(SEEDS)


def test_velocity_order_puts_front_slots_first():
    layout = tiny_layout()
    order = velocity_order(layout)
    faces = [layout.faces[s] for s in order]
    keys = [(int(f.slot.split(".s")[1]), f.aisle, f.side, f.level) for f in faces]
    assert keys == sorted(keys) and sorted(order) == sorted(layout.faces)
    assert faces[0].slot == "A01.s00" and faces[-1].slot.endswith(f".s{keys[-1][0]:02d}")


def test_weights_stretch_over_more_skus_than_codes():
    layout = tiny_layout()
    n = len(layout.faces)  # 20 faces against 5 codes: each code covers 4 faces in a row
    few = profile(skus=[("A", 50), ("B", 40), ("C", 30), ("D", 20), ("E", 10)])
    weights = sku_weights(layout, few)
    assert [weights[s] for s in velocity_order(layout)] == [
        [50, 40, 30, 20, 10][p * 5 // n] for p in range(n)
    ]
    many = sku_weights(layout, profile())  # 40 codes: the first 20 counts, in order
    assert [many[s] for s in velocity_order(layout)] == [100 - i for i in range(n)]


def test_lines_per_order_never_exceed_the_trolley():
    prof = profile(sizes={1: 10, 5: 10, 30: 80})
    sizes = {len(t.lines) for seed in range(5) for t in orders(seed, prof=prof)}
    assert sizes == {1, 5}
    for t in orders(0, prof=prof):
        assert len({ln.sku for ln in t.lines}) == len(t.lines)


def test_expected_lines_match_lines_per_hour():
    assert total_lines() == pytest.approx(1200, rel=0.03)


def test_arrivals_follow_the_intraday_shape():
    prof = profile(intraday=(0.8, 0.2))
    times = [t.created_s for seed in SEEDS for t in orders(seed, prof=prof)]
    assert sum(1 for t in times if t < 1800) / len(times) == pytest.approx(0.8, abs=0.02)


def test_surge_adds_its_share_in_its_window():
    surge = {"from": "06:20", "minutes": 20, "factor": 2.0}
    times = [t.created_s for seed in SEEDS for t in orders(seed, surges=[surge])]
    inside = sum(1 for t in times if 1200 <= t < 2400) / len(times)
    assert inside == pytest.approx(40 / 80, abs=0.02)  # 20 min at 2x against 40 at 1x
    assert total_lines(surges=[surge]) == pytest.approx(1200 * 80 / 60, rel=0.03)


def test_a_surge_past_the_shift_end_is_cut():
    surge = {"from": "06:50", "minutes": 60, "factor": 3.0}
    times = [t.created_s for seed in SEEDS for t in orders(seed, surges=[surge])]
    assert max(times) < 3600
    assert sum(1 for t in times if t >= 3000) / len(times) == pytest.approx(30 / 80, abs=0.02)


def test_orders_pct_scales_the_profile():
    assert total_lines(pct=150) == pytest.approx(1800, rel=0.03)


def test_arrivals_are_whole_milliseconds_and_ordered():
    times = [t.created_s for t in orders(3)]
    assert times == sorted(times) and all(round(t, 3) == t for t in times)
    assert [t.id for t in orders(3)][:2] == ["T0001", "T0002"]


def test_tiny_still_uses_the_old_generator():
    from swarmshift.log.writer import read_log
    from swarmshift.sim.engine import RunSpec, run

    def created(log):
        return [e for e in log.events if e.type == "task_created"]

    assert load_scenario(TINY).orders.demand is None
    golden = read_log(Path("tests/golden/tiny-fifo-0.json.gz"))
    assert created(run(RunSpec(scenario=TINY)).log) == created(golden)


def test_orders_need_lines_per_order_or_a_profile():
    with pytest.raises(ValidationError, match="lines_per_order or demand"):
        OrderSpec(lines_per_hour=100)
    with pytest.raises(ValidationError, match="surges need a demand profile"):
        OrderSpec(
            lines_per_hour=100,
            lines_per_order=(1, 3),
            surges=[{"from": "07:00", "minutes": 10, "factor": 2}],
        )
    with pytest.raises(ValidationError):
        OrderSpec(
            lines_per_hour=100,
            demand=Path("p.json"),
            surges=[{"from": "07:00", "minutes": 0, "factor": 2}],
        )


def test_peak_and_spike_draw_from_the_profile():
    peak = load_scenario(Path("data/scenarios/peak.yaml"))
    spike = load_scenario(Path("data/scenarios/spike.yaml"))
    assert peak.orders.demand == Path("data/demand/uci-online-retail-ii.json").resolve()
    assert peak.orders.surges == [] and spike.orders.demand == peak.orders.demand
    [s] = spike.orders.surges
    assert (s.from_, s.minutes, s.factor) == ("10:30", 60, 1.6)
    assert spike.model_copy(update={"orders": peak.orders, "name": "peak"}) == peak
