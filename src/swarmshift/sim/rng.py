"""Independent seeded random streams, one per source of randomness.

Each stream is spawned from `SeedSequence(seed)` in a fixed order, so drawing more from
one stream never shifts another. That is what lets an override at time t leave the run
identical before t.
"""

from __future__ import annotations

import numpy as np

# Append new streams at the end: a child's stream depends only on its position, so the
# existing streams (and every log made before) stay the same.
STREAM_NAMES = (
    "arrivals",
    "task_times",
    "scans",
    "absences",
    "ties",
    "wrong_locations",
    "stock",
    "quantities",
    "routes",
    "inbound",
    "duplicates",
    "mismatches",
)
MIN_SEED, MAX_SEED = 0, 999
MIN_ORDERS_PCT, MAX_ORDERS_PCT = 50, 200  # order volume a run may ask for, % of the scenario
MAX_FAULT_PCT = 50  # the most staff absent or scans missing a run may ask for, %
MIN_SCALE_PCT, MAX_SCALE_PCT = 50, 200  # task times and staffing a run may ask for, %


class Streams:
    arrivals: np.random.Generator
    task_times: np.random.Generator
    scans: np.random.Generator
    absences: np.random.Generator
    ties: np.random.Generator
    wrong_locations: np.random.Generator
    stock: np.random.Generator
    quantities: np.random.Generator
    routes: np.random.Generator
    inbound: np.random.Generator
    duplicates: np.random.Generator
    mismatches: np.random.Generator

    def __init__(self, seed: int) -> None:
        if not MIN_SEED <= seed <= MAX_SEED:
            raise ValueError(f"seed must be between {MIN_SEED} and {MAX_SEED}, got {seed}")
        self.seed = seed
        children = np.random.SeedSequence(seed).spawn(len(STREAM_NAMES))
        for name, child in zip(STREAM_NAMES, children, strict=True):
            setattr(self, name, np.random.Generator(np.random.PCG64(child)))
