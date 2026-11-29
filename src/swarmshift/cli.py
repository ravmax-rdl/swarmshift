"""Command-line entry point: `swarmshift <command>`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from swarmshift import __version__
from swarmshift.sim.rng import MAX_SEED, MIN_SEED


def _seed(value: str) -> int:
    try:
        seed = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"seed must be an integer, got {value!r}") from None
    if not MIN_SEED <= seed <= MAX_SEED:
        raise argparse.ArgumentTypeError(f"seed must be between {MIN_SEED} and {MAX_SEED}")
    return seed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="swarmshift", description=__doc__)
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    commands = parser.add_subparsers(dest="command")

    run = commands.add_parser("run", help="simulate one shift and write its event log")
    run.add_argument("--scenario", type=Path, required=True)
    run.add_argument("--policy", default="fifo")
    run.add_argument("--seed", type=_seed, default=0)
    run.add_argument("-o", "--out", type=Path, required=True)

    log = commands.add_parser("log", help="event-log tools")
    log_commands = log.add_subparsers(dest="log_command", required=True)
    schema = log_commands.add_parser("schema", help="write the event-log JSON Schema")
    schema.add_argument("-o", "--out", type=Path, required=True)

    index = commands.add_parser("index", help="write index.json listing the runs in a folder")
    index.add_argument("--runs", type=Path, required=True)
    return parser


def _cmd_run(args: argparse.Namespace) -> int:
    from swarmshift.log.writer import write_log
    from swarmshift.policies.base import get_policy
    from swarmshift.sim.engine import RunSpec, run

    try:
        get_policy(args.policy)
    except ValueError as exc:
        print(f"swarmshift run: {exc}", file=sys.stderr)
        return 2
    result = run(RunSpec(scenario=args.scenario, policy=args.policy, seed=args.seed))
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
    parser.print_help()
    return 0
