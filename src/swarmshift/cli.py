"""Command-line entry point: `swarmshift <command>`."""

from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from swarmshift import __version__
from swarmshift.grid.suites import SUITES
from swarmshift.sim.rng import (
    MAX_FAULT_PCT,
    MAX_ORDERS_PCT,
    MAX_SCALE_PCT,
    MAX_SEED,
    MIN_ORDERS_PCT,
    MIN_SCALE_PCT,
    MIN_SEED,
)

if TYPE_CHECKING:
    from swarmshift.sim.scenario import Override

# `--set KEY=VALUE`: a share of the scenario's, as a fraction, and its bounds in percent.
SET_KEYS = {
    "orders": (MIN_ORDERS_PCT, MAX_ORDERS_PCT),
    "scans_missing": (0, MAX_FAULT_PCT),
    "staff_absent": (0, MAX_FAULT_PCT),
    "task_times": (MIN_SCALE_PCT, MAX_SCALE_PCT),
    "staff": (MIN_SCALE_PCT, MAX_SCALE_PCT),
}


def _seed(value: str) -> int:
    try:
        seed = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"seed must be an integer, got {value!r}") from None
    if not MIN_SEED <= seed <= MAX_SEED:
        raise argparse.ArgumentTypeError(f"seed must be between {MIN_SEED} and {MAX_SEED}")
    return seed


def _orders_pct(value: str) -> int:
    try:
        pct = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"orders-pct must be an integer, got {value!r}") from None
    if not MIN_ORDERS_PCT <= pct <= MAX_ORDERS_PCT:
        raise argparse.ArgumentTypeError(
            f"orders-pct must be between {MIN_ORDERS_PCT} and {MAX_ORDERS_PCT}"
        )
    return pct


def _set_pct(item: str) -> tuple[str, int]:
    """`staff_absent=0.15` -> ("staff_absent", 15). ValueError names what is wrong."""
    key, sep, value = item.partition("=")
    if not (key and sep):
        raise ValueError(f"--set wants KEY=VALUE, got '{item}'")
    if key not in SET_KEYS:
        raise ValueError(f"unknown --set key '{key}'; known keys: {', '.join(sorted(SET_KEYS))}")
    lo, hi = SET_KEYS[key]
    try:
        share = float(value)
    except ValueError:
        raise ValueError(f"{key} must be a number, got '{value}'") from None
    if not (math.isfinite(share) and lo / 100 <= share <= hi / 100):
        raise ValueError(f"{key} must be between {lo / 100:g} and {hi / 100:g}, got {value}")
    pct = share * 100
    if abs(pct - round(pct)) > 1e-6:
        raise ValueError(f"{key} must be a whole percentage, e.g. 0.15")
    return key, round(pct)


def _load_overrides(path: Path) -> tuple[Override, ...]:
    import yaml
    from pydantic import TypeAdapter, ValidationError

    from swarmshift.sim.scenario import Override

    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"--overrides {path}: {exc.strerror}") from None
    except yaml.YAMLError:
        raise ValueError(f"--overrides {path}: not valid YAML") from None
    if not isinstance(raw, list):
        raise ValueError(f"--overrides {path}: wants a list of overrides")
    try:
        return tuple(TypeAdapter(list[Override]).validate_python(raw))
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise ValueError(f"--overrides {path}: {where}: {first['msg']}") from None


