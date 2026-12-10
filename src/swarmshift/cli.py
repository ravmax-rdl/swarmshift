"""Command-line entry point: `swarmshift <command>`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from swarmshift import __version__
from swarmshift.sim.rng import MAX_ORDERS_PCT, MAX_SEED, MIN_ORDERS_PCT, MIN_SEED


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="swarmshift", description=__doc__)
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    commands = parser.add_subparsers(dest="command")

    run = commands.add_parser("run", help="simulate one shift and write its event log")
    run.add_argument("--scenario", type=Path, required=True)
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
    run.add_argument("-o", "--out", type=Path, required=True)

    log = commands.add_parser("log", help="event-log tools")
    log_commands = log.add_subparsers(dest="log_command", required=True)
    schema = log_commands.add_parser("schema", help="write the event-log JSON Schema")
    schema.add_argument("-o", "--out", type=Path, required=True)

    index = commands.add_parser("index", help="write index.json listing the runs in a folder")
    index.add_argument("--runs", type=Path, required=True)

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

    runs = ensure_demo_runs(args.runs)
    first = runs[0].name.removesuffix(".json.gz")
    return _serve(args, open_path=None if args.no_browser else f"/?run={first}")


def _cmd_run(args: argparse.Namespace) -> int:
    from swarmshift.log.writer import write_log
    from swarmshift.policies.base import policy_names, policy_params
    from swarmshift.sim.engine import RunSpec, run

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
        policy_params(args.policy, overrides)
    except ValueError as exc:
        print(f"swarmshift run: {exc}", file=sys.stderr)
        return 2
    spec = RunSpec(
        scenario=args.scenario,
        policy=args.policy,
        seed=args.seed,
        orders_pct=args.orders_pct,
        policy_params=overrides,
    )
    result = run(spec)
    write_log(result.log, args.out)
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

        export_schema(args.out)
        return 0
    if args.command == "index":
        from swarmshift.log.index import write_index

        write_index(args.runs)
        return 0
    if args.command == "serve":
        return _serve(args)
    if args.command == "demo":
        return _cmd_demo(args)
    parser.print_help()
    return 0
