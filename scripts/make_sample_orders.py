"""Write the sample WMS export in data/samples/: 300 orders for `peak`, and its location master.

The orders come from the UCI demand profile, as a generated run's would, and use the real
UCI stock codes as the export's codes. Peak's floor has 4,000 faces and the profile 4,000
codes, so velocity slotting gives each code one face: the most frequent nearest the front.
The location master lists the faces of the codes the orders use. Quantities come from
peak's line-unit range. Everything is drawn from fixed seeds, so the files don't change.

Usage: uv run python scripts/make_sample_orders.py
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from swarmshift.assumptions import load_assumptions
from swarmshift.demand.orders import generate_orders, velocity_order
from swarmshift.demand.profile import load_profile
from swarmshift.floor.layout import load_layout
from swarmshift.sim.rng import Streams
from swarmshift.sim.scenario import load_scenario
from swarmshift.sim.work import draw_units

PEAK = Path("data/scenarios/peak.yaml")
OUT = Path("data/samples")
ORDERS = 300
SEED = 500  # a seed no test or grid run uses for peak (tests 0-9, training 100-109)


def clock(start: str, seconds: float) -> str:
    hours, minutes = (int(x) for x in start.split(":"))
    total = hours * 3600 + minutes * 60 + int(seconds)
    return f"{total // 3600:02d}:{total // 60 % 60:02d}:{total % 60:02d}"


def main() -> None:
    peak = load_scenario(PEAK)
    layout = load_layout(peak.layout)
    assert peak.orders.demand is not None and peak.replenish is not None
    profile = load_profile(peak.orders.demand)
    order = velocity_order(layout)
    if len(order) > len(profile.skus):
        raise SystemExit(f"{layout.name} has more faces than the profile has codes")
    code_of = {sku: profile.skus[p][0] for p, sku in enumerate(order)}

    # Enough volume for a little over 300 orders over the shift, then the first 300.
    trolley = load_assumptions(peak.assumptions).trolley_lines
    sizes = [n for n in profile.lines_per_order if n <= trolley]
    mean = sum(n * profile.lines_per_order[n] for n in sizes) / sum(
        profile.lines_per_order[n] for n in sizes
    )
    hours = peak.shift.length_s / 3600
    orders = peak.orders.model_copy(update={"lines_per_hour": 1.1 * ORDERS * mean / hours})
    scenario = peak.model_copy(update={"orders": orders})
    tasks = generate_orders(scenario, layout, Streams(SEED), profile, trolley)[:ORDERS]
    if len(tasks) < ORDERS:
        raise SystemExit(f"only {len(tasks)} orders drawn; raise the volume")
    tasks = draw_units(tasks, *peak.replenish.line_units, np.random.default_rng(SEED))

    OUT.mkdir(parents=True, exist_ok=True)
    used: set[str] = set()
    with open(OUT / "orders.csv", "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["order_id", "sku", "qty", "created_at"])
        for k, task in enumerate(tasks):
            for line in task.lines:
                used.add(line.sku)
                at = clock(peak.shift.start, task.created_s)
                out.writerow([f"SO{100001 + k}", code_of[line.sku], line.units, at])
    with open(OUT / "locations.csv", "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["sku", "aisle", "bay", "side", "level"])
        for sku in sorted(used, key=lambda s: code_of[s]):
            face = layout.faces[sku]
            bay = int(face.slot.split(".s")[1]) + 1
            out.writerow([code_of[sku], face.aisle, bay, face.side, face.level])
    lines = sum(len(t.lines) for t in tasks)
    print(f"wrote {OUT}/orders.csv ({ORDERS} orders, {lines} lines) and locations.csv")


if __name__ == "__main__":
    main()