def _cmd_grid(args: argparse.Namespace) -> int:
    from concurrent.futures.process import BrokenProcessPool

    from swarmshift.grid.runner import GridError, run_grid, write_summary
    from swarmshift.grid.suites import SUITES, grid_command, parse_seeds, suite_runs
    from swarmshift.grid.summary import summarize
    from swarmshift.policies.base import policy_names
    from swarmshift.sim.scenario import load_scenario

    def refuse(message: str) -> int:
        print(f"swarmshift grid: {message}", file=sys.stderr)
        return 2

    try:
        seeds = parse_seeds(args.seeds)
    except ValueError as exc:
        return refuse(str(exc))
    if args.workers < 1:
        return refuse("--workers must be at least 1")
    # A name given twice runs once.
    args.scenario = list(dict.fromkeys(args.scenario)) if args.scenario else None
    args.policy = list(dict.fromkeys(args.policy)) if args.policy else None
    suite = SUITES[args.suite]
    for policy in args.policy or ():
        if policy not in policy_names():
            known = ", ".join(policy_names())
            return refuse(f"unknown policy '{policy}'; known policies: {known}")
    for name in args.scenario or suite.scenarios:
        path = args.scenarios / f"{name}.yaml"
        if not path.is_file():
            known = ", ".join(sorted(p.stem for p in args.scenarios.glob("*.yaml")))
            return refuse(f"no scenario '{name}' in {args.scenarios}; known: {known}")
        try:
            load_scenario(path)
        except Exception as exc:
            return refuse(f"scenario '{name}': {exc}")

    command = grid_command(args.suite, seeds, args.scenario, args.policy, args.scenarios)
    runs = suite_runs(args.suite, seeds, args.scenario, args.policy)

    def progress(row, k: int, n: int) -> None:
        print(f"  {k}/{n} {row.id}", file=sys.stderr, flush=True)

    try:
        rows = run_grid(runs, args.runs, args.workers, args.scenarios, on_done=progress)
    except (GridError, BrokenProcessPool) as exc:
        print(f"swarmshift grid: {exc}; no summary written", file=sys.stderr)
        return 1
    out = args.runs / suite.summary_file
    write_summary(summarize(args.suite, command, rows), out)
    logs = sum(r.keep_log for r in runs)
    print(f"wrote {out}: {len(rows)} runs, {logs} logs (in simulation, synthetic data)")
    return 0


def _cmd_train(args: argparse.Namespace) -> int:
    from concurrent.futures.process import BrokenProcessPool

    from swarmshift.grid.runner import GridError
    from swarmshift.grid.suites import parse_seeds
    from swarmshift.ml.train import train_all

    def refuse(message: str) -> int:
        print(f"swarmshift train: {message}", file=sys.stderr)
        return 2

    try:
        seeds, test_seeds = parse_seeds(args.seeds), parse_seeds(args.test_seeds)
    except ValueError as exc:
        return refuse(str(exc))
    if args.workers < 1:
        return refuse("--workers must be at least 1")

    def progress(_samples, k: int, n: int) -> None:
        print(f"  {k}/{n}", file=sys.stderr, flush=True)

    try:
        got = train_all(args.models_dir, seeds, test_seeds, args.workers, on_done=progress)
    except ValueError as exc:
        return refuse(str(exc))
    except (GridError, BrokenProcessPool) as exc:
        print(f"swarmshift train: {exc}; nothing written", file=sys.stderr)
        return 1
    f, t, a, k = got["forecaster"], got["task_times"], got["anomaly"], got["flow_density"]
    verdict = {True: "passes", False: "fails"}
    rule, both = a["test"]["rule"], a["test"]["both"]
    print(
        f"forecaster: MAE {f['mae']} against {f['baseline_mae']} for the moving average, "
        f"{verdict[f['passes']]}"
    )
    print(
        f"task times: MAE {t['mae_s']} s against {t['standard_mae_s']} s for standard times, "
        f"{verdict[t['passes']]}"
    )
    print(
        f"anomaly: rule plus model finds {both['found']} of {a['test']['anomalies']}, "
        f"the rule alone {rule['found']}, {verdict[a['passes']]}"
    )
    print(f"flow density on {k['scenario']}: picks an hour peak at {k['k_measured']} people")
    print(f"wrote {args.models_dir} (in simulation, synthetic data)")
    return 0


