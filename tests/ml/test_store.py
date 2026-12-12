"""Which models a run uses, where they come from, and how a run is named by them."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from swarmshift.api.app import create_app
from swarmshift.api.jobs import run_id_for
from swarmshift.log.writer import read_log
from swarmshift.ml.store import (
    MODEL_NAMES,
    ModelError,
    ModelSet,
    load_models,
    read_manifest,
    resolve_names,
    update_manifest,
)
from swarmshift.sim.engine import RunSpec, params_hash, run

TINY = Path("data/scenarios/tiny.yaml")
TINY_FULL = Path("data/scenarios/tiny-full.yaml")
FILES = {"forecaster": "forecaster.txt", "task_times": "task_times.txt", "anomaly": "anomaly.npz"}


def models_dir(tmp_path: Path, kept: list[str], files: tuple[str, ...] = (), tuned=None) -> Path:
    d = tmp_path / "models"
    d.mkdir()
    for name in files:
        (d / FILES[name]).write_text(f"stand-in for {name}", encoding="utf-8")
    manifest: dict = {"kept": kept}
    if tuned is not None:
        manifest["tuned"] = {"params": tuned}
    (d / "models.json").write_text(json.dumps(manifest), encoding="utf-8")
    return d


def test_a_model_asked_for_by_name_must_be_there(tmp_path):
    d = models_dir(tmp_path, kept=[])
    with pytest.raises(ModelError, match="forecaster.txt"):
        resolve_names(("forecaster",), "swarmshift", d)
    with pytest.raises(ModelError, match="tuned"):
        resolve_names(("tuned",), "swarmshift", d)


def test_the_default_is_the_kept_models_that_are_present(tmp_path):
    d = models_dir(tmp_path, kept=["forecaster", "task_times"], files=("task_times",))
    assert resolve_names(None, "swarmshift", d) == ("task_times",)


def test_no_models_folder_means_no_models(tmp_path):
    assert resolve_names(None, "swarmshift", tmp_path / "nowhere") == ()
    assert load_models(None, "swarmshift", tmp_path / "nowhere") == ModelSet.none()


def test_baselines_keep_only_the_task_time_model(tmp_path):
    d = models_dir(tmp_path, kept=[], files=tuple(FILES), tuned={"k_star": 2})
    assert resolve_names(MODEL_NAMES, "fifo", d) == ("task_times",)
    assert resolve_names(MODEL_NAMES, "swarmshift", d) == MODEL_NAMES


def test_unknown_model_names_are_refused():
    with pytest.raises(ValueError, match="oracle"):
        RunSpec(scenario=TINY, models=("oracle",))


def test_tuned_values_sit_between_the_defaults_and_a_runs_own(tmp_path):
    d = models_dir(tmp_path, kept=["tuned"], tuned={"k_star": 2, "a": 2.0})
    models = load_models(None, "swarmshift", d)
    assert models.names() == ["tuned"]
    spec = RunSpec(scenario=TINY_FULL, policy="swarmshift", policy_params={"a": 1.5})
    params = run(spec, models=models).log.header.params
    assert (params.policy["k_star"], params.policy["a"]) == (2, 1.5)
    assert params.models == ["tuned"]
    assert params.model_files["tuned"].startswith("models.json#")


def test_a_run_without_models_says_so(tmp_path):
    params = run(RunSpec(scenario=TINY), models=ModelSet.none()).log.header.params
    assert params.models is None and params.model_files is None


def test_run_ids_name_explicit_models():
    peak = Path("data/scenarios/peak.yaml")
    every = RunSpec(scenario=peak, policy="swarmshift", models=MODEL_NAMES)
    assert run_id_for("peak", every) == "peak-swarmshift-0-kaftp"
    assert run_id_for("peak", every.model_copy(update={"models": ()})) == "peak-swarmshift-0-k0"
    assert run_id_for("peak", RunSpec(scenario=peak, policy="swarmshift")) == "peak-swarmshift-0"


def test_the_params_hash_names_the_models_and_is_unchanged_without(tmp_path):
    golden = read_log(Path("tests/golden/tiny-fifo-0.json.gz")).header.params_hash
    spec = RunSpec(scenario=TINY)
    assert params_hash(spec, ModelSet.none()) == golden
    tuned = load_models(("tuned",), "swarmshift", models_dir(tmp_path, [], tuned={"k_star": 2}))
    swarm = RunSpec(scenario=TINY_FULL, policy="swarmshift")
    assert params_hash(swarm, tuned) != params_hash(swarm, ModelSet.none())


def test_manifest_sections_are_written_sorted_and_rounded(tmp_path):
    update_manifest(tmp_path, "tuned", {"params": {"b": 0.123456, "a": 1}})
    update_manifest(tmp_path, "kept", ["tuned"])
    text = (tmp_path / "models.json").read_text(encoding="utf-8")
    tuned = {"params": {"a": 1, "b": 0.1235}}
    assert read_manifest(tmp_path) == {"kept": ["tuned"], "tuned": tuned}
    assert text.index('"kept"') < text.index('"tuned"') and text.endswith("\n")


@pytest.mark.parametrize(("models", "suffix"), [(["task_times"], ""), ([], "-k0")])
def test_an_api_request_naming_the_kept_models_is_the_default_run(tmp_path, models, suffix):
    d = models_dir(tmp_path, kept=["task_times"], files=("task_times",))
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(runs, models_dir=d, run_fn=lambda spec: (_ for _ in ()).throw(RuntimeError()))
    with TestClient(app) as client:
        body = {"scenario": "tiny", "policy": "fifo", "models": models}
        response = client.post("/api/runs", json=body)
    assert response.status_code == 202
    assert response.json()["run_id"] == f"tiny-fifo-0{suffix}"


def test_an_api_request_for_a_model_that_is_not_there_is_422(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(runs, models_dir=models_dir(tmp_path, kept=[]))
    with TestClient(app) as client:
        body = {"scenario": "tiny", "policy": "swarmshift", "models": ["forecaster"]}
        response = client.post("/api/runs", json=body)
    assert response.status_code == 422
    assert "forecaster.txt" in response.json()["detail"]
