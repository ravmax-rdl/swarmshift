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
        text = Path(FULL["assumptions"]).read_text()
        text = re.sub(
            r"count_list_locations: \{value: \d+",
            f"count_list_locations: {{value: {per_task}",
            text,
        )
        (tmp_path / "a.yaml").write_text(text)
        raw["assumptions"] = str(tmp_path / "a.yaml")
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump(raw))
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
