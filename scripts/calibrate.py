"""Calibrate order volume (spec §5.3) and write data/demand/calibration.json.

`normal`'s lines an hour are found by bisection so FIFO pickers (role pick) are 75% busy,
within 1 point, over the training seeds 100 to 109. Peak's volume and inbound pallets are
normal's times the CBSL peak factor. If that leaves FIFO pickers on peak below 90% busy,
the script says so and stops there: the team decides, and nothing raises the volume.

Without data/demand/cbsl-port.yaml it calibrates `normal` only. `--factor F` measures peak
at a factor you give, to see where it would land; it writes nothing.

Usage: uv run python scripts/calibrate.py [--factor F]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import yaml

from swarmshift.demand.calibration import busy_share, peak_factor
from swarmshift.sim.engine import RunSpec, run
from swarmshift.sim.scenario import load_scenario

NORMAL = Path("data/scenarios/normal.yaml").resolve()
PEAK = Path("data/scenarios/peak.yaml").resolve()
PORT = Path("data/demand/cbsl-port.yaml")
OUT = Path("data/demand/calibration.json")
SEEDS = range(100, 110)  # training seeds: never the test seeds 0 to 9
TARGET, TOLERANCE, PEAK_FLOOR = 0.75, 0.01, 0.90


def _one(args: tuple[str, int, list[str]]) -> float:
    scenario, seed, pickers = args
    return busy_share(run(RunSpec(scenario=Path(scenario), seed=seed)).log, pickers)


def measure(base: Path, lines_per_hour: float, pallets: int | None = None) -> float:
    """FIFO pickers' mean busy share over the training seeds at this volume."""
    pickers = [p.id for p in load_scenario(base).people if p.role == "pick"]
    with tempfile.TemporaryDirectory() as tmp:
        child = {"name": f"{base.stem}-probe", "extends": str(base)}
        child["orders"] = {"lines_per_hour": round(lines_per_hour, 1)}
        if pallets is not None:
            child["inbound"] = {"pallets": pallets}
        path = Path(tmp) / f"{base.stem}-probe.yaml"
        path.write_text(yaml.safe_dump(child))
        with ProcessPoolExecutor(max_workers=os.cpu_count()) as pool:
            shares = list(pool.map(_one, [(str(path), s, pickers) for s in SEEDS]))
    return sum(shares) / len(shares)


def calibrate_normal() -> tuple[float, float, list[dict[str, float]]]:
    lo, hi = 200.0, 4000.0
    tried = []
    while True:
        mid = round((lo + hi) / 2)
        busy = measure(NORMAL, mid)
        tried.append({"lines_per_hour": mid, "busy": round(busy, 4)})
        print(f"  normal at {mid} lines/h: FIFO pickers {busy:.1%} busy", flush=True)
        if abs(busy - TARGET) <= TOLERANCE or hi - lo <= 2:
            return mid, busy, tried
        lo, hi = (mid, hi) if busy < TARGET else (lo, mid)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--factor", type=float, help="measure peak at this factor; write nothing")
    args = parser.parse_args()
    pallets = load_scenario(NORMAL).inbound.pallets
    if args.factor is not None:
        normal = json.loads(OUT.read_text())["normal"]["lines_per_hour"] if OUT.exists() else None
        if normal is None:
            print("calibrate normal first", file=sys.stderr)
            return 1
        busy = measure(PEAK, normal * args.factor, round(pallets * args.factor))
        print(f"peak at factor {args.factor}: {normal * args.factor:.0f} lines/h, {busy:.1%} busy")
        return 0

    lines, busy, tried = calibrate_normal()
    result: dict[str, object] = {
        "target_busy": TARGET,
        "seeds": [SEEDS.start, SEEDS.stop - 1],
        "normal": {"lines_per_hour": lines, "inbound_pallets": pallets, "busy": round(busy, 4)},
        "bisection": tried,
    }
    if not PORT.exists():
        result["peak"] = None
        OUT.write_text(json.dumps(result, indent=1) + "\n")
        print(f"{PORT} is missing: type the CBSL port table into it, then run this again")
        return 0
    factor = peak_factor(PORT)
    peak_lines, peak_pallets = round(lines * factor), round(pallets * factor)
    peak_busy = measure(PEAK, peak_lines, peak_pallets)
    result["peak"] = {
        "factor": round(factor, 4),
        "lines_per_hour": peak_lines,
        "inbound_pallets": peak_pallets,
        "busy": round(peak_busy, 4),
        "below_floor": peak_busy < PEAK_FLOOR,
    }
    OUT.write_text(json.dumps(result, indent=1) + "\n")
    print(f"peak: factor {factor:.3f}, {peak_lines} lines/h, FIFO pickers {peak_busy:.1%} busy")
    if peak_busy < PEAK_FLOOR:
        print(f"peak leaves FIFO pickers below {PEAK_FLOOR:.0%} busy: tell the team (spec §5.3)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
