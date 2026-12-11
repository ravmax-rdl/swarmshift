"""`swarmshift tune` (spec §5.7): Optuna searches Swarmshift's parameters against FIFO.

A trial runs Swarmshift with its parameters on every scenario and tuning seed, with the
models that passed their offline tests switched on. Its value, lower is better, is the mean
over the scenarios of (idle / FIFO idle) + (blocked / FIFO blocked) + (wrong-location picks
/ FIFO's) - (on-time share - FIFO on-time share) / 5 points, each scenario taken as its
seeds' mean and each FIFO denominator at least 1 minute or 1 pick. FIFO itself scores 3.
Wrong-location picks joined on 11 Dec: without them the search traded them away (spec §5.7). The sampler is TPE with seed 0 and the defaults are
trial 0, so the search is the same every time and starts from where the rules stand.

The offline test: the best trial must beat the defaults on the check seeds, which the search
never saw. The manifest's `tuned` section records both values and whether it passed.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from swarmshift.grid.metrics import run_metrics
from swarmshift.grid.runner import Pool, failure
from swarmshift.grid.suites import TEST_SEEDS
from swarmshift.ml.store import (
    MODEL_NAMES,
    load_models,
    read_manifest,
    rounded,
    update_manifest,
)
from swarmshift.ml.train import TRAIN_SCENARIOS, seeds_text
from swarmshift.policies.swarmshift.params import SwarmshiftParams
from swarmshift.sim.engine import RunSpec, run
from swarmshift.sim.scenario import SCENARIOS

TRIALS = 200
TUNE_SEEDS = "120-127"  # 8 seeds: on 2, the search fitted their noise (spec §5.7)
CHECK_SEEDS = "102-111"
ON_TIME_POINTS = 0.05  # 5 percentage points of on-time share weigh as much as FIFO's idle
MIN_FIFO_MIN = 1.0  # a FIFO figure below 1 minute, or 1 pick, divides as 1
RELATIVE = ("idle_min", "blocked_min", "wrong_location_picks")  # each against FIFO's

# Decision 7's ranges. Integer bounds make an integer parameter.
SPACE: dict[str, tuple[float, float]] = {
    "theta_primary": (1.0, 15.0),
    "theta_other": (5.0, 30.0),
    "xi": (0.0, 3.0),
    "phi": (0.0, 2.0),
    "a": (0.0, 3.0),
    "b": (0.0, 2.0),
    "c": (0.0, 5.0),
    "d": (0.0, 1.0),
    "travel_weight": (0.0, 2.0),
    "k_star": (1, 5),
    "t_hold_s": (0.0, 180.0),
    "t_backout_s": (30.0, 300.0),
    "reserve_size": (0, 4),
    "reserve_release": (5.0, 150.0),
    "overflow_congestion_s": (0.0, 120.0),
}

Figures = Mapping[str, float | None]


def sample(trial) -> dict[str, float]:
    """A trial's parameters, drawn from SPACE."""
    params: dict[str, float] = {}
    for name, (lo, hi) in SPACE.items():
        if isinstance(lo, int) and isinstance(hi, int):
            params[name] = trial.suggest_int(name, lo, hi)
        else:
            params[name] = trial.suggest_float(name, lo, hi)
    return params


def defaults() -> dict[str, float]:
    base = SwarmshiftParams()
    return {name: getattr(base, name) for name in SPACE}


def _mean(rows: Sequence[Figures], key: str) -> float | None:
    values = [r[key] for r in rows if r[key] is not None]
    return sum(values) / len(values) if values else None


def objective(
    rows: Mapping[str, Sequence[Figures]], fifo: Mapping[str, Sequence[Figures]]
) -> float:
    """§5.7's objective for runs by scenario, against FIFO's runs of the same scenarios."""
    total = 0.0
    for scenario, runs in rows.items():
        base = fifo[scenario]
        value = 0.0
        for key in RELATIVE:
            value += (_mean(runs, key) or 0.0) / max(_mean(base, key) or 0.0, MIN_FIFO_MIN)
        on_time, fifo_on_time = _mean(runs, "on_time_share"), _mean(base, "on_time_share")
        if on_time is not None and fifo_on_time is not None:
            value -= (on_time - fifo_on_time) / ON_TIME_POINTS
        total += value
    return total / len(rows)


