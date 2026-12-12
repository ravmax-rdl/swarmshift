"""Running a new scenario from the API: the hosted prototype's input step (spec §5.9)."""

import gzip
import json
import re
import shutil
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from swarmshift.api.app import create_app
from swarmshift.sim.engine import run

GOLDEN = Path("tests/golden/tiny-fifo-0.json.gz")
PAGES = "https://swarmshift.pages.dev"
OVERRIDE = {"t": "06:20", "type": "reassign", "task": "T0030", "worker": "W01"}


@pytest.fixture
def runs(tmp_path):
    d = tmp_path / "runs"
    d.mkdir()
    return d


def header_of(path: Path) -> dict:
    return json.loads(gzip.decompress(path.read_bytes()))["header"]


def wait_for(client: TestClient, job_id: str, timeout_s: float = 30) -> dict:
    deadline = time.monotonic() + timeout_s
    while True:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        assert time.monotonic() < deadline, f"job still {job['status']}"
        time.sleep(0.05)


def test_options_list_scenarios_policies_and_bounds(runs):
    options = TestClient(create_app(runs)).get("/api/options").json()
    assert "tiny" in options["scenarios"]
    assert "fifo" in options["policies"]
    assert options["bounds"]["seed"] == [0, 999]  # all of them: test_options_report_the_new_bounds


def test_a_new_run_is_computed_and_served(runs):
    client = TestClient(create_app(runs))
    r = client.post("/api/runs", json={"scenario": "tiny", "policy": "fifo", "seed": 3})
    assert r.status_code == 202
    job = wait_for(client, r.json()["id"])
    assert job == {**job, "status": "done", "run_id": "tiny-fifo-3", "error": None}
    log = client.get("/api/runs/tiny-fifo-3")
    assert log.status_code == 200
    assert json.loads(gzip.decompress(log.content))["header"]["run"]["seed"] == 3
    assert "tiny-fifo-3" in [r["id"] for r in client.get("/api/runs").json()]


def test_order_volume_is_part_of_the_run(runs):
    client = TestClient(create_app(runs, models_dir=runs / "no-models"))
    r = client.post("/api/runs", json={"scenario": "tiny", "seed": 0, "orders_pct": 130})
    job = wait_for(client, r.json()["id"])
    assert job["run_id"] == "tiny-fifo-0-o130"
    params = header_of(runs / "tiny-fifo-0-o130.json.gz")["params"]
    assert params == {
        "orders_pct": 130,
        "policy": None,
        "absent_pct": None,
        "scans_missing_pct": None,
        "overrides": None,
        "orders_file": None,
        "task_time_pct": None,
        "staff_pct": None,
        "models": None,
        "model_files": None,
    }


def test_an_existing_run_is_reused_not_recomputed(runs):
    shutil.copy(GOLDEN, runs / "tiny-fifo-0.json.gz")
    before = (runs / "tiny-fifo-0.json.gz").stat().st_mtime_ns
    calls = []
    client = TestClient(create_app(runs, run_fn=lambda spec: calls.append(spec) or run(spec)))
    r = client.post("/api/runs", json={"scenario": "tiny", "seed": 0})
    assert r.json()["status"] == "done" and r.json()["run_id"] == "tiny-fifo-0"
    assert calls == [] and (runs / "tiny-fifo-0.json.gz").stat().st_mtime_ns == before


def test_a_stale_run_is_recomputed(runs):
    raw = json.loads(gzip.decompress(GOLDEN.read_bytes()))
    raw["header"]["params_hash"] = "0000000000000000"  # made by other code or data
    (runs / "tiny-fifo-0.json.gz").write_bytes(gzip.compress(json.dumps(raw).encode()))
    client = TestClient(create_app(runs))
    job = wait_for(client, client.post("/api/runs", json={"scenario": "tiny"}).json()["id"])
    assert job["status"] == "done"
    assert (runs / "tiny-fifo-0.json.gz").read_bytes() == GOLDEN.read_bytes()


@pytest.mark.parametrize(
    "body",
    [
        {"scenario": "tiny", "seed": 1000},
        {"scenario": "tiny", "orders_pct": 49},
        {"scenario": "tiny", "orders_pct": 201},
        {"scenario": "tiny", "policy": "nope"},
        {"scenario": "../secret"},
        {"scenario": "no-such-scenario"},
        {"scenario": "tiny", "staff": 99},
        {"scenario": "tiny", "absent_pct": 51},
        {"scenario": "tiny", "scans_missing_pct": -1},
        {"scenario": "tiny", "overrides": [OVERRIDE] * 21},
        {"scenario": "tiny", "overrides": [{**OVERRIDE, "worker": "W09"}]},
        {"scenario": "tiny", "overrides": [{**OVERRIDE, "t": "09:00"}]},
        {"scenario": "tiny", "overrides": [{"t": "06:20", "type": "teleport"}]},
    ],
)
def test_bad_requests_are_rejected(runs, body):
    r = TestClient(create_app(runs)).post("/api/runs", json=body)
    assert r.status_code == 422
    assert list(runs.iterdir()) == []


