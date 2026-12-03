"""How the engine drives a policy: when it asks, what it shows, and what it refuses."""

from collections import defaultdict
from pathlib import Path

import pytest
from support import ctx

from swarmshift.policies.base import Choice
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
