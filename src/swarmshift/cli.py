"""Command-line entry point: `swarmshift <command>`."""

from __future__ import annotations

import argparse

from swarmshift import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="swarmshift", description=__doc__)
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    parser.add_subparsers(dest="command")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(f"swarmshift {__version__}")
        return 0
    parser.print_help()
    return 0
