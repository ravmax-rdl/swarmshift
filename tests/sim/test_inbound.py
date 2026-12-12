import numpy as np
import pytest
import yaml
from support import ctx, docks_layout, estimator, state
from test_scenario import FULL

from swarmshift.policies.base import PolicyContext
from swarmshift.policies.fifo import FifoPolicy
from swarmshift.sim.engine import RunSpec, run

PEOPLE = FULL["people"] + [
    {"id": "W03", "licences": ["forklift"], "role": "forklift", "group": "permanent"}
]


def inbound_log(tmp_path, reserve_free=2, pallets=3, **spec):
    raw = {k: v for k, v in FULL.items() if k not in ("replenish", "outbound", "counts")}
    raw["people"] = PEOPLE
    raw["inbound"] = {**FULL["inbound"], "reserve_free": reserve_free, "pallets": pallets}
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return run(RunSpec(scenario=path, **spec)).log


@pytest.fixture
def log(tmp_path):
    return inbound_log(tmp_path)


def of(log, kind, **match):
    return [
        e
        for e in log.events
        if e.type == kind and all(getattr(e, k) == v for k, v in match.items())
    ]


def test_each_truck_creates_its_pallets_as_unload_tasks(log):
    assert [(e.t, e.dock, e.pallets) for e in of(log, "truck_arrive")] == [(600_000, "D2", 3)]
    unloads = of(log, "task_created", cls="unload")
    assert [(e.task, e.t, e.dock, e.node) for e in unloads] == [
        (f"UL000{i}", 600_000, "D2", "D2") for i in (1, 2, 3)
    ]
    assert all(e.sku for e in unloads)


def test_unloaded_pallet_becomes_a_putaway_at_its_staging_lane(log):
    done = {e.task: e.t for e in of(log, "task_done")}
    putaways = of(log, "task_created", cls="putaway")
    assert [(e.task, e.node) for e in putaways] == [(f"PA000{i}", "ST2") for i in (1, 2, 3)]
    unload_skus = [e.sku for e in of(log, "task_created", cls="unload")]
    assert [e.sku for e in putaways] == unload_skus
    assert putaways[0].t == done["UL0001"]
    handles = [(e.agent, e.action, e.node) for e in of(log, "handle", task="UL0001")]
    assert handles == [("FL1", "unload", "D2")]


def test_putaway_fills_reserve_before_overflow(log):
    lowered = [(e.task, e.node) for e in of(log, "handle", action="lower")]
    assert [node for _, node in lowered] == ["RS01", "RS02", "A01.s02"]


def test_no_space_cancels_the_putaway(tmp_path):
    log = inbound_log(tmp_path, reserve_free=0, pallets=3)
    lowered = [e.node for e in of(log, "handle", action="lower")]
    assert lowered == ["A01.s02", "A02.s02"]
    cancelled = of(log, "task_cancelled")
    assert [(e.task, e.reason) for e in cancelled] == [("PA0003", "no free space")]
    assert log.summary.tasks_unfinished == log.summary.tasks_created - log.summary.tasks_done - 1


def test_baseline_overflow_is_the_nearest_free_slot():
    layout = docks_layout()
    policy = FifoPolicy(PolicyContext(layout, estimator(layout), ctx().ties))
    both = state()
    both = type(both)(now_ms=0, waiting=(), free_overflow=("A01.s02", "A02.s02"))
    placed = policy.place_overflow(both, "S0001", "ST2")
    assert placed.slots == ("A01.s02",)  # A02 is entered at the back
    assert (placed.rule, placed.reason) == ("nearest", "nearest free overflow slot to ST2")
    only = type(both)(now_ms=0, waiting=(), free_overflow=("A02.s02",))
    assert policy.place_overflow(only, "S0001", "ST2").slots == ("A02.s02",)
    assert policy.place_overflow(type(both)(now_ms=0, waiting=()), "S0001", "ST2") is None


def test_place_event_is_logged(log):
    places = of(log, "place")
    assert [(e.task, e.slots, e.rule, e.reason) for e in places] == [
        ("PA0003", ["A01.s02"], "nearest", "nearest free overflow slot to ST2")
    ]
    assert places[0].sku == of(log, "task_created", task="PA0003")[0].sku


def test_a_split_pallet_lowers_at_both_slots(tmp_path):
    # Any load at all outweighs what the larder saves, so a pallet splits when it can.
    params = {"overflow_congestion_s": 1e6}
    log = inbound_log(
        tmp_path, reserve_free=0, pallets=2, policy="swarmshift", policy_params=params
    )
    places = of(log, "place")
    scattered = [e for e in places if e.rule == "scatter"]
    assert scattered, [(e.rule, e.reason) for e in places]
    first = scattered[0]
    lowered = [e.node for e in of(log, "handle", task=first.task, action="lower")]
    assert lowered == first.slots and len({s.split(".")[0] for s in lowered}) == 2


def test_overflow_before_the_face_feeds_it_in_one_lane_pass():
    from support import bare_world

    from swarmshift.log.track import Track
    from swarmshift.sim.jobs import do_replenish
    from swarmshift.sim.motion import Mover
    from swarmshift.sim.stock import Stock, Storage
    from swarmshift.sim.work import ReplenishTask

    w = bare_world()
    w.storage = Storage(w.layout, 0, estimator(w.layout).metres)
    w.stock = Stock(["S0011"], 10, 3, np.random.default_rng(0))
    w.storage.claim("A02.s02")
    w.storage.store("A02.s02", "S0011")
    truck = Mover(
        w.env,
        w.layout,
        w.lanes,
        Track(w.writer, "RT1"),
        2.0,
        "A02.b",
        aisle_speed_mps=1.0,
        kind="reach_truck",
    )
    task_ = ReplenishTask("RP0001", 0, "S0011", "A02.s00", "A02", "A02.s02")
    w.env.process(do_replenish(w, truck, task_))
    w.env.run()
    handles = [(e.action, e.node) for e in w.writer._events if e.type == "handle"]
    assert handles == [("lift", "A02.s02"), ("lower", "A02.s00")]
    lane = w.layout.aisle("A02")
    assert w.env.now == pytest.approx(
        2 * 40 + w.layout.path_length_m([lane.entry, *lane.slots, lane.exit])
    )
    assert w.storage.free_overflow() == ("A01.s02", "A02.s02") and w.stock.units("S0011") == 10
