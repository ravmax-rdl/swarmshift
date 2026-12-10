from pathlib import Path

import pytest
import simpy

from swarmshift.floor.layout import load_layout
from swarmshift.log.models import (
    LogLayout,
    MoveEvent,
    RunHeader,
    RunSpecInfo,
    RunSummary,
    WaitEvent,
)
from swarmshift.log.track import Track
from swarmshift.log.writer import LogWriter
from swarmshift.sim.motion import Lanes, Mover

TINY = Path("data/layouts/tiny-2-aisle.yaml")
SUMMARY = RunSummary(
    idle_while_queued_ms=0, blocked_ms=0, tasks_created=0, tasks_done=0, tasks_unfinished=0
)


def writer() -> LogWriter:
    header = RunHeader(
        schema_version="0.1.0",
        shift_start="06:00",
        shift_ms=0,
        run=RunSpecInfo(scenario="t", policy="fifo", seed=0),
        params_hash="0" * 16,
        assumptions={"picker_speed_mps": 1.0},
        layout=LogLayout(name="t", bay_width_m=2.0, nodes=[], aisles=[]),
        agents=[],
    )
    return LogWriter(header)


class Floor:
    """A tiny floor with movers sharing one writer, for driving traversals by hand."""

    def __init__(self):
        self.env = simpy.Environment()
        self.layout = load_layout(TINY)
        self.lanes = Lanes(self.env, self.layout)
        self.writer = writer()
        self.waits: dict[str, list[tuple[str, int]]] = {}
        self.movers: dict[str, Mover] = {}

    def mover(self, agent: str, start_node: str) -> Mover:
        self.waits[agent] = []
        m = Mover(
            self.env,
            self.layout,
            self.lanes,
            Track(self.writer, agent),
            speed_mps=1.0,
            start_node=start_node,
            on_wait=lambda reason, ms: self.waits[agent].append((reason, ms)),
        )
        self.movers[agent] = m
        return m

    def events(self, agent: str, kind: type):
        for m in self.movers.values():
            m.close(self.env.now)
        evs = self.writer.finish(SUMMARY).events
        return [e for e in evs if isinstance(e, kind) and e.agent == agent]


def delayed(env, delay_s, gen):
    yield env.timeout(delay_s)
    yield from gen


def test_single_traverse_is_one_leg():
    f = Floor()
    p1 = f.mover("P1", "A01.f")
    f.env.process(p1.traverse(f.layout.aisle("A01"), stops={}))
    f.env.run()
    [mv] = f.events("P1", MoveEvent)
    assert (mv.t, mv.t1) == (0, 12000)
    assert mv.path == ["A01.f", "A01.s00", "A01.s01", "A01.s02", "A01.s03", "A01.s04", "A01.b"]
    assert f.events("P1", WaitEvent) == []


def test_follower_blocked_behind_stopped_picker():
    f = Floor()
    aisle = f.layout.aisle("A01")
    p1, p2 = f.mover("P1", "A01.f"), f.mover("P2", "A01.f")
    f.env.process(p1.traverse(aisle, stops={"A01.s02": 12.0}))
    f.env.process(delayed(f.env, 1.0, p2.traverse(aisle, stops={})))
    f.env.run()
    assert f.events("P2", WaitEvent) == [
        WaitEvent(type="wait", t=1000, t1=2000, agent="P2", reason="entry", node="A01.f"),
        WaitEvent(type="wait", t=6000, t1=18000, agent="P2", reason="slot", node="A01.s01"),
    ]
    assert [(m.t, m.t1, m.path[0], m.path[-1]) for m in f.events("P1", MoveEvent)] == [
        (0, 6000, "A01.f", "A01.s02"),
        (18000, 24000, "A01.s02", "A01.b"),
    ]
    assert [(m.t, m.t1) for m in f.events("P2", MoveEvent)] == [(2000, 6000), (18000, 26000)]
    assert f.waits["P2"] == [("entry", 1000), ("slot", 12000)]


def test_stop_calls_on_stop_with_dwell_times():
    f = Floor()
    p1 = f.mover("P1", "A01.f")
    stops: list[tuple[str, float, float]] = []
    f.env.process(
        p1.traverse(f.layout.aisle("A01"), {"A01.s02": 12.0}, on_stop=lambda *a: stops.append(a))
    )
    f.env.run()
    assert stops == [("A01.s02", 6.0, 18.0)]


def test_close_finishes_an_open_wait():
    f = Floor()
    aisle = f.layout.aisle("A01")
    p1, p2 = f.mover("P1", "A01.f"), f.mover("P2", "A01.f")
    f.env.process(p1.traverse(aisle, stops={"A01.s00": 100.0}))
    f.env.process(p2.traverse(aisle, stops={}))
    f.env.run(until=30)
    assert [(w.t, w.t1, w.reason) for w in f.events("P2", WaitEvent)] == [(0, 30000, "entry")]
    assert f.waits["P2"] == [("entry", 30000)]


def test_traverse_requires_entry():
    f = Floor()
    p1 = f.mover("P1", "A01.b")
    with pytest.raises(ValueError):
        f.env.process(p1.traverse(f.layout.aisle("A01"), stops={}))
        f.env.run()


def test_consecutive_assignment_waits_merge():
    w = writer()
    tr = Track(w, "P1")
    tr.wait("depot", "assignment", 0, 300)
    tr.wait("depot", "assignment", 300, 600)
    tr.flush()
    assert [(e.t, e.t1) for e in w.finish(SUMMARY).events] == [(0, 600000)]


def test_zero_length_wait_is_dropped_and_legs_still_merge():
    w = writer()
    tr = Track(w, "P1")
    tr.hop("a", "b", 0, 2)
    tr.wait("b", "slot", 2, 2.0001)
    tr.hop("b", "c", 2, 4)
    tr.flush()
    [mv] = w.finish(SUMMARY).events
    assert (mv.path, mv.t, mv.t1) == (["a", "b", "c"], 0, 4000)


def test_walk_open_merges_into_one_leg():
    f = Floor()
    p1 = f.mover("P1", "depot")
    f.env.process(p1.walk_open("A02.b"))
    f.env.run()
    [mv] = f.events("P1", MoveEvent)
    assert mv.path == ["depot", "W.f", "W.b", "A01.b", "A02.b"] and (mv.t, mv.t1) == (0, 20000)
    assert p1.node == "A02.b"


def test_traverse_reports_check_in_and_check_out():
    f = Floor()
    p1 = f.mover("P1", "A01.f")
    seen = []
    f.env.process(
        p1.traverse(
            f.layout.aisle("A01"),
            stops={"A01.s02": 5.0},
            on_enter=lambda: seen.append(("in", f.env.now)),
            on_exit=lambda: seen.append(("out", f.env.now)),
        )
    )
    f.env.run()
    # Slot 0 is free at once; the last slot is released after 4 hops of 2 m and the 5 s stop.
    assert seen == [("in", 0), ("out", 15.0)]


def test_a_hold_is_one_counted_wait():
    f = Floor()
    p1 = f.mover("P1", "A01.f")

    def hold():
        p1.start_wait("gate")
        yield f.env.timeout(3)
        p1.end_wait()
        p1.end_wait()  # nothing open: does nothing

    f.env.process(hold())
    f.env.run()
    assert [(e.reason, e.t, e.t1) for e in f.events("P1", WaitEvent)] == [("gate", 0, 3000)]
    assert f.waits["P1"] == [("gate", 3000)]
