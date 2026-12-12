import itertools
import re
from pathlib import Path

import pytest
import yaml
from support import docks_layout
from test_inbound import of
from test_scenario import FULL

from swarmshift.sim.engine import RunSpec, run
from swarmshift.sim.work import sweep_lists

COUNTER = {"id": "W04", "licences": ["count"], "role": "count", "group": "permanent"}


def test_sweep_lists_never_span_two_aisles():
    layout = docks_layout()
    lists = list(itertools.islice(sweep_lists(layout, 8), 4))
    assert [(aisle, len(faces)) for aisle, faces in lists] == [
        ("A01", 8),
        ("A01", 2),
        ("A02", 8),
        ("A02", 2),
    ]
    for aisle, faces in lists:
        assert all(layout.faces[sku].aisle == aisle for sku in faces)
    slots = [layout.faces[sku].slot for sku in lists[0][1]]
    assert slots == sorted(slots)  # walked front to back


def test_sweep_wraps_around():
    lists = list(itertools.islice(sweep_lists(docks_layout(), 8), 5))
    assert lists[4] == lists[0]


def count_log(tmp_path, people, per_task=None):
    raw = {k: v for k, v in FULL.items() if k not in ("replenish", "inbound", "outbound")}
    raw["people"] = people
    if per_task is not None:  # count lists of several locations instead of the default one
        text = Path(FULL["assumptions"]).read_text(encoding="utf-8")
        text = re.sub(
            r"count_list_locations: \{value: \d+",
            f"count_list_locations: {{value: {per_task}",
            text,
        )
        (tmp_path / "a.yaml").write_text(text, encoding="utf-8")
        raw["assumptions"] = str(tmp_path / "a.yaml")
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return run(RunSpec(scenario=path)).log


def test_a_count_task_is_one_location():
    from swarmshift.assumptions import load_assumptions

    assert load_assumptions(Path(FULL["assumptions"])).count_list_locations == 1


def test_window_keeps_two_lists_waiting(tmp_path):
    nobody = count_log(tmp_path, FULL["people"][:1], per_task=8)
    created = of(nobody, "task_created", cls="count")
    assert [(e.task, e.t, e.lines) for e in created] == [("CC0001", 0, 8), ("CC0002", 0, 2)]
    log = count_log(tmp_path, FULL["people"][:1] + [COUNTER])
    created = [e.task for e in of(log, "task_created", cls="count")]
    assigned = {e.task: e.t for e in of(log, "assign") if e.task.startswith("CC")}
    assert len(assigned) >= 3 and len(created) == len(assigned) + 2
    times = {e.task: e.t for e in of(log, "task_created", cls="count")}
    for k, task in enumerate(sorted(assigned)):
        assert times[f"CC{k + 3:04d}"] == assigned[task]  # one released per list assigned


@pytest.fixture
def counted(tmp_path):
    return count_log(tmp_path, FULL["people"][:1] + [COUNTER], per_task=8)


def test_one_location_counts_stop_once_for_ninety_seconds(tmp_path):
    log = count_log(tmp_path, FULL["people"][:1] + [COUNTER])
    done = [e.task for e in of(log, "task_done") if e.task.startswith("CC")]
    assert len(done) > 10
    for task in done:
        [h] = of(log, "handle", task=task)
        assert (h.action, h.t1 - h.t) == ("count", 90_000)


def test_count_stop_takes_ninety_seconds_per_location(counted):
    handles = of(counted, "handle", task="CC0001")
    assert len(handles) == 8 and {e.action for e in handles} == {"count"}
    assert all(e.t1 - e.t == 90_000 and e.agent == "W04" for e in handles)
    by_slot = itertools.groupby(handles, key=lambda e: e.node)
    for _, same in by_slot:
        same = list(same)
        assert all(a.t1 == b.t for a, b in itertools.pairwise(same))  # back to back
    assert [e.node for e in handles] == sorted(e.node for e in handles)


# --- count scans: record fixes and mismatches (spec §5.3) --------------------------------


def records_world(share=1.0, stock=False):
    import numpy as np
    from support import bare_world

    from swarmshift.sim.records import Records
    from swarmshift.sim.stock import Stock

    w = bare_world()
    w.records = Records(w.layout, share, np.random.default_rng(2))
    if stock:
        w.stock = Stock(sorted(w.layout.faces), 40, 5, np.random.default_rng(3))
    return w


def count_at(w, sku):
    from swarmshift.sim.jobs import count_face

    face = w.layout.faces[sku]
    before = len(w.writer._events)
    count_face(w, "W04", "CC0001", face.id, face.aisle, at_ms=0)
    return w.writer._events[before]  # the scan itself, not a duplicate copy


def test_a_seen_count_fixes_a_wrong_record():
    w = records_world()
    sku = w.records.wrong()[0]
    scan = count_at(w, sku)
    assert scan.sku == w.records.sku_at(w.layout.faces[sku].id) != sku  # the other SKU
    assert scan.truth == ["wrong_location"] and not scan.missing
    assert not w.records.is_wrong(sku) and not w.records.is_wrong(scan.sku)


def test_a_lost_count_scan_fixes_nothing():
    w = records_world()
    w.scans_missing = 1.0
    sku = w.records.wrong()[0]
    assert count_at(w, sku).missing and w.records.is_wrong(sku)


def test_two_percent_of_count_scans_mismatch_and_are_labelled():
    w = records_world(share=0.0, stock=True)
    skus = sorted(w.layout.faces)
    scans = [count_at(w, skus[i % len(skus)]) for i in range(5000)]
    off = [s for s in scans if "mismatch" in (s.truth or [])]
    assert 0.013 < len(off) / len(scans) < 0.027
    for s in scans:
        diff = abs(s.qty - w.stock.units(s.sku))
        assert s.qty >= 0 and (1 <= diff <= 3 if s in off else diff == 0)


def test_counts_without_stock_carry_no_quantity():
    w = records_world(share=0.0)
    scans = [count_at(w, sku) for sku in sorted(w.layout.faces) * 50]
    assert all(s.qty is None and not s.truth for s in scans)


@pytest.mark.parametrize("policy", ["fifo", "greedy", "hungarian", "swarmshift"])
def test_a_count_mid_search_fixes_once_and_the_line_is_picked_once(tmp_path, policy):
    from support import assumptions_with
    from test_wrong_locations import picked_once_at_true_faces, truth

    raw = {**FULL, "people": FULL["people"][:1] + [COUNTER]}
    raw["assumptions"] = str(assumptions_with(tmp_path, wrong_location_share=1.0))
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    log = run(RunSpec(scenario=path, policy=policy)).log
    fixes = [
        s
        for s in of(log, "scan")
        if s.kind == "count"
        and not s.missing
        and "wrong_location" in (s.truth or [])
        and "duplicate" not in s.truth
    ]
    layout = docks_layout()
    at_face = {f.id: sku for sku, f in layout.faces.items()}
    pairs = [frozenset((s.sku, at_face[s.location])) for s in fixes]
    assert fixes and len(pairs) == len(set(pairs))  # each pair fixed once
    picked_once_at_true_faces(log, truth(share=1.0))