def _cmd_tune(args: argparse.Namespace) -> int:
    from concurrent.futures.process import BrokenProcessPool

    from swarmshift.grid.runner import GridError
    from swarmshift.grid.suites import parse_seeds
    from swarmshift.ml.tune import tune

    def refuse(message: str) -> int:
        print(f"swarmshift tune: {message}", file=sys.stderr)
        return 2

    try:
        seeds, check_seeds = parse_seeds(args.seeds), parse_seeds(args.check_seeds)
    except ValueError as exc:
        return refuse(str(exc))
    if args.workers < 1:
        return refuse("--workers must be at least 1")
    if args.trials < 1:
        return refuse("--trials must be at least 1")

    def progress(k: int, n: int, value: float, best: float) -> None:
        print(f"  trial {k}/{n}: {value:.4f} (best {best:.4f})", file=sys.stderr, flush=True)

    try:
        got = tune(
            args.models_dir, args.trials, seeds, check_seeds, args.workers, on_trial=progress
        )
    except ValueError as exc:
        return refuse(str(exc))
    except (GridError, BrokenProcessPool) as exc:
        print(f"swarmshift tune: {exc}; nothing written", file=sys.stderr)
        return 1
    check = got["check"]
    verdict = "passes" if got["passes"] else "fails"
    models = ", ".join(got["models"]) or "none"
    print(f"best of {got['trials']} trials: {got['best']:.4f}, defaults {got['default_value']:.4f}")
    print(
        f"on seeds {check['seeds']}: best {check['best']:.4f} against the defaults' "
        f"{check['defaults']:.4f}, {verdict} (FIFO scores 3; models on: {models})"
    )
    print(f"wrote {args.models_dir} (in simulation, synthetic data)")
    return 0


def _cmd_keep(args: argparse.Namespace) -> int:
    from dataclasses import asdict

    from pydantic import ValidationError

    from swarmshift.grid.summary import GridSummary
    from swarmshift.ml.keep import verdicts
    from swarmshift.ml.store import read_manifest, update_manifest

    def refuse(message: str) -> int:
        print(f"swarmshift keep: {message}", file=sys.stderr)
        return 2

    try:
        summary = GridSummary.model_validate_json(args.summary.read_bytes())
    except OSError as exc:
        return refuse(f"{args.summary}: {exc.strerror or exc}")
    except ValidationError:
        return refuse(f"{args.summary} is not a grid summary")
    if summary.suite != "ablation":
        return refuse(
            f"{args.summary} is the {summary.suite} suite's summary; keep reads the ablation's "
            "(swarmshift grid --suite ablation)"
        )
    got = verdicts(summary, read_manifest(args.models_dir))
    kept = [name for name, v in got.items() if v.kept]
    args.models_dir.mkdir(parents=True, exist_ok=True)
    update_manifest(args.models_dir, "verdicts", {name: asdict(v) for name, v in got.items()})
    update_manifest(args.models_dir, "kept", kept)
    for name, v in got.items():
        print(f"{name}: {v.reason}")
    print(f"kept: {', '.join(kept) or 'none'}")
    print(f"wrote {args.models_dir} (in simulation, synthetic data)")
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    from pydantic import ValidationError

    from swarmshift.grid.report import render
    from swarmshift.grid.summary import GridSummary
    from swarmshift.ml.store import read_manifest

    def refuse(message: str) -> int:
        print(f"swarmshift report: {message}", file=sys.stderr)
        return 2

    def load(path: Path) -> GridSummary | str:
        try:
            return GridSummary.model_validate_json(path.read_bytes())
        except OSError as exc:
            return f"{path}: {exc.strerror or exc}"
        except ValidationError:
            return f"{path} is not a grid summary"

    if (args.summary is None) == (args.readme is None):
        return refuse("give a summary file, or --readme with the results folder")
    if args.wage_lkr is not None and not (math.isfinite(args.wage_lkr) and args.wage_lkr > 0):
        return refuse("--wage-lkr must be above 0")
    verdicts = read_manifest(args.models_dir).get("verdicts")
    if args.readme is not None:
        from swarmshift.grid.readme import render_readme

        loaded = [load(args.readme / f) for f in README_FILES]
        problems = [x for x in loaded if isinstance(x, str)]
        if problems:
            return refuse(problems[0])
        sys.stdout.write(render_readme(*loaded, verdicts=verdicts))
        return 0
    summary = load(args.summary)
    if isinstance(summary, str):
        return refuse(summary)
    if summary.suite != "ablation":
        verdicts = None
    sys.stdout.write(render(summary, args.wage_lkr, verdicts=verdicts))
    return 0


