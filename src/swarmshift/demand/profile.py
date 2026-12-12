"""A demand profile: what a scenario's orders look like, taken from a real order history.

It holds SKU popularity (stock codes ranked by order lines), how many lines orders have,
and when in the day they arrive. The simulator draws orders from it; it never sees the
history itself.
"""

from __future__ import annotations

import math
from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator


class DemandProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source: dict[str, str]  # dataset, licence, citation, file hash, the day's span
    skus: list[tuple[str, int]]  # stock codes by order lines, most first, ties by code
    lines_per_order: dict[int, int]  # orders with n distinct lines
    intraday: list[float]  # share of orders in each bin of the trading day; sums to 1
    bin_min: int = 30
    orders: int  # orders kept
    over_trolley_share: float | None = None  # orders longer than a trolley holds

    @field_validator("intraday")
    @classmethod
    def _shares(cls, v: list[float]) -> list[float]:
        if not v or min(v) < 0 or not math.isclose(sum(v), 1.0, abs_tol=1e-9):
            raise ValueError("intraday shares must be at least 0 and sum to 1")
        return v


def load_profile(path: Path) -> DemandProfile:
    return DemandProfile.model_validate_json(Path(path).read_text(encoding="utf-8"))
