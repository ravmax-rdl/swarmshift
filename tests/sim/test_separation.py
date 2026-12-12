"""Trucks and pickers in aisles: kept apart by Swarmshift, mixed under the baselines."""

import itertools
from collections import defaultdict

import yaml
from support import docks_layout
from test_counts import COUNTER
from test_inbound import PEOPLE, of
from test_scenario import FULL

from swarmshift.sim.engine import RunSpec, run

EVERYONE = PEOPLE + [COUNTER]


def full_log(tmp_path, policy, orders=None, scans_missing=0.0, **params):
    raw = {**FULL, "people": EVERYONE, "orders": orders or FULL["orders"]}
    raw["scans_missing"] = scans_missing
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return run(RunSpec(scenario=path, policy=policy, policy_params=params)).log


def in_aisle(log) -> dict[str, list[tuple[str, int, int]]]:
    """Per agent, (aisle, arrived at its first slot, left its last slot), from the moves.
    Inside a move nobody stops, so each node is passed at a time in proportion to distance."""
    layout = docks_layout()
    slot_aisle = {s: a.id for a in layout.aisles for s in a.slots}
    spans = defaultdict(list)
    for agent, moves in itertools.groupby(
        sorted((e for e in log.events if e.type == "move"), key=lambda e: (e.agent, e.t)),
        key=lambda e: e.agent,
    ):
        inside, last_t = None, 0.0
        for m in moves:
            legs = [layout.distance_m(a, b) for a, b in itertools.pairwise(m.path)]
            total = sum(legs) or 1.0
            times = [m.t + (m.t1 - m.t) * d / total for d in itertools.accumulate([0.0, *legs])]
            for node, t in zip(m.path, times, strict=True):
                aisle = slot_aisle.get(node)
                if inside is not None and aisle != inside[0]:
                    spans[agent].append((inside[0], inside[1], last_t))
                    inside = None
                if aisle is not None and inside is None:
                    inside = (aisle, t)
                last_t = t
    return spans


def overlaps(log):
    spans = in_aisle(log)
    trucks = [(a, s) for a, ss in spans.items() if a[:2] in ("RT", "FL") for s in ss]
    people = [(a, s) for a, ss in spans.items() if a.startswith("W") for s in ss]
    assert trucks and people
    return [
        (ta, pa, ts)
        for (ta, ts), (pa, ps) in itertools.product(trucks, people)
        if ts[0] == ps[0] and ts[1] < ps[2] and ps[1] < ts[2]
    ]


def test_trucks_and_pickers_never_share_an_aisle_under_swarmshift(tmp_path):
    log = full_log(tmp_path, "swarmshift")
    assert overlaps(log) == []
    assert {e.state for e in of(log, "gate")} >= {"truck", "open"}


def test_baselines_do_share_aisles(tmp_path):
    assert overlaps(full_log(tmp_path, "fifo"))


def test_driver_check_catches_an_unseen_picker(tmp_path):
    log = full_log(tmp_path, "swarmshift", scans_missing=0.5)
    checks = [c for c in of(log, "safety_check") if not c.stale]
    assert checks and all(c.unseen and c.truck[:2] in ("RT", "FL") for c in checks)
    assert all(u.startswith("W") for c in checks for u in c.unseen)
    assert overlaps(log) == []  # the driver waited each time


LONG_ORDERS = {"lines_per_hour": 60, "lines_per_order": [2, 5]}  # orders over both aisles


def revisits(log):
    """Per pick task, the aisles in the order it picked in them, where one comes back."""
    picks = defaultdict(list)
    for e in of(log, "pick"):
        picks[e.task].append(e.node.split(".")[0])
    runs = {task: [a for a, _ in itertools.groupby(aisles)] for task, aisles in picks.items()}
    return picks, [r for r in runs.values() if len(r) != len(set(r))]


def test_back_out_moves_owed_lines_to_the_end(tmp_path):
    log = full_log(tmp_path, "swarmshift", LONG_ORDERS, t_backout_s=10.0)
    assert "backout" in {e.state for e in of(log, "gate")}
    picks, again = revisits(log)
    lines = {e.task: e.lines for e in of(log, "task_created", cls="pick")}
    picks = defaultdict(list)
    for e in of(log, "pick"):
        picks[e.task].append(e.node.split(".")[0])
    for task in {e.task for e in of(log, "task_done")} & set(lines):
        assert len(picks[task]) == lines[task]  # every line picked once, none lost
    assert again  # an aisle left part-done came back after the others
    assert all(r[-1] in r[:-1] for r in again)
    assert revisits(full_log(tmp_path, "fifo", LONG_ORDERS))[1] == []  # no back-out, no revisit


def test_a_driver_who_finds_the_aisle_empty_clears_a_stale_record():
    """A lost check-out leaves W01 seen in A01 after they left. The driver looks, sees no one,
    and reports it, so the truck goes in instead of waiting on the record for ever."""
    from support import bare_world

    from swarmshift.log.track import Track
    from swarmshift.sim.jobs import truck_admitted
    from swarmshift.sim.motion import Mover

    w = bare_world(policy="swarmshift")
    w._place("W01", "check_in", "A01")  # the check-in arrived; the check-out never did
    assert w.occupancy["A01"] == 1 and not w.inside["A01"]
    truck = Mover(
        w.env, w.layout, w.lanes, Track(w.writer, "RT1"), 2.0, "A01.f", kind="reach_truck"
    )
    entered = w.env.process(truck_admitted(w, truck, w.layout.aisle("A01")))
    w.env.run(until=60)
    assert entered.triggered
    assert w.occupancy["A01"] == 0 and w.seen_at.get("W01") is None
    [check] = [e for e in w.writer._events if e.type == "safety_check"]
    assert (check.aisle, check.truck, check.unseen, check.stale) == ("A01", "RT1", [], ["W01"])
    assert w.kpi.summary(60, 0, 0).unseen_picker_catches == 0
