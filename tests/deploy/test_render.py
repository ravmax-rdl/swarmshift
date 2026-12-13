"""The Render blueprint and the API image it builds (docs/deploy.md)."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def api_service() -> dict:
    blueprint = yaml.safe_load((ROOT / "render.yaml").read_text(encoding="utf-8"))
    (service,) = blueprint["services"]
    return service


def dockerfile() -> str:
    return (ROOT / api_service()["dockerfilePath"]).read_text(encoding="utf-8")


def test_blueprint_is_a_free_docker_web_service_gated_on_ci():
    service = api_service()
    assert service["type"] == "web" and service["runtime"] == "docker"
    assert service["plan"] == "free"
    assert service["dockerContext"] == "."
    assert service["healthCheckPath"] == "/api/health"
    assert service["autoDeployTrigger"] == "checksPass"
    keys = {v["key"] for v in service["envVars"]}
    assert "SWARMSHIFT_CORS_ORIGINS" in keys


def test_everything_the_image_copies_is_in_the_repository():
    sources = []
    for line in dockerfile().splitlines():
        if line.startswith("COPY "):
            sources += line.split()[1:-1]
    assert {"uv.lock", "src", "data", "models"} <= set(sources)
    for src in sources:
        assert (ROOT / src).exists(), src


def test_image_serves_on_renders_port_with_openmp_for_lightgbm():
    text = dockerfile()
    assert "libgomp1" in text
    assert re.search(r"--host 0\.0\.0\.0 --port \\?\"\$PORT\\?\"", text)
    assert "\nUSER app" in text
