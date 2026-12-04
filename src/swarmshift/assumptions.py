"""Labelled modelling assumptions (speeds, times, intervals) loaded from YAML."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict


class Assumptions(BaseModel):
    model_config = ConfigDict(frozen=True)

    picker_speed_mps: float
    pick_time_mean_s: float
    pick_time_sigma: float
    wms_export_interval_s: int
    kpi_tick_s: int


def _entry(raw: dict[str, Any], key: str) -> dict[str, Any]:
    entry = raw.get(key)
    if not isinstance(entry, dict):
        raise ValueError(f"assumption '{key}' is missing or not a mapping")
    if not entry.get("source"):
        raise ValueError(f"assumption '{key}' has no source label")
    return entry


def load_assumptions(path: Path) -> Assumptions:
    raw = yaml.safe_load(Path(path).read_text())
    pick = _entry(raw, "pick_time_s")
    return Assumptions(
        picker_speed_mps=_entry(raw, "picker_speed_mps")["value"],
        pick_time_mean_s=pick["mean"],
        pick_time_sigma=pick["sigma"],
        wms_export_interval_s=_entry(raw, "wms_export_interval_s")["value"],
        kpi_tick_s=_entry(raw, "kpi_tick_s")["value"],
    )
