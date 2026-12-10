"""Staffing and task times scaled for the sensitivity check (spec §5.12)."""

from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from swarmshift.sim.engine import RunSpec, params_hash, run
from swarmshift.sim.scenario import load_scenario
from swarmshift.sim.staffing import scale_staff

PEAK = Path("data/scenarios/peak.yaml")
TINY = Path("data/scenarios/tiny.yaml")
TINY_FULL = Path("data/scenarios/tiny-full.yaml")


def cohorts(people):
    return Counter((p.role, p.group) for p in people)


def test_full_staffing_is_unchanged():
    people = load_scenario(PEAK).people
    assert scale_staff(people, 100) == people


def test_fewer_staff_keeps_the_first_of_each_cohort_by_id():
    people = load_scenario(PEAK).people
    fewer = scale_staff(people, 80)
    assert cohorts(fewer) == {
        ("pick", "permanent"): 13,
        ("pick", "temporary"): 5,
        ("count", "permanent"): 2,
        ("reach", "permanent"): 5,
        ("forklift", "permanent"): 3,
    }
    assert [p.id for p in fewer if p.role == "forklift"] == ["W31", "W32", "W33"]
    assert {p.id for p in fewer} <= {p.id for p in people}


def test_more_staff_copies_each_cohort_under_new_ids():
    people = load_scenario(PEAK).people
    more = scale_staff(people, 120)
    assert cohorts(more) == {
        ("pick", "permanent"): 19,
        ("pick", "temporary"): 7,
        ("count", "permanent"): 2,
        ("reach", "permanent"): 7,
        ("forklift", "permanent"): 5,
    }
    old = {p.id for p in people}
    new = [p for p in more if p.id not in old]
    assert [p.id for p in new] == [f"W{n}" for n in range(35, 41)]
    copies = {p.role: p for p in new}
    assert copies["reach"].licences == ["reach", "pick"]  # W25's
    assert copies["forklift"].licences == ["forklift", "reach"]  # W31's
    assert all(p.licences == ["pick"] for p in new if p.group == "temporary")


def test_a_cohort_of_one_never_empties_and_doubles_at_200():
    solo = [p for p in load_scenario(PEAK).people if p.id in ("W01", "W25")]
    assert [p.id for p in scale_staff(solo, 50)] == ["W01", "W25"]
    assert [p.id for p in scale_staff(solo, 200)] == ["W01", "W25", "W26", "W27"]


def test_task_times_scale_the_assumptions_in_force():
    log = run(RunSpec(scenario=TINY_FULL, task_time_pct=80)).log
    a = log.header.assumptions
    assert a["pick_time_mean_s"] == pytest.approx(9.6)
    assert (a["reach_handle_s"], a["forklift_handle_s"]) == (32, 48)
    assert (a["count_time_s"], a["search_penalty_s"]) == (72, 144)
    assert (a["picker_speed_mps"], a["radio_in_s"]) == (1.0, 180)  # not task times
    assert log.header.params.task_time_pct == 80


def test_staffing_scales_who_is_on_the_floor():
    log = run(RunSpec(scenario=TINY, staff_pct=200)).log
    assert [a.id for a in log.header.agents] == ["W01", "W02", "W03", "W04", "W05", "W06"]
    assert [a.group for a in log.header.agents][3:] == ["permanent", "permanent", "temporary"]
    assert log.header.params.staff_pct == 200


def test_the_knobs_join_the_hash_only_when_set():
    plain = params_hash(RunSpec(scenario=TINY))
    assert params_hash(RunSpec(scenario=TINY, staff_pct=120)) != plain
    assert params_hash(RunSpec(scenario=TINY, task_time_pct=120)) != plain
    assert run(RunSpec(scenario=TINY)).log.header.params.task_time_pct is None


@pytest.mark.parametrize("field", ["task_time_pct", "staff_pct"])
@pytest.mark.parametrize("pct", [49, 201])
def test_the_knobs_are_bounded(field, pct):
    with pytest.raises(ValidationError):
        RunSpec(scenario=TINY, **{field: pct})
