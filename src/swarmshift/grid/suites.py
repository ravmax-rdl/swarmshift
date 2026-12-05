"""Which runs a grid suite makes (spec §5.9, §5.12).

`main`: six scenarios, four policies, the test seeds; seed 0 of each scenario and policy
keeps its replay log. `sensitivity`: peak under FIFO, Hungarian and Swarmshift with task
times and staffing each at 80% and 120%, and no logs. Faults, large and the size probe are
left out of the grid: faults shows the fault scenes, and the other two are for timing.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from swarmshift.sim.rng import MAX_SEED, MIN_SEED


@dataclass(frozen=True)
class GridRun:
    suite: str
    scenario: str  # a scenario's name: its file in the scenarios folder, without .yaml
    variant: str  # "base", or the sensitivity setting
    policy: str
    seed: int
    task_time_pct: int | None = None
    staff_pct: int | None = None
    keep_log: bool = False  # write the replay log


@dataclass(frozen=True)
class Suite:
    scenarios: tuple[str, ...]
    policies: tuple[str, ...]
    variants: dict[str, tuple[int | None, int | None]]  # name -> (task_time_pct, staff_pct)
    summary_file: str
    log_seed: int | None  # the seed whose runs keep their logs, if any


SUITES = {
    "main": Suite(
        scenarios=("normal", "peak", "absent15", "scans20", "spike", "breakdown"),
        policies=("fifo", "greedy", "hungarian", "swarmshift"),
        variants={"base": (None, None)},
        summary_file="summary.json",
        log_seed=0,
    ),
    "sensitivity": Suite(
        scenarios=("peak",),
        policies=("fifo", "hungarian", "swarmshift"),
        variants={
            "task_times_80": (80, None),
            "task_times_120": (120, None),
            "staff_80": (None, 80),
            "staff_120": (None, 120),
        },
        summary_file="sensitivity.json",
        log_seed=None,
    ),
}
TEST_SEEDS = range(10)
DEFAULT_SCENARIOS = Path("data/scenarios")


def suite_runs(
    suite: str,
    seeds: Iterable[int],
    scenarios: Iterable[str] | None = None,
    policies: Iterable[str] | None = None,
) -> list[GridRun]:
    spec = SUITES[suite]
    scenarios = dict.fromkeys(spec.scenarios if scenarios is None else scenarios)
    policies = dict.fromkeys(spec.policies if policies is None else policies)
    return [
        GridRun(
            suite=suite,
            scenario=scenario,
            variant=variant,
            policy=policy,
            seed=seed,
            task_time_pct=task_time_pct,
            staff_pct=staff_pct,
            keep_log=seed == spec.log_seed,
        )
        for scenario in scenarios
        for variant, (task_time_pct, staff_pct) in spec.variants.items()
        for policy in policies
        for seed in dict.fromkeys(seeds)
    ]


def parse_seeds(text: str) -> list[int]:
    """The seeds in "0-9", "3" or "0,2,5", sorted, each once. ValueError says what is wrong."""
    try:
        if "-" in text:
            lo, hi = (int(x) for x in text.split("-"))
            if lo > hi:
                raise ValueError
            seeds = list(range(lo, hi + 1))
        else:
            seeds = sorted({int(x) for x in text.split(",")})
    except ValueError:
        raise ValueError(
            f"--seeds wants a range like 0-9 or a list like 0,2,5, got '{text}'"
        ) from None
    if not seeds or seeds[0] < MIN_SEED or seeds[-1] > MAX_SEED:
        raise ValueError(f"seeds must be between {MIN_SEED} and {MAX_SEED}, got {text}")
    return seeds


def grid_command(
    suite: str,
    seeds: list[int],
    scenarios: Iterable[str] | None,
    policies: Iterable[str] | None,
    scenarios_dir: Path,
) -> str:
    """The `swarmshift grid` command that makes these runs."""
    command = f"swarmshift grid --suite {suite} --seeds {format_seeds(seeds)}"
    command += "".join(f" --scenario {n}" for n in scenarios or ())
    command += "".join(f" --policy {n}" for n in policies or ())
    if Path(scenarios_dir) != DEFAULT_SCENARIOS:
        command += f" --scenarios {scenarios_dir}"
    return command


def format_seeds(seeds: list[int]) -> str:
    """The shortest text parse_seeds reads back as the same seeds."""
    if len(seeds) > 1 and seeds == list(range(seeds[0], seeds[-1] + 1)):
        return f"{seeds[0]}-{seeds[-1]}"
    return ",".join(str(s) for s in seeds)
