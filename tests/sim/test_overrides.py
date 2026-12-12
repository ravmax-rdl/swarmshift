"""Scripted overrides: applied or rejected at their time, and nothing before t changes."""

import pytest
import yaml
from test_inbound import of
from test_scenario import FULL

from swarmshift.sim.engine import RunSpec, params_hash, run
from swarmshift.sim.people import absent_people
from swarmshift.sim.rng import Streams
from swarmshift.sim.scenario import PersonSpec, ReassignOverride, SendVehicleOverride

CREW = FULL["people"] + [
    {"id": "W05", "licences": ["pick"], "role": "pick", "group": "permanent"},
    {"id": "W03", "licences": ["forklift"], "role": "forklift", "group": "permanent"},
]
BASE = {**FULL, "people": CREW, "orders": {"lines_per_hour": 240, "lines_per_order": [1, 3]}}
T = 1_800_000  # 06:30


def scenario(tmp_path, name="s", **changes):
    path = tmp_path / f"{name}.yaml"
    path.write_text(yaml.safe_dump({**BASE, **changes}), encoding="utf-8")
    return path


def log_of(tmp_path, *overrides, seed=0, **changes):
    path = scenario(tmp_path, f"s{len(list(tmp_path.iterdir()))}", **changes)
    return run(RunSpec(scenario=path, seed=seed, overrides=tuple(overrides))).log


def reassign(task, worker="W05", t="06:30"):
    return ReassignOverride(t=t, type="reassign", task=task, worker=worker)


def send(vehicle, to="D2", t="06:30"):
    return SendVehicleOverride(t=t, type="send_vehicle", vehicle=vehicle, to=to)


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    return log_of(tmp_path_factory.mktemp("base"))


def waiting_at(log, t):
    visible = {e.task: e.t for e in of(log, "task_visible")}
    assigned = {e.task: e.t for e in of(log, "assign")}
    return [k for k, v in visible.items() if v < t < assigned.get(k, 10**12) and k[0] == "T"]


def test_reassign_gives_a_waiting_task_to_the_named_worker(tmp_path, base):
    task = waiting_at(base, T)[-1]  # the newest: no policy would pick it next
    log = log_of(tmp_path, reassign(task))
    (o,) = of(log, "override")
    assert (o.t, o.applied, o.spec["task"], o.spec["worker"]) == (T, True, task, "W05")
    (a,) = of(log, "assign", task=task)
    assert (a.agent, a.policy, a.reason) == ("W05", "override", "Supervisor override")


def test_reassign_to_a_busy_worker_waits_for_their_task_to_end(tmp_path, base):
    task = waiting_at(base, T)[-1]
    log = log_of(tmp_path, reassign(task))
    (a,) = of(log, "assign", task=task)
    others = [e for e in of(log, "assign", agent="W05") if T <= e.t < a.t]
    assert a.t > T and not others  # W05 is mid-task at 06:30
    assert a.t in [d.t for d in of(log, "task_done", agent="W05")]  # takes it as that ends


def test_holding_a_task_wakes_only_its_worker():
    from support import bare_world

    from swarmshift.sim.work import PickTask

    w = bare_world()
    w.tasks["T0001"] = PickTask(id="T0001", created_s=0.0, lines=())
    w.waiters = {"W01": w.env.event(), "W05": w.env.event()}
    w.hold("T0001", "W05")
    assert w.held == {"W05": ["T0001"]} and w.assignee == {"T0001": "W05"}
    assert "T0001" in w.assigned and list(w.waiters) == ["W01"]


def rejection(log):
    (o,) = of(log, "override")
    assert not o.applied
    return o.reason


