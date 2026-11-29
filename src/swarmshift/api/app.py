"""FastAPI app: list and serve run logs, and serve the built viewer at `/`.

Run ids come straight from the URL, so they are checked against a strict pattern and the
resolved path must stay inside the runs folder (Review Focus 5).
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from swarmshift.log.index import LOG_SUFFIX, RunInfo, build_index
from swarmshift.log.models import SCHEMA_VERSION

RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,100}$")
DEMO_SCENARIO = Path("data/scenarios/tiny.yaml")
DEMO_RUN = "tiny-fifo-0"


def create_app(
    runs_dir: Path, static_dir: Path | None = None, cors_origins: list[str] | None = None
) -> FastAPI:
    runs_dir = Path(runs_dir).resolve()
    app = FastAPI(title="Swarmshift API", docs_url="/api/docs", openapi_url="/api/openapi.json")
    if cors_origins:
        app.add_middleware(
            CORSMiddleware, allow_origins=cors_origins, allow_methods=["GET", "POST"]
        )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "schema_version": SCHEMA_VERSION}

    @app.get("/api/runs")
    def runs() -> list[RunInfo]:
        return build_index(runs_dir)

    @app.get("/api/runs/{run_id}")
    def run_log(run_id: str) -> FileResponse:
        if not RUN_ID.match(run_id):
            raise HTTPException(status_code=404)
        path = (runs_dir / f"{run_id}{LOG_SUFFIX}").resolve()
        if path.parent != runs_dir or not path.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(path, media_type="application/gzip")

    if static_dir is not None:
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="viewer")
    return app


def ensure_demo_runs(runs_dir: Path) -> list[Path]:
    """Make sure there is something to replay: run the tiny scenario if the folder is empty."""
    from swarmshift.log.writer import write_log
    from swarmshift.sim.engine import RunSpec, run

    runs_dir = Path(runs_dir)
    existing = sorted(runs_dir.glob(f"*{LOG_SUFFIX}"))
    if existing:
        return existing
    out = runs_dir / f"{DEMO_RUN}{LOG_SUFFIX}"
    write_log(run(RunSpec(scenario=DEMO_SCENARIO, seed=0)).log, out)
    return [out]
