"""Synthetic unit weights for SKUs, and which tasks count as heavy work (spec §5.5).

Each SKU weighs one of a few classes, drawn once from a fixed seed over the sorted SKU ids,
so a SKU weighs the same in every run and on every layout that has it. Pallet tasks are
heavy; a pick list is heavy when its units weigh more than a threshold; counts are light.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import numpy as np

from swarmshift.sim.work import PickTask, Task

WEIGHT_SEED = 20261205  # fixed: weights belong to the warehouse, not to the run's seed
PALLET_CLASSES = frozenset({"replenish", "putaway", "unload", "load"})


def unit_weights(
    skus: Iterable[str], kg: tuple[float, ...], shares: tuple[float, ...]
) -> dict[str, float]:
    ordered = sorted(skus)
    p = np.asarray(shares, dtype=float)
    draws = np.random.default_rng(WEIGHT_SEED).choice(len(kg), size=len(ordered), p=p / p.sum())
    return {sku: float(kg[int(k)]) for sku, k in zip(ordered, draws, strict=True)}


def is_heavy(task: Task, unit_kg: Mapping[str, float], heavy_list_kg: float) -> bool:
    if task.cls in PALLET_CLASSES:
        return True
    if isinstance(task, PickTask):
        return sum(ln.units * unit_kg[ln.sku] for ln in task.lines) > heavy_list_kg
    return False
