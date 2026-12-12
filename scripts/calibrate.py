"""Calibrate order volume (spec §5.3) and write data/demand/calibration.json.

Both days are set by bisection over the training seeds 100 to 109, never the test seeds:
`normal`'s lines an hour so FIFO pickers (role pick) are 75% busy, and `peak`'s so they are
90% busy, each within 1 point. Normal times the CBSL peak factor left FIFO pickers on peak
about 62% busy, because peak has 22 pickers to normal's 16, and the team decided on 5 Dec to
set peak by the 90% floor instead. The CBSL factor (the busiest month over the mean month of
Colombo's container handling) still scales peak's inbound pallets, the part of the day the
port's season reaches.

Without data/demand/cbsl-port.yaml it calibrates `normal` only. `--factor F` measures peak
at normal times F, to see where it would land; it writes nothing.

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
NORMAL_BUSY, PEAK_BUSY, TOLERANCE = 0.75, 0.90, 0.01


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
        path.write_text(yaml.safe_dump(child), encoding="utf-8")
        with ProcessPoolExecutor(max_workers=os.cpu_count()) as pool:
            shares = list(pool.map(_one, [(str(path), s, pickers) for s in SEEDS]))
    return sum(shares) / len(shares)


def bisect(
    base: Path, target: float, pallets: int | None = None
) -> tuple[int, float, list[dict[str, float]]]:
    """Lines an hour that leave FIFO pickers `target` busy, within TOLERANCE."""
    lo, hi = 200.0, 4000.0
    tried = []
    while True:
        mid = round((lo + hi) / 2)
        busy = measure(base, mid, pallets)
        tried.append({"lines_per_hour": mid, "busy": round(busy, 4)})
        print(f"  {base.stem} at {mid} lines/h: FIFO pickers {busy:.1%} busy", flush=True)
        if abs(busy - target) <= TOLERANCE or hi - lo <= 2:
            return mid, busy, tried
        lo, hi = (mid, hi) if busy < target else (lo, mid)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--factor", type=float, help="measure peak at normal times this")
    args = parser.parse_args()
    pallets = load_scenario(NORMAL).inbound.pallets
    if args.factor is not None:
        if not OUT.exists():
            print("calibrate normal first", file=sys.stderr)
            return 1
        normal = json.loads(OUT.read_text(encoding="utf-8"))["normal"]["lines_per_hour"]
        busy = measure(PEAK, normal * args.factor, round(pallets * args.factor))
        print(f"peak at {args.factor}x normal: {normal * args.factor:.0f} lines/h, {busy:.1%} busy")
        return 0

    lines, busy, tried = bisect(NORMAL, NORMAL_BUSY)
    result: dict[str, object] = {
        "seeds": [SEEDS.start, SEEDS.stop - 1],
        "normal": {
            "target_busy": NORMAL_BUSY,
            "lines_per_hour": lines,
            "inbound_pallets": pallets,
            "busy": round(busy, 4),
            "bisection": tried,
        },
        "peak": None,
    }
    if not PORT.exists():
        OUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
        print(f"{PORT} is missing: type the CBSL port table into it, then run this again")
        return 0
    factor = peak_factor(PORT)
    peak_pallets = round(pallets * factor)
    peak_lines, peak_busy, peak_tried = bisect(PEAK, PEAK_BUSY, peak_pallets)
    result["peak"] = {
        "target_busy": PEAK_BUSY,
        "lines_per_hour": peak_lines,
        "times_normal": round(peak_lines / lines, 3),
        "cbsl_factor": round(factor, 4),
        "inbound_pallets": peak_pallets,
        "busy": round(peak_busy, 4),
        "bisection": peak_tried,
    }
    OUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(
        f"normal {lines} lines/h ({busy:.1%} busy); peak {peak_lines} lines/h, "
        f"{peak_lines / lines:.2f}x normal ({peak_busy:.1%} busy), inbound {peak_pallets} "
        f"pallets a truck (CBSL factor {factor:.3f})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
