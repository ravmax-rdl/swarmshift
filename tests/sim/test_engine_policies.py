"""How the engine drives a policy: when it asks, what it shows, and what it refuses."""

from collections import defaultdict
from pathlib import Path

import pytest
from support import ctx

from swarmshift.policies.base import Choice, Route
from swarmshift.policies.fifo import FifoPolicy
from swarmshift.sim import engine
from swarmshift.sim.engine import RunSpec

TINY = Path("data/scenarios/tiny.yaml")
CROWDED = Path("tests/fixtures/scenarios/crowded-2-aisle.yaml")


def run_with(monkeypatch, policy, scenario):
    monkeypatch.setattr(engine, "get_policy", lambda name, context, overrides=None: policy)
    return engine.run(RunSpec(scenario=scenario)).log


class Recorder(FifoPolicy):
    """FIFO's choices; records (now_ms, person, ids seen as free) for every call."""

    def __init__(self, context):
        super().__init__(context)
        self.calls = []

    def choose(self, state, person):
        self.calls.append((state.now_ms, person.id, tuple(p.id for p in state.free)))
        return super().choose(state, person)


class Rogue(FifoPolicy):
    def choose(self, state, person):
        return Choice(task_id="T9999", reason="x")


def test_everyone_seen_as_free_is_asked_at_the_same_instant(monkeypatch):
    rec = Recorder(ctx())
    run_with(monkeypatch, rec, CROWDED)
    asked = defaultdict(set)
    for t, person, _ in rec.calls:
        asked[t].add(person)
    for t, person, free in rec.calls:
        assert person in free
        assert set(free) <= asked[t]


def test_a_policy_must_choose_a_waiting_task(monkeypatch):
    with pytest.raises(ValueError, match="policy fifo chose T9999, which is not waiting"):
        run_with(monkeypatch, Rogue(ctx()), TINY)


class CapOne(FifoPolicy):
    def gate(self, state, aisle):
        return "closed" if state.occupancy.get(aisle, 0) >= 1 else "open"

    def admit(self, state, person, aisle, held_ms):
        return 0 if self.gate(state, aisle) == "open" else max(0, 30_000 - held_ms)


class Detours(CapOne):
    """CapOne that sends a held picker to the other aisle on its list, and records it."""

    def __init__(self, context):
        super().__init__(context)
        self.sent = []

    def detour(self, state, person, aisle, remaining):
        others = [a for a in remaining if a != aisle and self.gate(state, a) == "open"]
        if not others:
            return None
        self.sent.append((state.now_ms, person.id, aisle))
        return Route(others[0])


class WrongDetour(CapOne):
    def detour(self, state, person, aisle, remaining):
        return Route("A99")


class Backwards(FifoPolicy):
    def next_aisle(self, state, person, remaining):
        return Route(remaining[-1])


class Lost(FifoPolicy):
    def next_aisle(self, state, person, remaining):
        return Route("A99")


BLOCKING = {"slot", "entry", "truck", "gate"}


def test_gate_holds_are_logged_counted_and_bounded(monkeypatch):
    log = run_with(monkeypatch, CapOne(ctx()), CROWDED)
    gates = [e for e in log.events if e.type == "gate"]
    assert gates, "a cap of 1 never closed a gate"
    for aisle in ("A01", "A02"):
        states = [e.state for e in gates if e.aisle == aisle]
        assert states == (["closed", "open"] * len(states))[: len(states)]
    holds = [e for e in log.events if e.type == "wait" and e.reason == "gate"]
    assert holds and all(e.t1 - e.t <= 30_000 for e in holds)
    blocked = sum(e.t1 - e.t for e in log.events if e.type == "wait" and e.reason in BLOCKING)
    assert log.summary.blocked_ms == blocked


def test_next_aisle_sets_the_visiting_order(monkeypatch):
    log = run_with(monkeypatch, Backwards(ctx()), TINY)
    picks = defaultdict(list)
    for e in log.events:
        if e.type == "pick":
            picks[e.task].append(e.node[:3])
    both = [p for p in picks.values() if {"A01", "A02"} <= set(p)]
    assert both and all(p[0] == "A02" for p in both)


def test_a_policy_must_route_to_an_aisle_on_the_list(monkeypatch):
    with pytest.raises(ValueError, match=r"routed W\d\d to A99, which is not on its list"):
        run_with(monkeypatch, Lost(ctx()), TINY)


def test_fifo_has_no_gates(monkeypatch):
    log = run_with(monkeypatch, FifoPolicy(ctx()), CROWDED)
    assert not any(e.type == "gate" or getattr(e, "reason", None) == "gate" for e in log.events)


def test_a_held_picker_detours_once_per_aisle_and_still_finishes(monkeypatch):
    policy = Detours(ctx())
    log = run_with(monkeypatch, policy, CROWDED)
    assert policy.sent, "nobody was held at a gate with another aisle open"
    assert {e.task for e in log.events if e.type == "task_done"}, "no list finished"
    assigns = sorted((e.t, e.agent, e.task) for e in log.events if e.type == "assign")
    by_list = defaultdict(list)  # (person, the list they held) -> aisles detoured from
    for t, person, aisle in policy.sent:
        task = [k for at, who, k in assigns if who == person and at <= t][-1]
        by_list[(person, task)].append(aisle)
    for aisles in by_list.values():
        assert len(aisles) == len(set(aisles))


def test_a_detour_must_name_another_aisle_on_the_list(monkeypatch):
    with pytest.raises(ValueError, match="detoured .* to A99, which is not another aisle"):
        run_with(monkeypatch, WrongDetour(ctx()), CROWDED)


def test_the_baselines_never_detour():
    for policy in (FifoPolicy(ctx()),):
        assert policy.detour(None, None, "A01", ("A01", "A02")) is None