def test_unknown_job_is_404(runs):
    assert TestClient(create_app(runs)).get("/api/jobs/nope").status_code == 404


def blocking_run_fn():
    release = threading.Event()

    def run_fn(spec):
        release.wait(timeout=30)
        return run(spec)

    return run_fn, release


def test_the_same_run_asked_twice_shares_one_job(runs):
    run_fn, release = blocking_run_fn()
    client = TestClient(create_app(runs, run_fn=run_fn))
    first = client.post("/api/runs", json={"scenario": "tiny", "seed": 5}).json()
    second = client.post("/api/runs", json={"scenario": "tiny", "seed": 5}).json()
    release.set()
    assert second["id"] == first["id"]
    assert wait_for(client, first["id"])["status"] == "done"


def test_a_full_queue_answers_429(runs):
    run_fn, release = blocking_run_fn()
    client = TestClient(create_app(runs, run_fn=run_fn, max_pending=1))
    first = client.post("/api/runs", json={"scenario": "tiny", "seed": 1})
    busy = client.post("/api/runs", json={"scenario": "tiny", "seed": 2})
    release.set()
    assert first.status_code == 202 and busy.status_code == 429
    assert wait_for(client, first.json()["id"])["status"] == "done"


def test_a_failed_run_reports_its_error_and_leaves_no_file(runs):
    def run_fn(spec):
        raise RuntimeError("boom")

    client = TestClient(create_app(runs, run_fn=run_fn))
    job = wait_for(client, client.post("/api/runs", json={"scenario": "tiny"}).json()["id"])
    assert (job["status"], job["error"]) == ("failed", "boom")
    assert list(runs.iterdir()) == []


def test_the_viewer_origin_may_post_json(runs):
    client = TestClient(create_app(runs, cors_origins=[PAGES]))
    r = client.options(
        "/api/runs",
        headers={
            "Origin": PAGES,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == PAGES


def test_options_report_the_new_bounds(runs):
    bounds = TestClient(create_app(runs)).get("/api/options").json()["bounds"]
    assert bounds == {
        "seed": [0, 999],
        "orders_pct": [50, 200],
        "absent_pct": [0, 50],
        "scans_missing_pct": [0, 50],
    }


def test_api_takes_absence_missing_scans_and_overrides(runs):
    client = TestClient(create_app(runs))
    body = {"scenario": "tiny", "absent_pct": 34, "scans_missing_pct": 20, "overrides": [OVERRIDE]}
    job = wait_for(client, client.post("/api/runs", json=body).json()["id"])
    assert job["status"] == "done"
    params = header_of(runs / f"{job['run_id']}.json.gz")["params"]
    assert (params["absent_pct"], params["scans_missing_pct"]) == (34, 20)
    assert params["overrides"] == [OVERRIDE]


def test_api_run_ids_name_what_changed():
    from swarmshift.api.jobs import run_id_for
    from swarmshift.sim.engine import RunSpec
    from swarmshift.sim.scenario import ReassignOverride

    tiny = Path("data/scenarios/tiny.yaml")
    reassign = ReassignOverride(**OVERRIDE)
    spec = RunSpec(
        scenario=tiny,
        seed=2,
        orders_pct=130,
        absent_pct=10,
        scans_missing_pct=0,
        overrides=(reassign,),
    )
    rid = run_id_for("tiny", spec)
    assert re.fullmatch(r"tiny-fifo-2-o130-a10-m0-x[0-9a-f]{8}", rid)
    other = spec.model_copy(update={"overrides": (reassign.model_copy(update={"t": "06:21"}),)})
    assert run_id_for("tiny", other) != rid
    assert run_id_for("tiny", RunSpec(scenario=tiny, seed=2)) == "tiny-fifo-2"


def test_run_ids_name_scaled_task_times_and_staffing():
    from swarmshift.api.jobs import run_id_for
    from swarmshift.sim.engine import RunSpec

    spec = RunSpec(scenario=Path("data/scenarios/peak.yaml"), task_time_pct=80, staff_pct=120)
    assert run_id_for("peak", spec) == "peak-fifo-0-t80-s120"


def test_a_branch_repeating_its_scenarios_overrides_is_named_as_without_them(runs, tmp_path):
    """The viewer branches by sending back every override its log lists, then one more."""
    scenarios = tmp_path / "scenarios"
    scenarios.mkdir()
    tiny = Path("data/scenarios/tiny.yaml").resolve()
    (scenarios / "tiny-scripted.yaml").write_text(
        f"name: tiny-scripted\nextends: {tiny}\noverrides:\n  - {json.dumps(OVERRIDE)}\n",
        encoding="utf-8",
    )
    client = TestClient(create_app(runs, scenarios_dir=scenarios))
    body = {"scenario": "tiny-scripted", "overrides": [OVERRIDE]}
    job = wait_for(client, client.post("/api/runs", json=body).json()["id"])
    assert (job["status"], job["run_id"]) == ("done", "tiny-scripted-fifo-0")
    assert header_of(runs / "tiny-scripted-fifo-0.json.gz")["params"]["overrides"] == [OVERRIDE]