@dataclass(frozen=True)
class _Job:
    scenario: str
    path: Path
    seed: int
    policy: str
    params: dict[str, float]
    models: tuple[str, ...]
    models_dir: Path


def _measure(job: _Job) -> dict[str, float | None]:
    try:
        spec = RunSpec(
            scenario=job.path,
            policy=job.policy,
            seed=job.seed,
            policy_params=job.params,
            models=job.models,
        )
        log = run(spec, models=load_models(job.models, job.policy, job.models_dir)).log
        metrics = run_metrics(log)
    except Exception as exc:
        raise failure(f"{job.scenario} seed {job.seed} ({job.policy})", exc) from None
    return {k: metrics[k] for k in (*RELATIVE, "on_time_share")}


def passed_models(models_dir: Path) -> tuple[str, ...]:
    """The trained models whose offline test passed: the ones a tuned Swarmshift runs with."""
    manifest = read_manifest(models_dir)
    names = (n for n in MODEL_NAMES if n != "tuned")
    return tuple(n for n in names if manifest.get(n, {}).get("passes"))


def tune(
    models_dir: Path,
    trials: int,
    seeds: Iterable[int],
    check_seeds: Iterable[int],
    workers: int,
    scenarios: Sequence[str] = TRAIN_SCENARIOS,
    scenarios_dir: Path = SCENARIOS,
    on_trial: Callable[[int, int, float, float], None] | None = None,
) -> dict:
    """Search, check the best trial on the check seeds, write the manifest's `tuned`
    section and return it as written. Neither set of seeds may include a test seed."""
    import optuna

    seeds, check_seeds = sorted(set(seeds)), sorted(set(check_seeds))
    if overlap := sorted((set(seeds) | set(check_seeds)) & set(TEST_SEEDS)):
        raise ValueError(f"tuning and check seeds may not include the test seeds (0-9): {overlap}")
    models_dir = Path(models_dir)
    names = passed_models(models_dir)

    def jobs(policy: str, params: dict[str, float], on: Sequence[int]) -> list[_Job]:
        return [
            _Job(s, Path(scenarios_dir) / f"{s}.yaml", seed, policy, params, names, models_dir)
            for s in scenarios
            for seed in on
        ]

    def by_scenario(figures: list, on: Sequence[int]) -> dict[str, list]:
        n = len(on)
        return {s: figures[i * n : (i + 1) * n] for i, s in enumerate(scenarios)}

    def measure(pool: Pool, policy: str, params: dict[str, float], on: Sequence[int]) -> dict:
        return by_scenario(pool.map(_measure, jobs(policy, params, on)), on)

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=0))
    study.enqueue_trial(defaults())
    history: list[float] = []
    with Pool(workers) as pool:
        fifo = measure(pool, "fifo", {}, seeds)
        for k in range(trials):
            trial = study.ask()
            value = objective(measure(pool, "swarmshift", sample(trial), seeds), fifo)
            study.tell(trial, value)
            history.append(value)
            if on_trial is not None:
                on_trial(k + 1, trials, value, min(history))
        # The manifest keeps 4 decimals and runs use what it keeps: check those values.
        best = rounded(dict(study.best_trial.params))
        check_fifo = measure(pool, "fifo", {}, check_seeds)
        check_default = objective(measure(pool, "swarmshift", defaults(), check_seeds), check_fifo)
        check_best = (
            check_default
            if best == defaults()
            else objective(measure(pool, "swarmshift", best, check_seeds), check_fifo)
        )

    section = {
        "params": best,
        "defaults": defaults(),
        "models": list(names),
        "scenarios": list(scenarios),
        "seeds": seeds_text(seeds),
        "trials": trials,
        "history": history,
        "best": min(history),
        "default_value": history[0],
        "check": {"seeds": seeds_text(check_seeds), "best": check_best, "defaults": check_default},
        "passes": check_best < check_default,
    }
    models_dir.mkdir(parents=True, exist_ok=True)
    update_manifest(models_dir, "tuned", section)
    return read_manifest(models_dir)["tuned"]