README_FILES = ("summary.json", "sensitivity.json", "ablation.json")


def _cmd_refresh(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    from swarmshift.grid.readme import render_readme
    from swarmshift.grid.refresh import RESULT_FILES, load_results, paste_readme, problems
    from swarmshift.ml.store import read_manifest

    def refuse(message: str) -> int:
        print(f"swarmshift refresh: {message}", file=sys.stderr)
        return 2

    if args.workers < 1:
        return refuse("--workers must be at least 1")
    if not args.readme.is_file():
        return refuse(f"no README at {args.readme}")

    def check() -> int:
        print("== check: results/ and the README against the current inputs", file=sys.stderr)
        found = problems(args.results, args.readme, args.models_dir)
        for line in found:
            print(f"stale: {line}", file=sys.stderr)
        if found:
            return 1
        print(f"{args.results} and {args.readme} are current (in simulation, synthetic data)")
        return 0

    if args.check:
        return check()

    workers, runs, models = str(args.workers), str(args.runs), str(args.models_dir)
    steps: list[tuple[str, list[str]]] = []
    if args.tune:
        steps.append(("tune", ["tune", "--workers", workers, "--models-dir", models]))
    steps.append(("ablation grid", ["grid", "--suite", "ablation", "--runs", runs]))
    steps.append(("keep", ["keep", str(args.runs / RESULT_FILES["ablation"])]))
    steps.append(("main grid", ["grid", "--suite", "main", "--runs", runs]))
    steps.append(("sensitivity grid", ["grid", "--suite", "sensitivity", "--runs", runs]))
    for k, (name, argv) in enumerate(steps, 1):
        print(f"== {k}/{len(steps)} {name}: swarmshift {' '.join(argv)}", file=sys.stderr)
        if argv[0] == "grid":
            argv += ["--workers", workers, "--scenarios", str(args.scenarios)]
        if argv[0] == "keep":
            argv += ["--models-dir", models]
        if code := main(argv):
            return refuse(f"{name} failed (exit {code}); results/ and the README are unchanged")

    args.results.mkdir(parents=True, exist_ok=True)
    for name in RESULT_FILES.values():
        shutil.copyfile(args.runs / name, args.results / name)
    print(f"== copied the three summaries into {args.results}", file=sys.stderr)
    loaded = load_results(args.results)
    verdicts = read_manifest(args.models_dir).get("verdicts")
    block = render_readme(
        loaded["main"], loaded["sensitivity"], loaded["ablation"], verdicts=verdicts
    )
    changed = paste_readme(args.readme, block)
    print(
        f"== {args.readme}: Results block {'replaced' if changed else 'unchanged'}", file=sys.stderr
    )

    script = Path("scripts/make_notebook.py")
    if args.no_notebook:
        print("== notebook: skipped (--no-notebook)", file=sys.stderr)
    elif not script.is_file():
        print(f"== notebook: skipped, no {script} here", file=sys.stderr)
    else:
        print(f"== notebook: python {script}", file=sys.stderr)
        if subprocess.run([sys.executable, str(script)], check=False).returncode:
            return refuse(f"{script} failed; the results and README are refreshed")
    return check()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="swarmshift", description=__doc__)
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    commands = parser.add_subparsers(dest="command")

    run = commands.add_parser("run", help="simulate one shift and write its event log")
    run.add_argument(
        "--scenario", required=True, help="a scenario file, or a name in data/scenarios (peak)"
    )
    run.add_argument("--policy", default="fifo")
    run.add_argument("--seed", type=_seed, default=0)
    run.add_argument(
        "--orders-pct", type=_orders_pct, default=100, help="order volume, %% of the scenario's"
    )
    run.add_argument(
        "--param",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="override one of the policy's parameters, e.g. k_star=2 (repeatable)",
    )
    run.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="staff_absent or scans_missing (0 to 0.5), or orders, task_times or staff (0.5 to "
        "2), as a share replacing the scenario's, e.g. staff_absent=0.15 (repeatable)",
    )
    run.add_argument(
        "--overrides", type=Path, metavar="FILE", help="a YAML list of supervisor overrides"
    )
    run.add_argument(
        "--orders",
        type=Path,
        metavar="CSV",
        help="order lines from a WMS export, in place "
        "of generated orders: order_id, sku, qty, created_at",
    )
    run.add_argument(
        "--locations",
        type=Path,
        metavar="CSV",
        help="the export's location master: sku, aisle, bay, side, level (bays and levels from 1)",
    )
    run.add_argument(
        "--models",
        default="kept",
        metavar="NAMES",
        help="trained models to use: kept (those `swarmshift keep` kept), none, or a comma "
        "list of anomaly, forecaster, task_times and tuned",
    )
    run.add_argument(
        "--models-dir", type=Path, default=Path("models"), help="where the trained models are"
    )
    run.add_argument("-o", "--out", type=Path, required=True)

    log = commands.add_parser("log", help="event-log tools")
    log_commands = log.add_subparsers(dest="log_command", required=True)
    schema = log_commands.add_parser("schema", help="write the event-log JSON Schema")
    schema.add_argument(
        "--summary", action="store_true", help="the grid summary's schema (summary.json) instead"
    )
    schema.add_argument("-o", "--out", type=Path, required=True)

    grid = commands.add_parser("grid", help="run a grid suite in parallel into summary.json")
    grid.add_argument("--suite", choices=tuple(SUITES), default="main")
    grid.add_argument(
        "--runs", type=Path, default=Path("runs"), help="where logs and the summary go"
    )
    grid.add_argument("--seeds", default="0-9", help="a range like 0-9 or a list like 0,2,5")
    grid.add_argument("--scenario", action="append", help="a scenario name (repeatable)")
    grid.add_argument("--policy", action="append", help="a policy (repeatable)")
    grid.add_argument("--scenarios", type=Path, default=Path("data/scenarios"))
    grid.add_argument("--workers", type=int, default=os.cpu_count() or 1)

    train = commands.add_parser(
        "train", help="rebuild the models from FIFO runs, with their offline tests"
    )
    train.add_argument("--seeds", default="100-149", help="training seeds, never 0-9")
    train.add_argument("--test-seeds", default="0-9", help="seeds for the offline tests")
    train.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    train.add_argument("--models-dir", type=Path, default=Path("models"))

    tune_cmd = commands.add_parser(
        "tune", help="search Swarmshift's parameters with Optuna against FIFO"
    )
    tune_cmd.add_argument("--trials", type=int, default=200)
    tune_cmd.add_argument("--seeds", default="120-127", help="tuning seeds, never 0-9")
    tune_cmd.add_argument(
        "--check-seeds", default="102-111", help="seeds the best trial must beat the defaults on"
    )
    tune_cmd.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    tune_cmd.add_argument("--models-dir", type=Path, default=Path("models"))

    keep = commands.add_parser(
        "keep", help="keep the models that passed offline and won in the ablation"
    )
    keep.add_argument("summary", type=Path, metavar="FILE", help="the ablation's summary")
    keep.add_argument("--models-dir", type=Path, default=Path("models"))

    report = commands.add_parser("report", help="print a grid summary's tables as markdown")
    report.add_argument(
        "summary",
        type=Path,
        nargs="?",
        metavar="FILE",
        help="summary.json, sensitivity.json or ablation.json",
    )
    report.add_argument(
        "--readme",
        type=Path,
        metavar="DIR",
        help="print the README's Results section from the three summaries in DIR",
    )
    report.add_argument(
        "--wage-lkr", type=float, metavar="X", help="price overtime at X rupees an hour"
    )
    report.add_argument(
        "--models-dir",
        type=Path,
        default=Path("models"),
        help="where models.json is, for the ablation's verdicts",
    )

    refresh = commands.add_parser(
        "refresh",
        help="rerun the results: ablation, keep, main and sensitivity grids, the README's "
        "Results block and the notebook, then check them",
    )
    refresh.add_argument(
        "--tune", action="store_true", help="retune first (200 trials; takes hours)"
    )
    refresh.add_argument(
        "--check", action="store_true", help="only check that results/ and the README are current"
    )
    refresh.add_argument("--no-notebook", action="store_true", help="leave the notebook as it is")
    refresh.add_argument("--runs", type=Path, default=Path("runs"))
    refresh.add_argument("--results", type=Path, default=Path("results"))
    refresh.add_argument("--readme", type=Path, default=Path("README.md"))
    refresh.add_argument("--models-dir", type=Path, default=Path("models"))
    refresh.add_argument("--scenarios", type=Path, default=Path("data/scenarios"))
    refresh.add_argument("--workers", type=int, default=os.cpu_count() or 1)

    index = commands.add_parser("index", help="write index.json listing the runs in a folder")
    index.add_argument("--runs", type=Path, required=True)

    data = commands.add_parser("data", help="download and build the demand data")
    data_commands = data.add_subparsers(dest="data_command", required=True)
    fetch = data_commands.add_parser("fetch", help="download UCI Online Retail II")
    fetch.add_argument("--dest", type=Path, default=Path("data/raw/uci/online_retail_ii.zip"))
    build = data_commands.add_parser("build", help="build the demand profile from it")
    build.add_argument("--zip", type=Path, default=Path("data/raw/uci/online_retail_ii.zip"))
    build.add_argument(
        "-o", "--out", type=Path, default=Path("data/demand/uci-online-retail-ii.json")
    )

    serve = commands.add_parser("serve", help="serve run logs and the built viewer")
    demo = commands.add_parser("demo", help="make sure a run exists, then serve and open it")
    for sub in (serve, demo):
        sub.add_argument("--runs", type=Path, default=Path("runs"))
        sub.add_argument("--static", type=Path, default=Path("web/dist"))
        sub.add_argument(
            "--scenarios", type=Path, default=Path("data/scenarios"), help="scenarios runs may use"
        )
        sub.add_argument("--host", default="127.0.0.1")
        sub.add_argument("--port", type=int, default=8000)
    demo.add_argument("--no-browser", action="store_true")
    return parser


