"""Run a grid's runs in parallel processes, keeping only the logs a suite asks for.

Each worker runs one RunSpec and sends back a row of metrics, so no log crosses a process
boundary. Kept logs go to a scratch folder inside the runs folder and move into place only
when every run has finished: a run that fails stops the grid, names itself, and leaves the
folder as it was.
"""

from __future__ import annotations

import multiprocessing
import os
import shutil
import tempfile
import traceback
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from swarmshift.api.jobs import run_id_for
from swarmshift.grid.metrics import run_metrics
from swarmshift.grid.suites import GridRun
from swarmshift.grid.summary import GridSummary, RunRow, dump_summary
from swarmshift.log.index import LOG_SUFFIX, write_index
from swarmshift.log.writer import write_log
from swarmshift.sim.engine import RunResult, RunSpec, run
from swarmshift.sim.scenario import SCENARIOS


class GridError(RuntimeError):
    """A run failed; the message names it."""


class Pool:
    """Worker processes that outlive one `map`, so a search can send them batch after batch.
    With one worker everything runs in this process."""

    def __init__(self, workers: int) -> None:
        self.workers = workers
        self._pool: ProcessPoolExecutor | None = None

    def __enter__(self) -> Pool:
        if self.workers > 1:
            # Workers start from a fork server, never by forking this process: the API server
            # and the demo have threads, and forking a threaded process can deadlock the child.
            # Windows has no fork server, and spawns them.
            methods = multiprocessing.get_all_start_methods()
            context = multiprocessing.get_context(
                "forkserver" if "forkserver" in methods else "spawn"
            )
            self._pool = ProcessPoolExecutor(max_workers=self.workers, mp_context=context)
        return self

    def __exit__(self, *exc: object) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=True, cancel_futures=True)
            self._pool = None

    def map[I, T](
        self,
        fn: Callable[[I], T],
        items: Iterable[I],
        on_done: Callable[[T, int, int], None] | None = None,
    ) -> list[T]:
        """`fn` of each item, in the items' order. `on_done` hears of each result as it
        finishes. The first failure cancels what is left and is raised."""
        items = list(items)
        results: list[Any] = [None] * len(items)
        count = 0

        def done(i: int, result: T) -> None:
            nonlocal count
            results[i] = result
            count += 1
            if on_done is not None:
                on_done(result, count, len(items))

        if self._pool is None:
            for i, item in enumerate(items):
                done(i, fn(item))
            return results
        index = {self._pool.submit(fn, item): i for i, item in enumerate(items)}
        pending: set[Future[T]] = set(index)
        while pending:
            finished, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in sorted(finished, key=index.__getitem__):
                if future.exception() is not None:
                    for other in pending:
                        other.cancel()
                    wait(pending)
                    raise future.exception()  # type: ignore[misc]
                done(index[future], future.result())
        return results


def pool_map[I, T](
    fn: Callable[[I], T],
    items: Iterable[I],
    workers: int,
    on_done: Callable[[T, int, int], None] | None = None,
) -> list[T]:
    """`fn` of each item, in the items' order, in `workers` processes. `on_done` hears of
    each result as it finishes. The first failure stops the pool and is raised."""
    with Pool(workers) as pool:
        return pool.map(fn, items, on_done)


def failure(name: str, exc: BaseException) -> GridError:
    """A worker's exception as a GridError naming the run and the line that raised it: sent
    back as text, since not every exception pickles."""
    last = traceback.extract_tb(exc.__traceback__)[-1]
    where = f" ({Path(last.filename).name}:{last.lineno})"
    return GridError(f"{name} failed: {type(exc).__name__}: {exc}{where}")


@dataclass(frozen=True)
class _Job:
    run: GridRun
    id: str
    spec: RunSpec
    log_to: Path | None


def _simulate(spec: RunSpec) -> RunResult:
    return run(spec)


def _work(job: _Job) -> RunRow:
    try:
        log = _simulate(job.spec).log
        if job.log_to is not None:
            write_log(log, job.log_to)
        metrics = run_metrics(log)
    except Exception as exc:
        raise failure(job.id, exc) from None
    r = job.run
    return RunRow(
        id=job.id,
        suite=r.suite,
        scenario=r.scenario,
        variant=r.variant,
        policy=r.policy,
        seed=r.seed,
        params_hash=log.header.params_hash,
        metrics=metrics,
    )


def spec_for(run: GridRun, scenarios_dir: Path = SCENARIOS) -> RunSpec:
    """The run spec a grid run makes, its scenario found by name in `scenarios_dir`."""
    return RunSpec(
        scenario=Path(scenarios_dir) / f"{run.scenario}.yaml",
        policy=run.policy,
        seed=run.seed,
        task_time_pct=run.task_time_pct,
        staff_pct=run.staff_pct,
        models=run.models,
    )


def _jobs(runs: list[GridRun], scenarios_dir: Path, scratch: Path) -> list[_Job]:
    jobs = []
    for r in runs:
        spec = spec_for(r, scenarios_dir)
        run_id = run_id_for(r.scenario, spec)
        jobs.append(
            _Job(r, run_id, spec, scratch / f"{run_id}{LOG_SUFFIX}" if r.keep_log else None)
        )
    return jobs


def run_grid(
    runs: list[GridRun],
    out: Path,
    workers: int,
    scenarios_dir: Path = SCENARIOS,
    on_done: Callable[[RunRow, int, int], None] | None = None,
) -> list[RunRow]:
    """Every run's row. Kept logs land in `out`, with `index.json` listing the folder.
    Raises GridError, leaving `out` as it was, when a run fails."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix=".grid-", dir=out))
    try:
        jobs = _jobs(runs, Path(scenarios_dir), scratch)
        rows = pool_map(_work, jobs, workers, on_done)
        kept = [j.log_to for j in jobs if j.log_to is not None]
        for path in kept:
            os.replace(path, out / path.name)
        if kept:
            write_index(out)
        return rows
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def write_summary(summary: GridSummary, path: Path) -> None:
    """Write the summary whole or not at all."""
    path = Path(path)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(dump_summary(summary), encoding="utf-8")
    os.replace(tmp, path)
