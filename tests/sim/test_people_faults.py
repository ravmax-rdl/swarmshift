"""People who are absent, on break, or slower: spec §5.3."""

import yaml
from test_inbound import of
from test_scenario import FULL

from swarmshift.sim.engine import RunSpec, run
from swarmshift.sim.people import absent_people
from swarmshift.sim.rng import Streams
from swarmshift.sim.scenario import PersonSpec

PICK_ONLY = {k: v for k, v in FULL.items() if k in ("name", "layout", "assumptions", "shift")}
PICK_ONLY["orders"] = {"lines_per_hour": 120, "lines_per_order": [1, 3]}


def picker(i, licence="pick"):
    return {"id": f"W{i:02d}", "licences": [licence], "role": licence, "group": "permanent"}


def people_log(tmp_path, people, seed=0, **changes):
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump({**PICK_ONLY, "people": people, **changes}), encoding="utf-8")
    return run(RunSpec(scenario=path, seed=seed)).log


def specs(people):
    return [PersonSpec.model_validate(p) for p in people]


def test_fifteen_percent_are_absent_and_never_work(tmp_path):
    crew = [picker(i) for i in range(1, 21)]
    log = people_log(tmp_path, crew, absent=0.15)
    absent = {a.id for a in log.header.agents if a.absent}
    assert len(absent) == 3
    assert absent == absent_people(specs(crew), 0.15, Streams(0).absences)
    acting = {getattr(e, "agent", None) for e in log.events}
    assert not absent & acting


def test_absences_are_drawn_per_seed():
    crew = specs([picker(i) for i in range(1, 21)])

    def draw(seed):
        return absent_people(crew, 0.15, Streams(seed).absences)

    assert draw(4) == draw(4) and draw(4) != draw(5)


def test_absent_people_are_never_idle_in_kpi_1(tmp_path):
    crew = [picker(1), picker(2, "count")]
    seed = next(
        s for s in range(50) if absent_people(specs(crew), 0.5, Streams(s).absences) == {"W01"}
    )
    log = people_log(tmp_path, crew, seed=seed, absent=0.5)
    assert of(log, "task_created") and not of(log, "assign")  # the picks wait all shift
    assert log.summary.idle_people_ms == 0  # W01 is absent, W02 can't pick


def test_no_one_absent_by_default(tmp_path):
    log = people_log(tmp_path, [picker(1), picker(2)])
    assert all(a.absent is None for a in log.header.agents)


# --- breaks ------------------------------------------------------------------------------

BREAKS = {"starts": ["06:20", "06:30", "06:40"], "length_min": 10}


def test_breaks_are_staggered_in_three_groups_by_id():
    from swarmshift.sim.people import break_starts
    from swarmshift.sim.scenario import BreaksSpec

    crew = specs([picker(i) for i in (7, 1, 3, 2, 5)])  # any order
    starts = break_starts(crew, BreaksSpec(**BREAKS), lambda hhmm: int(hhmm[3:]) * 60)
    assert starts == {"W01": 1200, "W02": 1800, "W03": 2400, "W05": 1200, "W07": 1800}


def breaks(log):
    return of(log, "wait", reason="break")


def break_at(agent):
    return {"W01": 1_200_000, "W02": 1_800_000, "W03": 2_400_000}[agent]


def test_a_busy_person_finishes_their_task_then_takes_the_break(tmp_path):
    log = people_log(tmp_path, [picker(1), picker(2), picker(3)], breaks=BREAKS)
    taken = breaks(log)
    assert sorted(w.agent for w in taken) == ["W01", "W02", "W03"]
    for w in taken:
        due = break_at(w.agent)
        assert w.t >= due and w.t1 == min(w.t1, log.header.shift_ms)
        assert not [a for a in of(log, "assign", agent=w.agent) if due <= a.t < w.t1]
        done = [d.t for d in of(log, "task_done", agent=w.agent) if d.t <= w.t]
        assert not done or w.t >= max(done)


def test_a_rider_parks_before_the_break(tmp_path):
    raw = {k: v for k, v in FULL.items() if k not in ("inbound", "outbound", "counts")}
    raw["orders"] = {"lines_per_hour": 240, "lines_per_order": [1, 3]}  # W02 rides a lot
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump({**raw, "breaks": BREAKS}), encoding="utf-8")
    log = run(RunSpec(scenario=path)).log
    (rest,) = [w for w in breaks(log) if w.agent == "W02"]
    rides = [e for e in of(log, "vehicle") if e.state in ("taken", "parked")]
    before = [e for e in rides if e.t <= rest.t and (e.driver == "W02" or e.state == "parked")]
    assert before and before[-1].state == "parked"
    assert not [e for e in rides if e.driver == "W02" and rest.t <= e.t < rest.t1]


def test_time_on_break_is_not_idle(tmp_path):
    busy = {"lines_per_hour": 600, "lines_per_order": [1, 3]}  # work always waits
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    working = people_log(tmp_path / "a", [picker(1)], orders=busy)
    resting = people_log(tmp_path / "b", [picker(1)], orders=busy, breaks=BREAKS)
    (rest,) = breaks(resting)
    assert rest.t1 - rest.t >= 590_000  # a 10-minute break, less the walk
    assert resting.summary.idle_people_ms - working.summary.idle_people_ms < 60_000


def test_a_lost_done_scan_before_a_break(tmp_path):
    crew = [picker(1), picker(2), picker(3)]
    log = people_log(tmp_path, crew, scans_missing=0.5, breaks=BREAKS)
    radios = of(log, "wait", reason="radio")
    assert radios and breaks(log)
    for b in breaks(log):
        for r in radios:
            if r.agent == b.agent:
                assert r.t1 <= b.t or r.t >= b.t1  # never both at once
        assert b.t1 >= break_at(b.agent) + 600_000 or b.t1 == log.header.shift_ms
