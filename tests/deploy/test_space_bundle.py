import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("deploy_space", ROOT / "scripts" / "deploy_space.py")
deploy_space = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy_space)


def test_bundle_has_what_the_space_needs(tmp_path):
    out = deploy_space.build_space_bundle(ROOT, tmp_path / "bundle")
    for rel in [
        "Dockerfile",
        "README.md",
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        "src/swarmshift/__init__.py",
        "data/scenarios/tiny.yaml",
        "data/assumptions.yaml",
        "models/models.json",
        "models/forecaster.txt",
        "models/task_times.txt",
        "models/anomaly.npz",
    ]:
        assert (out / rel).is_file(), rel
    front = (out / "README.md").read_text(encoding="utf-8").split("---")[1]
    assert "sdk: docker" in front and "app_port: 7860" in front


def test_bundle_leaves_out_web_tests_runs_and_raw_data(tmp_path):
    (ROOT / "data" / "raw").mkdir(exist_ok=True)
    marker = ROOT / "data" / "raw" / "zz-test-marker.txt"
    marker.write_text("raw", encoding="utf-8")
    try:
        out = deploy_space.build_space_bundle(ROOT, tmp_path / "bundle")
    finally:
        marker.unlink()
    for rel in ["web", "tests", "runs", "data/raw", "docs", ".git"]:
        assert not (out / rel).exists(), rel
    assert not list(out.rglob("__pycache__"))


def test_bundle_replaces_an_existing_folder(tmp_path):
    out = tmp_path / "bundle"
    out.mkdir()
    (out / "stale.txt").write_text("old", encoding="utf-8")
    deploy_space.build_space_bundle(ROOT, out)
    assert not (out / "stale.txt").exists()


def test_space_metadata_fits_hub_limits(tmp_path):
    out = deploy_space.build_space_bundle(ROOT, tmp_path / "bundle")
    front = (out / "README.md").read_text(encoding="utf-8").split("---")[1]
    fields = dict(line.split(": ", 1) for line in front.strip().splitlines())
    assert len(fields["short_description"]) <= 60, fields["short_description"]