def _serve(args: argparse.Namespace, open_path: str | None = None) -> int:
    import os
    import threading
    import webbrowser

    import uvicorn

    from swarmshift.api.app import create_app

    static = args.static if args.static.is_dir() else None
    if static is None:
        print(
            f"Viewer not built ({args.static} is missing): run `bun install && bun run build` "
            "in web/. Serving the API only.",
            flush=True,
        )
    origins = [o for o in os.environ.get("SWARMSHIFT_CORS_ORIGINS", "").split(",") if o]
    app = create_app(
        args.runs, static_dir=static, cors_origins=origins, scenarios_dir=args.scenarios
    )
    if open_path is not None and static is not None:
        url = f"http://{args.host}:{args.port}{open_path}"
        print(f"Opening {url}", flush=True)
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    from swarmshift.api.app import ensure_demo_runs

    runs = ensure_demo_runs(args.runs, scenarios_dir=args.scenarios)
    first = runs[0].name.removesuffix(".json.gz")
    return _serve(args, open_path=None if args.no_browser else f"/?run={first}")


def _models_arg(text: str) -> tuple[str, ...] | None:
    """`kept` means the default (None); `none` means no models; else a comma list."""
    if text == "kept":
        return None
    if text == "none":
        return ()
    return tuple(n.strip() for n in text.split(",") if n.strip())


