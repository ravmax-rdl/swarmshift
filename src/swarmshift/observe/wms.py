"""WMS exports: tasks reach the observed state only at export ticks."""

from __future__ import annotations

import math


def visible_at_s(created_s: float, interval_s: int) -> float:
    """First export tick at or after `created_s` (ticks at 0, interval, 2 * interval, ...)."""
    return math.ceil(round(created_s / interval_s, 9)) * interval_s
