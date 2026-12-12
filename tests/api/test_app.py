import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from swarmshift.api.app import create_app, ensure_demo_runs
from swarmshift.log.models import SCHEMA_VERSION

GOLDEN = Path("tests/golden/tiny-fifo-0.json.gz")


@pytest.fixture
def runs(tmp_path):
    d = tmp_path / "runs"
    d.mkdir()
    shutil.copy(GOLDEN, d / "tiny-fifo-0.json.gz")
    (tmp_path / "secret.txt").write_text("do not serve", encoding="utf-8")
    return d


def test_health(runs):
    r = TestClient(create_app(runs)).get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok", "schema_version": SCHEMA_VERSION}


def test_lists_runs(runs):
    r = TestClient(create_app(runs)).get("/api/runs")
    assert [run["id"] for run in r.json()] == ["tiny-fifo-0"]
    assert r.json()[0]["policy"] == "fifo"


def test_serves_a_run_unchanged(runs):
    r = TestClient(create_app(runs)).get("/api/runs/tiny-fifo-0")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/gzip"
    assert r.content == GOLDEN.read_bytes()


@pytest.mark.parametrize(
    "path",
    [
        "/api/runs/..%2Fsecret.txt",
        "/api/runs/..%2F..%2Fetc%2Fpasswd",
        "/api/runs/.hidden",
        "/api/runs/nope",
    ],
)
def test_bad_run_ids_are_404(runs, path):  # Review Focus 5
    assert TestClient(create_app(runs)).get(path).status_code == 404


def test_serves_a_suites_summary(runs):
    (runs / "summary.json").write_text('{"suite": "main"}', encoding="utf-8")
    (runs / "sensitivity.json").write_text('{"suite": "sensitivity"}', encoding="utf-8")
    client = TestClient(create_app(runs))
    main = client.get("/api/summary/main")
    assert main.status_code == 200 and main.json() == {"suite": "main"}
    assert main.headers["content-type"] == "application/json"
    assert client.get("/api/summary/sensitivity").json() == {"suite": "sensitivity"}


@pytest.mark.parametrize("suite", ["main", "nope", "..%2Fsecret.txt"])
def test_a_missing_summary_or_unknown_suite_is_404(runs, suite):
    assert TestClient(create_app(runs)).get(f"/api/summary/{suite}").status_code == 404


def test_serves_the_models_manifest(runs, tmp_path):
    models = tmp_path / "models"
    models.mkdir()
    (models / "models.json").write_text('{"kept": ["task_times"]}', encoding="utf-8")
    r = TestClient(create_app(runs, models_dir=models)).get("/api/models")
    assert r.status_code == 200 and r.json() == {"kept": ["task_times"]}
    assert r.headers["content-type"] == "application/json"


def test_no_models_manifest_is_404(runs, tmp_path):
    assert TestClient(create_app(runs, models_dir=tmp_path)).get("/api/models").status_code == 404


def test_serves_the_built_viewer(runs, tmp_path):
    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text("<p>viewer</p>", encoding="utf-8")
    client = TestClient(create_app(runs, static_dir=static))
    assert client.get("/").text == "<p>viewer</p>"
    assert client.get("/api/health").status_code == 200


def test_cors_allows_configured_origin(runs):
    client = TestClient(create_app(runs, cors_origins=["https://swarmshift.pages.dev"]))
    r = client.get("/api/health", headers={"Origin": "https://swarmshift.pages.dev"})
    assert r.headers["access-control-allow-origin"] == "https://swarmshift.pages.dev"
    other = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_demo_runs_are_created_only_when_missing(tmp_path):
    runs = tmp_path / "runs"
    made = ensure_demo_runs(runs, scenarios=("tiny",), workers=2)
    names = [f"tiny-{p}-0.json.gz" for p in ("fifo", "greedy", "hungarian", "swarmshift")]
    assert [p.name for p in made] == names
    summary = json.loads((runs / "summary.json").read_text(encoding="utf-8"))
    assert summary["command"] == "swarmshift grid --suite main --seeds 0 --scenario tiny"
    assert len(summary["runs"]) == 4
    before = made[0].stat().st_mtime_ns
    assert ensure_demo_runs(runs) == made and made[0].stat().st_mtime_ns == before


@pytest.mark.slow
def test_demo_runs_peak_and_scans20_under_every_policy(tmp_path):
    made = ensure_demo_runs(tmp_path)
    assert len(made) == 8 and made[0].name == "peak-fifo-0.json.gz"
    assert {p.name.split("-")[0] for p in made} == {"peak", "scans20"}