def _cmd_run(args: argparse.Namespace) -> int:
    from pydantic import ValidationError

    from swarmshift.demand.imports import CsvError
    from swarmshift.log.writer import write_log
    from swarmshift.ml.store import ModelError, load_models
    from swarmshift.policies.base import policy_names, policy_params
    from swarmshift.sim.engine import RunSpec, run
    from swarmshift.sim.overrides import run_overrides
    from swarmshift.sim.scenario import find_scenario, load_scenario

    if args.policy not in policy_names():
        known = ", ".join(policy_names())
        print(
            f"swarmshift run: unknown policy '{args.policy}'; known policies: {known}",
            file=sys.stderr,
        )
        return 2
    overrides: dict[str, float] = {}
    for item in args.param:
        name, sep, value = item.partition("=")
        try:
            if not (name and sep):
                raise ValueError(item)
            overrides[name] = float(value)
        except ValueError:
            print(f"swarmshift run: --param wants NAME=VALUE, got '{item}'", file=sys.stderr)
            return 2
    try:
        args.scenario = find_scenario(args.scenario)
        policy_params(args.policy, overrides)
        shares = dict(_set_pct(item) for item in args.set)
        scripted = _load_overrides(args.overrides) if args.overrides else ()
        run_overrides(load_scenario(args.scenario), scripted)
    except ValueError as exc:
        print(f"swarmshift run: {exc}", file=sys.stderr)
        return 2
    try:
        spec = RunSpec(
            scenario=args.scenario,
            policy=args.policy,
            seed=args.seed,
            orders_pct=shares.get("orders", args.orders_pct),
            policy_params=overrides,
            absent_pct=shares.get("staff_absent"),
            scans_missing_pct=shares.get("scans_missing"),
            task_time_pct=shares.get("task_times"),
            staff_pct=shares.get("staff"),
            overrides=scripted,
            orders_csv=args.orders,
            locations_csv=args.locations,
            models=_models_arg(args.models),
        )
        result = run(spec, models=load_models(spec.models, spec.policy, args.models_dir))
    except ValidationError as exc:
        message = exc.errors()[0]["msg"].removeprefix("Value error, ")
        print(f"swarmshift run: {message}", file=sys.stderr)
        return 2
    except (CsvError, ModelError) as exc:
        print(f"swarmshift run: {exc}", file=sys.stderr)
        return 2
    write_log(result.log, args.out)
    if (got := result.imported) is not None:
        start = load_scenario(args.scenario).shift.start
        print(
            f"{len(got.tasks)} orders from {args.orders.name}: {got.backlog} from before the "
            f"shift, waiting at {start}; {got.after_shift} after the shift ends, left out"
        )
    return 0


