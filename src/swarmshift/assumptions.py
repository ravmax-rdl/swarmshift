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
    reach_speed_open_mps: float
    reach_speed_aisle_mps: float
    reach_handle_s: float
    forklift_speed_mps: float
    forklift_handle_s: float
    count_time_s: float
    count_list_locations: int
    count_sweep_window: int
    outbound_pallet_orders: int
    outbound_close_lead_s: float
    backout_recheck_s: float
    wrong_location_share: float
    duplicate_scan_share: float
    count_mismatch_share: float
    search_penalty_s: float
    temporary_search_factor: float
    temporary_pick_factor: float
    radio_in_s: float
    breakdown_report_s: float
    trolley_lines: int
    sku_unit_kg: tuple[float, ...]
    sku_unit_kg_shares: tuple[float, ...]
    heavy_list_kg: float


def _entry(raw: dict[str, Any], key: str) -> dict[str, Any]:
    entry = raw.get(key)
    if not isinstance(entry, dict):
        raise ValueError(f"assumption '{key}' is missing or not a mapping")
    if not entry.get("source"):
        raise ValueError(f"assumption '{key}' has no source label")
    return entry


def load_assumptions(path: Path) -> Assumptions:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    pick = _entry(raw, "pick_time_s")
    weights = _entry(raw, "sku_unit_kg")
    if len(weights["values"]) != len(weights["shares"]) or min(weights["shares"]) < 0:
        raise ValueError("assumption 'sku_unit_kg' needs one share, at least 0, per weight")
    return Assumptions(
        picker_speed_mps=_entry(raw, "picker_speed_mps")["value"],
        pick_time_mean_s=pick["mean"],
        pick_time_sigma=pick["sigma"],
        wms_export_interval_s=_entry(raw, "wms_export_interval_s")["value"],
        kpi_tick_s=_entry(raw, "kpi_tick_s")["value"],
        sku_unit_kg=tuple(weights["values"]),
        sku_unit_kg_shares=tuple(weights["shares"]),
        **{key: _entry(raw, key)["value"] for key in _PLAIN},
    )


_PLAIN = (
    "reach_speed_open_mps",
    "reach_speed_aisle_mps",
    "reach_handle_s",
    "forklift_speed_mps",
    "forklift_handle_s",
    "count_time_s",
    "count_list_locations",
    "count_sweep_window",
    "outbound_pallet_orders",
    "outbound_close_lead_s",
    "backout_recheck_s",
    "wrong_location_share",
    "duplicate_scan_share",
    "count_mismatch_share",
    "search_penalty_s",
    "temporary_search_factor",
    "temporary_pick_factor",
    "radio_in_s",
    "breakdown_report_s",
    "trolley_lines",
    "heavy_list_kg",
)
