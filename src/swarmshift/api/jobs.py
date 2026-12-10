"""Run jobs: the hosted API runs one simulation at a time, in a background thread.

A job writes its log into the runs folder under a readable id: `tiny-fifo-3`, then a suffix
for each thing the run changes, `-o130` for the order volume, `-a10` for staff absent,
`-m5` for scans missing, `-x` with 8 hex digits of a hash for overrides, and `-k` with the
initials of models named outright (`-kaftp`, or `-k0` for none). A log already
there is reused when its params hash matches the request, so asking for a precomputed run
costs nothing, and a log left by other code or data is recomputed.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import secrets
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from swarmshift.log.index import LOG_SUFFIX
from swarmshift.log.writer import write_log
from swarmshift.ml.store import MODELS_DIR, load_models, models_code
from swarmshift.sim.engine import RunResult, RunSpec, params_hash
from swarmshift.sim.overrides import as_strings

KEEP_FINISHED = 500  # finished jobs remembered for polling; older ones are forgotten

JobStatus = Literal["queued", "running", "done", "failed"]
RunFn = Callable[[RunSpec], RunResult]


class Job(BaseModel):
    id: str
    run_id: str
    status: JobStatus
    error: str | None = None


class QueueFull(Exception):
    pass


def run_id_for(scenario: str, spec: RunSpec) -> str:
    run_id = f"{scenario}-{spec.policy}-{spec.seed}"
    if spec.orders_pct != 100:
        run_id += f"-o{spec.orders_pct}"
    if spec.absent_pct is not None:
        run_id += f"-a{spec.absent_pct}"
    if spec.scans_missing_pct is not None:
        run_id += f"-m{spec.scans_missing_pct}"
    if spec.task_time_pct is not None:
        run_id += f"-t{spec.task_time_pct}"
    if spec.staff_pct is not None:
        run_id += f"-s{spec.staff_pct}"
    if spec.overrides:
        text = json.dumps([as_strings(o) for o in spec.overrides], sort_keys=True)
        run_id += f"-x{hashlib.sha256(text.encode()).hexdigest()[:8]}"
    if spec.models is not None:
        run_id += models_code(spec.models)
    return run_id


def _has_run(path: Path, expected_hash: str) -> bool:
    try:
        header = json.loads(gzip.decompress(path.read_bytes()))["header"]
        return header["params_hash"] == expected_hash
    except (OSError, ValueError, KeyError, TypeError):
        return False


class JobQueue:
    def __init__(
        self, runs_dir: Path, run_fn: RunFn, max_pending: int, models_dir: Path = MODELS_DIR
    ) -> None:
        self._runs_dir = runs_dir
        self._run_fn = run_fn
        self._models_dir = models_dir
        self._max_pending = max_pending
        self._lock = threading.Lock()
        self._jobs: dict[str, Job] = {}
        self._open: dict[str, str] = {}  # run id -> id of its queued or running job
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="swarmshift-run")

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def submit(self, run_id: str, spec: RunSpec) -> Job:
        path = self._runs_dir / f"{run_id}{LOG_SUFFIX}"
        with self._lock:
            if run_id in self._open:
                return self._jobs[self._open[run_id]]
            if _has_run(path, self._hash(spec)):
                return self._remember(Job(id=secrets.token_hex(8), run_id=run_id, status="done"))
            if len(self._open) >= self._max_pending:
                raise QueueFull
            job = self._remember(Job(id=secrets.token_hex(8), run_id=run_id, status="queued"))
            self._open[run_id] = job.id
        self._executor.submit(self._work, job.id, spec, path)
        return job

    def _hash(self, spec: RunSpec) -> str:
        models = load_models(spec.models, spec.policy, self._models_dir, load=False)
        return params_hash(spec, models)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _remember(self, job: Job) -> Job:
        self._jobs[job.id] = job
        finished = [j for j in self._jobs.values() if j.status in ("done", "failed")]
        for old in finished[: max(0, len(finished) - KEEP_FINISHED)]:
            del self._jobs[old.id]
        return job

    def _set(self, job_id: str, **changes: object) -> None:
        with self._lock:
            job = self._jobs[job_id].model_copy(update=changes)
            if job.status in ("done", "failed"):
                self._open.pop(job.run_id, None)
            self._remember(job)

    def _work(self, job_id: str, spec: RunSpec, path: Path) -> None:
        self._set(job_id, status="running")
        tmp = path.with_name(path.name + ".tmp")
        try:
            if not _has_run(path, self._hash(spec)):
                write_log(self._run_fn(spec).log, tmp)
                os.replace(tmp, path)  # readers never see a half-written log
        except Exception as exc:
            tmp.unlink(missing_ok=True)
            self._set(job_id, status="failed", error=str(exc) or type(exc).__name__)
        else:
            self._set(job_id, status="done")