def test_rejected_overrides_name_why(tmp_path, base):
    done = next(d.task for d in of(base, "task_done") if d.t < T and d.task[0] == "T")
    done_at = {d.task: d.t for d in of(base, "task_done")}
    busy = next(
        a for a in of(base, "assign") if a.t < T < done_at.get(a.task, 10**12) and a.task[0] == "T"
    )
    late = next(e.task for e in of(base, "task_created") if e.t > T)
    gone = of(base, "task_cancelled")[0]
    crew = [PersonSpec.model_validate(p) for p in CREW]
    seed = next(s for s in range(50) if absent_people(crew, 0.25, Streams(s).absences) == {"W05"})
    cases = [
        ((reassign("T9999"),), {}, "no task T9999"),
        ((reassign(late),), {}, f"{late} is not in the WMS yet"),
        ((reassign(done),), {}, f"{done} is already done"),
        ((reassign(busy.task),), {}, f"{busy.task} is already assigned to {busy.agent}"),
        ((reassign(gone.task, t="06:46"),), {}, f"{gone.task} was cancelled"),
        ((reassign(waiting_at(base, T)[0], worker="W02"),), {}, "W02 has no pick licence"),
        ((send("FL1", t="06:46"),), {}, "FL1 is parked; nobody is driving it"),
        (
            (send("RT1", t="06:31"),),
            {"breakdowns": [{"vehicle": "RT1", "from": "06:30", "until": "06:50"}]},
            "RT1 is down",
        ),
    ]
    for overrides, changes, reason in cases:
        assert rejection(log_of(tmp_path, *overrides, **changes)) == reason
    task = waiting_at(base, T)[0]
    absent = log_of(tmp_path, reassign(task), seed=seed, absent=0.25)
    assert rejection(absent) == "W05 is absent"


def test_send_vehicle_moves_its_driver_after_the_task(tmp_path, base):
    log = log_of(tmp_path, send("RT1"))
    (o,) = of(log, "override")
    assert o.applied and o.reason == "Sending RT1's driver W02 to D2"
    end = next(d.t for d in of(log, "task_done", agent="W02") if d.t >= T)
    (sent,) = [m for m in of(log, "move", agent="RT1") if m.t == end]
    assert "D2" in sent.path  # the drive there may run straight on into the next task
    assert not [m for m in of(base, "move", agent="RT1") if m.t == end and "D2" in m.path]


def test_the_log_before_an_override_is_identical(tmp_path, base):
    log = log_of(tmp_path, reassign(waiting_at(base, T)[-1]))

    def before(lg):
        return [e.model_dump() for e in lg.events if e.t < T]

    assert before(log) == before(base) and before(base)


def test_runs_without_overrides_keep_their_hash(tmp_path):
    path = scenario(tmp_path)
    plain = params_hash(RunSpec(scenario=path))
    assert params_hash(RunSpec(scenario=path, overrides=())) == plain
    assert params_hash(RunSpec(scenario=path, overrides=(reassign("T0042"),))) != plain


def test_overrides_go_into_the_header(tmp_path):
    scripted = [{"t": "06:40", "type": "send_vehicle", "vehicle": "RT1", "to": "D2"}]
    log = log_of(tmp_path, reassign("T0042"), overrides=scripted)
    assert log.header.params.overrides == [
        {"t": "06:30", "type": "reassign", "task": "T0042", "worker": "W05"},
        {"t": "06:40", "type": "send_vehicle", "vehicle": "RT1", "to": "D2"},
    ]
    assert len(of(log, "override")) == 2


def test_no_overrides_no_header_entry(base):
    assert base.header.params.overrides is None


def test_run_overrides_are_checked_like_the_scenarios(tmp_path):
    with pytest.raises(ValueError, match="overrides: worker W09 is not one of the people"):
        log_of(tmp_path, reassign("T0042", worker="W09"))


def test_a_run_that_repeats_its_scenarios_overrides_applies_each_once(tmp_path):
    """A branch sends back the overrides its log's header lists, the scenario's among them."""
    scripted = [{"t": "06:40", "type": "send_vehicle", "vehicle": "RT1", "to": "D2"}]
    path = scenario(tmp_path, overrides=scripted)
    once = run(RunSpec(scenario=path, overrides=(reassign("T0042"),))).log
    again = run(RunSpec(scenario=path, overrides=(send("RT1", t="06:40"), reassign("T0042")))).log
    assert again.header.params.overrides == once.header.params.overrides
    assert again.header.params_hash == once.header.params_hash
    assert len(of(again, "override")) == 2


def test_an_override_repeated_beyond_the_scenarios_is_kept(tmp_path):
    scripted = [{"t": "06:40", "type": "send_vehicle", "vehicle": "RT1", "to": "D2"}]
    path = scenario(tmp_path, overrides=scripted)
    twice = (send("RT1", t="06:40"), send("RT1", t="06:40"))
    log = run(RunSpec(scenario=path, overrides=twice)).log
    assert len(log.header.params.overrides) == 2
