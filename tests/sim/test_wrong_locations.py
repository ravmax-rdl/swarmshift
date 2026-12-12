"""Picks at wrong recorded faces: the search penalty, the pick at the true face, KPI 4."""

from collections import Counter

import pytest
import yaml
from support import assumptions_with, docks_layout
from test_inbound import of
from test_scenario import FULL

from swarmshift.sim.engine import RunSpec, run
from swarmshift.sim.records import Records
from swarmshift.sim.rng import Streams

NO_COUNTS = {k: v for k, v in FULL.items() if k != "counts"}
PICKERS = [
    {"id": "W01", "licences": ["pick"], "role": "pick", "group": "permanent"},
    {"id": "W02", "licences": ["pick"], "role": "pick", "group": "temporary"},
]


def wrong_log(tmp_path, share=0.3, policy="fifo", raw=None, people=None):
    raw = dict(raw or NO_COUNTS)
    raw["assumptions"] = str(assumptions_with(tmp_path, wrong_location_share=share))
    if people is not None:
        raw["people"] = people
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return run(RunSpec(scenario=path, policy=policy)).log


def truth(share=0.3, seed=0):
    return Records(docks_layout(), share, Streams(seed).wrong_locations)


def test_a_picker_at_a_wrong_record_searches_then_picks_at_the_true_face(tmp_path):
    log = wrong_log(tmp_path, people=PICKERS[:1])
    picks = of(log, "pick")
    wrong = [p for p in picks if p.wrong_location]
    assert wrong
    for w in wrong:
        assert w.t1 - w.t == 180_000
        assert w.face == truth().recorded(w.sku).id != truth().true(w.sku).id
        found = [p for p in picks if (p.task, p.sku) == (w.task, w.sku) and p.t >= w.t1]
        assert found and not found[0].wrong_location
        assert found[0].face == truth().true(w.sku).id
    scans = [s for s in of(log, "scan") if s.kind == "pick" and s.sku in truth().wrong()]
    assert scans and all("wrong_location" in s.truth for s in scans)


def test_temporary_staff_search_longer(tmp_path):
    temp = [{**PICKERS[1], "id": "W01"}]
    wrong = [p for p in of(wrong_log(tmp_path, people=temp), "pick") if p.wrong_location]
    assert wrong and all(p.t1 - p.t == 270_000 for p in wrong)


def test_temporary_staff_pick_fifteen_percent_slower(tmp_path):
    def first_pick_ms(group):
        (tmp_path / group).mkdir()
        people = [{**PICKERS[0], "group": group}]
        pick = of(wrong_log(tmp_path / group, share=0.0, people=people), "pick")[0]
        return pick.t1 - pick.t

    assert first_pick_ms("temporary") == pytest.approx(first_pick_ms("permanent") * 1.15, abs=1)


def test_kpi_4_counts_visits_to_wrong_records(tmp_path):
    log = wrong_log(tmp_path)
    visits = len([p for p in of(log, "pick") if p.wrong_location])
    assert visits > 0
    assert log.summary.wrong_location_picks == visits
    assert of(log, "kpi")[-1].wrong_location_picks <= visits


def test_no_wrong_records_no_searches(tmp_path):
    log = wrong_log(tmp_path, share=0.0)
    assert not [p for p in of(log, "pick") if p.wrong_location]
    assert log.summary.wrong_location_picks == 0


def picked_once_at_true_faces(log, records):
    lines = {e.task: e.lines for e in of(log, "task_created", cls="pick")}
    normal = [p for p in of(log, "pick") if not p.wrong_location]
    assert all(p.face == records.true(p.sku).id for p in normal)
    per_task = Counter(p.task for p in normal)
    for done in of(log, "task_done"):
        if done.task in lines:
            assert per_task[done.task] == lines[done.task], done.task
    for w in (p for p in of(log, "pick") if p.wrong_location):
        assert any((p.task, p.sku) == (w.task, w.sku) and p.t >= w.t1 for p in normal) or (
            w.task not in {d.task for d in of(log, "task_done")}
        )


@pytest.mark.parametrize("policy", ["fifo", "greedy", "hungarian", "swarmshift"])
def test_every_line_is_picked_exactly_once_at_its_true_face(tmp_path, policy):
    log = wrong_log(tmp_path, policy=policy, raw=FULL)
    picked_once_at_true_faces(log, truth())


def test_a_pair_in_one_aisle_is_picked_once(tmp_path, monkeypatch):
    layout = docks_layout()
    a01 = sorted(s for s, f in layout.faces.items() if f.aisle == "A01")
    pair = (a01[0], a01[-1])  # opposite ends of the same aisle
    monkeypatch.setattr(Records, "pairs", staticmethod(lambda skus, k, rng: [pair]))
    log = wrong_log(tmp_path, people=PICKERS[:1])
    wrong = [p for p in of(log, "pick") if p.wrong_location]
    assert wrong and {p.sku for p in wrong} <= set(pair)
    picked_once_at_true_faces(log, truth())  # the patched draw holds here too
