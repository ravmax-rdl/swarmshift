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
    path.write_text(yaml.safe_dump({**PICK_ONLY, "people": people, **changes}))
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
