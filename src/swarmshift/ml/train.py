"""`swarmshift train` (spec §5.7): the models rebuilt from FIFO runs on the training seeds,
each with its offline test on FIFO runs on the test seeds.

- Forecaster: its mean absolute error against the moving-average baseline's.
- Task-time model: its mean absolute error against standard times'.
- Anomaly detector: rule plus model must find more of the injected errors than the rule.
- Flow density: picks an hour per aisle at each level of people on foot, from peak.

Every section of `models.json` it writes says whether the model `passes`; `swarmshift keep`
reads that with the ablation. Same seeds, same files.
"""

from __future__ import annotations

import traceback
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from swarmshift.grid.runner import GridError, pool_map
from swarmshift.grid.suites import SUITES, TEST_SEEDS
from swarmshift.ml import anomaly, forecast, task_times
from swarmshift.ml.anomaly import detector_scores, train_detector
from swarmshift.ml.flow import FlowTally, flow_density
from swarmshift.ml.forecast import forecast_mae, train_forecaster
from swarmshift.ml.samples import Samples, Table
from swarmshift.ml.store import FILES, ModelSet, file_label, read_manifest, update_manifest
from swarmshift.ml.task_times import task_time_mae, train_task_times
from swarmshift.sim.engine import RunSpec, run
from swarmshift.sim.scenario import SCENARIOS

TRAIN_SCENARIOS = SUITES["main"].scenarios
TRAIN_SEEDS = "100-149"
FLOW_FROM = "peak"
POLICY = "fifo"


@dataclass(frozen=True)
class Packed:
    """A run's training rows as tables, as a worker sends them back."""

    forecast: Table
    tasks: Table
    scans: Table
    flow: list[FlowTally]

    @staticmethod
    def concat(parts: Sequence[Packed]) -> Packed:
        return Packed(
            Table.concat([p.forecast for p in parts]),
            Table.concat([p.tasks for p in parts]),
            Table.concat([p.scans for p in parts]),
            [t for p in parts for t in p.flow],
        )


def pack(samples: Samples) -> Packed:
    return Packed(
        forecast.table(samples.forecast),
        task_times.table(samples.tasks),
        anomaly.table(samples.scans),
        list(samples.flow),
    )


def _collect(spec: RunSpec) -> Packed:
    try:
        result = run(spec, models=ModelSet.none(), collect=True)
    except Exception as exc:  # sent back as text: not every exception pickles
        last = traceback.extract_tb(exc.__traceback__)[-1]
        where = f" ({Path(last.filename).name}:{last.lineno})"
        name = f"{Path(spec.scenario).stem} seed {spec.seed}"
        raise GridError(f"{name} failed: {type(exc).__name__}: {exc}{where}") from None
    assert result.samples is not None
    return pack(result.samples)


def collect_samples(
    scenarios: Iterable[str],
    seeds: Iterable[int],
    workers: int,
    scenarios_dir: Path = SCENARIOS,
    on_done: Callable[[Packed, int, int], None] | None = None,
) -> Packed:
    """The training rows of FIFO runs with no models, merged in scenario and seed order."""
    specs = [
        RunSpec(scenario=Path(scenarios_dir) / f"{s}.yaml", policy=POLICY, seed=seed, models=())
        for s in scenarios
        for seed in seeds
    ]
    return Packed.concat(pool_map(_collect, specs, workers, on_done))


def seeds_text(seeds: Sequence[int]) -> str:
    """ "100-149" for a run of seeds, "3" for one, else "0,2,5"."""
    seeds = sorted(seeds)
    if len(seeds) > 1 and seeds == list(range(seeds[0], seeds[-1] + 1)):
        return f"{seeds[0]}-{seeds[-1]}"
    return ",".join(str(s) for s in seeds)


def _contamination(samples: Packed) -> float:
    """The share of scans with an injected error, kept where IsolationForest accepts it."""
    share = float(np.mean(samples.scans.cols["labelled"])) if len(samples.scans) else 0.0
    return min(0.5, max(0.001, share))


def train_all(
    models_dir: Path,
    seeds: Iterable[int],
    test_seeds: Iterable[int],
    workers: int,
    scenarios: Sequence[str] = TRAIN_SCENARIOS,
    scenarios_dir: Path = SCENARIOS,
    flow_from: str = FLOW_FROM,
    on_done: Callable[[Packed, int, int], None] | None = None,
) -> dict:
    """Train every model, write it and its figures to `models_dir`, and return the figures
    as the manifest holds them. Training seeds may not include any test seed."""
    seeds, test_seeds = sorted(set(seeds)), sorted(set(test_seeds))
    if overlap := sorted(set(seeds) & (set(test_seeds) | set(TEST_SEEDS))):
        raise ValueError(
            f"training seeds may not include the test seeds (0-9 and those given): {overlap}"
        )
    train = collect_samples(scenarios, seeds, workers, scenarios_dir, on_done)
    test = collect_samples(scenarios, test_seeds, workers, scenarios_dir, on_done)

    forecaster = train_forecaster(train.forecast)
    times = train_task_times(train.tasks)
    contamination = _contamination(train)
    detector = train_detector(train.scans, contamination)

    d = Path(models_dir)
    d.mkdir(parents=True, exist_ok=True)
    forecaster.save(d / FILES["forecaster"])
    times.save(d / FILES["task_times"])
    detector.save(d / FILES["anomaly"])

    f_mae, f_base = forecast_mae(test.forecast, forecaster)
    t_mae, t_standard = task_time_mae(test.tasks, times)
    scores = detector_scores(test.scans, detector)
    figures = {
        "training": {
            "policy": POLICY,
            "scenarios": list(scenarios),
            "seeds": seeds_text(seeds),
            "test_seeds": seeds_text(test_seeds),
            "rows": {
                "forecast": len(train.forecast),
                "tasks": len(train.tasks),
                "scans": len(train.scans),
            },
            "test_rows": {
                "forecast": len(test.forecast),
                "tasks": len(test.tasks),
                "scans": len(test.scans),
            },
        },
        "forecaster": {
            "file": file_label(d / FILES["forecaster"]),
            "mae": f_mae,
            "baseline_mae": f_base,
            "passes": f_mae < f_base,
        },
        "task_times": {
            "file": file_label(d / FILES["task_times"]),
            "mae_s": t_mae,
            "standard_mae_s": t_standard,
            "passes": t_mae < t_standard,
        },
        "anomaly": {
            "file": file_label(d / FILES["anomaly"]),
            "contamination": contamination,
            "threshold": detector.threshold,
            "test": scores,
            "passes": scores["both"]["found"] > scores["rule"]["found"],
        },
        "flow_density": flow_density((t for t in train.flow if t.scenario == flow_from), flow_from),
    }
    for section, value in figures.items():
        update_manifest(d, section, value)
    manifest = read_manifest(d)
    return {section: manifest[section] for section in figures}
