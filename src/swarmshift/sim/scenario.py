"""Scenario files: who works, for how long, on what floor, with how much work."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ShiftSpec(_Model):
    start: str = Field(pattern=r"^\d{2}:\d{2}$")
    length_s: int = Field(gt=0)


class PersonSpec(_Model):
    id: str
    licences: list[str]
    role: str
    group: Literal["permanent", "temporary"]


class OrderSpec(_Model):
    lines_per_hour: float = Field(ge=0)
    lines_per_order: tuple[int, int]

    @field_validator("lines_per_order")
    @classmethod
    def _ordered_range(cls, v: tuple[int, int]) -> tuple[int, int]:
        lo, hi = v
        if not 1 <= lo <= hi:
            raise ValueError("lines_per_order must be [lo, hi] with 1 <= lo <= hi")
        return v


class ScenarioSpec(_Model):
    name: str
    layout: Path
    assumptions: Path
    shift: ShiftSpec
    people: list[PersonSpec]
    orders: OrderSpec


def load_scenario(path: Path) -> ScenarioSpec:
    """Load a scenario; `layout` and `assumptions` resolve relative to the scenario file."""
    path = Path(path)
    raw = yaml.safe_load(path.read_text())
    base = path.resolve().parent
    raw["layout"] = (base / raw["layout"]).resolve()
    raw["assumptions"] = (base / raw["assumptions"]).resolve()
    return ScenarioSpec.model_validate(raw)