def _cmd_data(args: argparse.Namespace) -> int:
    from swarmshift.demand import uci

    try:
        if args.data_command == "fetch":
            print(uci.fetch(args.dest))
            return 0
        p = uci.build(args.zip, args.out)
    except (OSError, ValueError) as exc:
        print(f"swarmshift data: {exc}", file=sys.stderr)
        return 1
    except ImportError:
        print("swarmshift data: build needs openpyxl; run `uv sync` to install it", file=sys.stderr)
        return 1
    print(
        f"wrote {args.out}: {p.orders:,} orders, {len(p.skus):,} SKUs, "
        f"{p.over_trolley_share:.1%} over {uci.TROLLEY_LINES} lines"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # argparse reports usage errors with exit code 2
        return int(exc.code or 0)
    if args.version:
        print(f"swarmshift {__version__}")
        return 0
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "log":
        from swarmshift.log.writer import export_schema

        if args.summary:
            from swarmshift.grid.summary import GridSummary

            export_schema(args.out, GridSummary)
        else:
            export_schema(args.out)
        return 0
    if args.command == "grid":
        return _cmd_grid(args)
    if args.command == "report":
        return _cmd_report(args)
    if args.command == "train":
        return _cmd_train(args)
    if args.command == "tune":
        return _cmd_tune(args)
    if args.command == "keep":
        return _cmd_keep(args)
    if args.command == "refresh":
        return _cmd_refresh(args)
    if args.command == "index":
        from swarmshift.log.index import write_index

        write_index(args.runs)
        return 0
    if args.command == "data":
        return _cmd_data(args)
    if args.command == "serve":
        return _serve(args)
    if args.command == "demo":
        return _cmd_demo(args)
    parser.print_help()
    return 0
