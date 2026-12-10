"""FastAPI app: list, serve and run simulations, and serve the built viewer at `/`.

Run ids come straight from the URL, so they are checked against a strict pattern and the
resolved path must stay inside the runs folder (Review Focus 5). A new run is requested by
scenario name, never by path, and every parameter is bounded (spec §5.9).
"""

from __future__ import annotations

import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from swarmshift.api.jobs import Job, JobQueue, QueueFull, RunFn, run_id_for
from swarmshift.grid.suites import SUITES
from swarmshift.log.index import LOG_SUFFIX, RunInfo, build_index
from swarmshift.log.models import SCHEMA_VERSION
from swarmshift.ml.store import MANIFEST, MODELS_DIR, ModelError, load_models, resolve_names
from swarmshift.policies.base import policy_names
from swarmshift.sim.engine import RunResult, RunSpec, run
from swarmshift.sim.overrides import new_overrides, run_overrides
from swarmshift.sim.rng import MAX_FAULT_PCT, MAX_ORDERS_PCT, MAX_SEED, MIN_ORDERS_PCT, MIN_SEED
from swarmshift.sim.scenario import MAX_OVERRIDES, Override, load_scenario

RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,100}$")
SCENARIO_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
SCENARIOS_DIR = Path("data/scenarios")
DEMO_SCENARIOS = ("peak", "scans20")  # the reviewer path's subset (spec §5.9), at seed 0
MAX_PENDING = 8  # queued or running jobs; more answer 429 so a busy Space stays responsive


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: str = Field(pattern=SCENARIO_NAME.pattern)
    policy: str = "fifo"
    seed: int = Field(default=0, ge=MIN_SEED, le=MAX_SEED)
    orders_pct: int = Field(default=100, ge=MIN_ORDERS_PCT, le=MAX_ORDERS_PCT)
    absent_pct: int | None = Field(default=None, ge=0, le=MAX_FAULT_PCT)
    scans_missing_pct: int | None = Field(default=None, ge=0, le=MAX_FAULT_PCT)
    overrides: list[Override] = Field(default_factory=list, max_length=MAX_OVERRIDES)
    models: list[str] | None = None  # trained models by name; null: the kept ones


def create_app(
    runs_dir: Path,
    static_dir: Path | None = None,
    cors_origins: list[str] | None = None,
    scenarios_dir: Path = SCENARIOS_DIR,
    run_fn: RunFn | None = None,
    max_pending: int = MAX_PENDING,
    models_dir: Path = MODELS_DIR,
) -> FastAPI:
    runs_dir = Path(runs_dir).resolve()
    scenarios_dir = Path(scenarios_dir).resolve()
    if run_fn is None:

        def run_fn(spec: RunSpec) -> RunResult:
            return run(spec, models=load_models(spec.models, spec.policy, models_dir))

    jobs = JobQueue(runs_dir, run_fn, max_pending, models_dir)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        jobs.shutdown()

    app = FastAPI(
        title="Swarmshift API",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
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

    @app.get("/api/summary/{suite}")
    def suite_summary(suite: str) -> FileResponse:
        """A grid suite's summary.json, for the KPI board."""
        if suite not in SUITES:
            raise HTTPException(status_code=404)
        path = runs_dir / SUITES[suite].summary_file
        if not path.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(path, media_type="application/json")

    @app.get("/api/models")
    def models_manifest() -> FileResponse:
        """models.json: the trained models' offline figures, tuning and keep-or-drop verdicts."""
        path = Path(models_dir) / MANIFEST
        if not path.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(path, media_type="application/json")

    def scenario_names() -> list[str]:
        return sorted(p.stem for p in scenarios_dir.glob("*.yaml") if SCENARIO_NAME.match(p.stem))

    @app.get("/api/options")
    def options() -> dict[str, object]:
        return {
            "scenarios": scenario_names(),
            "policies": policy_names(),
            "bounds": {
                "seed": [MIN_SEED, MAX_SEED],
                "orders_pct": [MIN_ORDERS_PCT, MAX_ORDERS_PCT],
                "absent_pct": [0, MAX_FAULT_PCT],
                "scans_missing_pct": [0, MAX_FAULT_PCT],
            },
        }

    @app.post("/api/runs", status_code=202)
    def start_run(req: RunRequest) -> Job:
        if req.scenario not in scenario_names():
            raise HTTPException(status_code=422, detail=f"unknown scenario '{req.scenario}'")
        if req.policy not in policy_names():
            raise HTTPException(status_code=422, detail=f"unknown policy '{req.policy}'")
        path = scenarios_dir / f"{req.scenario}.yaml"
        scenario = load_scenario(path)
        models = None if req.models is None else tuple(req.models)
        try:  # a request naming exactly the kept models is the default run, and named as one
            if models is not None and resolve_names(
                models, req.policy, models_dir
            ) == resolve_names(None, req.policy, models_dir):
                models = None
        except ModelError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        spec = RunSpec(
            models=models,
            scenario=path,
            policy=req.policy,
            seed=req.seed,
            orders_pct=req.orders_pct,
            absent_pct=req.absent_pct,
            scans_missing_pct=req.scans_missing_pct,
            # A branch repeats the scenario's own overrides; they don't name the run.
            overrides=new_overrides(scenario, tuple(req.overrides)),
        )
        try:  # the same check a run makes, so a bad override is a 422, not a failed job
            run_overrides(scenario, spec.overrides)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        try:
            return jobs.submit(run_id_for(req.scenario, spec), spec)
        except QueueFull:
            raise HTTPException(status_code=429, detail="busy: try again in a minute") from None

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: str) -> Job:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404)
        return job

    if static_dir is not None:
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="viewer")
    return app


def ensure_demo_runs(
    runs_dir: Path,
    scenarios: tuple[str, ...] = DEMO_SCENARIOS,
    scenarios_dir: Path = SCENARIOS_DIR,
    workers: int | None = None,
) -> list[Path]:
    """The logs to replay, sorted. With none in the folder, run the demo's subset first:
    each scenario under every policy at seed 0, as `swarmshift grid` would, with its
    summary.json."""
    from swarmshift.grid.runner import run_grid, write_summary
    from swarmshift.grid.suites import grid_command, suite_runs
    from swarmshift.grid.summary import summarize

    runs_dir = Path(runs_dir)
    existing = sorted(runs_dir.glob(f"*{LOG_SUFFIX}"))
    if existing:
        return existing
    print(f"no runs in {runs_dir}: running {', '.join(scenarios)} under every policy, seed 0")
    runs = suite_runs("main", [0], scenarios)
    rows = run_grid(runs, runs_dir, workers or os.cpu_count() or 1, scenarios_dir)
    command = grid_command("main", [0], scenarios, None, scenarios_dir)
    write_summary(summarize("main", command, rows), runs_dir / SUITES["main"].summary_file)
    return sorted(runs_dir.glob(f"*{LOG_SUFFIX}"))
