"""Scenario files: who works, for how long, on what floor, with how much work.

Each class of work beyond picking has its own optional section. Without it that work is
off, so a pick-only scenario stays pick-only: `vehicles`, `replenish`, `inbound`,
`outbound` and `counts`. Times in sections are clock times ("HH:MM") on the shift's day.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Clock = str  # "HH:MM"
CLOCK = r"^\d{2}:\d{2}$"
ROLES = ("pick", "count", "reach", "forklift")


def _clock_s(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 3600 + int(minutes) * 60


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ShiftSpec(_Model):
    start: str = Field(pattern=CLOCK)
    length_s: int = Field(gt=0)


class PersonSpec(_Model):
    id: str
    licences: list[str]
    role: str
    group: Literal["permanent", "temporary"]

    @model_validator(mode="after")
    def _role_is_licensed(self) -> PersonSpec:
        if self.role not in ROLES:
            raise ValueError(f"{self.id}: role '{self.role}' is not one of {', '.join(ROLES)}")
        if self.role not in self.licences:
            raise ValueError(f"{self.id}: role '{self.role}' needs the '{self.role}' licence")
        return self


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


class VehiclesSpec(_Model):
    reach_truck: int = Field(0, ge=0)
    forklift: int = Field(0, ge=0)


class ReplenishSpec(_Model):
    face_capacity_units: int = Field(gt=0)
    replenish_at_units: int = Field(ge=0)  # a replenishment is raised at or below this
    line_units: tuple[int, int] = (1, 3)  # units one pick line takes, uniform in [lo, hi]

    @model_validator(mode="after")
    def _below_capacity(self) -> ReplenishSpec:
        if self.replenish_at_units >= self.face_capacity_units:
            raise ValueError("replenish_at_units must be below face_capacity_units")
        return self


class InboundSpec(_Model):
    first: Clock = Field(pattern=CLOCK)
    every_min: int = Field(gt=0)
    last: Clock = Field(pattern=CLOCK)
    pallets: int = Field(ge=1)
    docks: list[str] = Field(min_length=1)
    reserve_free: int = Field(0, ge=0)  # free bulk reserve positions at shift start


class DepartureSpec(_Model):
    depart: Clock = Field(pattern=CLOCK)
    orders_until: Clock = Field(pattern=CLOCK)  # orders received before this go on the truck

    @model_validator(mode="after")
    def _after_cutoff(self) -> DepartureSpec:
        if _clock_s(self.depart) <= _clock_s(self.orders_until):
            raise ValueError(
                f"departure {self.depart} must come after its order cut-off {self.orders_until}"
            )
        return self


class OutboundSpec(_Model):
    docks: list[str] = Field(min_length=1)
    departures: list[DepartureSpec] = Field(min_length=1)

    @model_validator(mode="after")
    def _in_order(self) -> OutboundSpec:
        cutoffs = [_clock_s(d.orders_until) for d in self.departures]
        departs = [_clock_s(d.depart) for d in self.departures]
        if cutoffs != sorted(set(cutoffs)) or departs != sorted(set(departs)):
            raise ValueError("departures must be in time order, with distinct times")
        return self


class CountsSpec(_Model):
    sweep: bool = True  # the blanket count sweep (spec §5.3)


class ScenarioSpec(_Model):
    name: str
    layout: Path
    assumptions: Path
    shift: ShiftSpec
    people: list[PersonSpec]
    orders: OrderSpec
    vehicles: VehiclesSpec | None = None
    replenish: ReplenishSpec | None = None
    inbound: InboundSpec | None = None
    outbound: OutboundSpec | None = None
    counts: CountsSpec | None = None

    def at_s(self, hhmm: str) -> int:
        """Seconds from shift start to a clock time on the shift's day."""
        return _clock_s(hhmm) - _clock_s(self.shift.start)

    @model_validator(mode="after")
    def _times_inside_the_shift(self) -> ScenarioSpec:
        times: list[str] = []
        if self.inbound is not None:
            times += [self.inbound.first, self.inbound.last]
            if self.at_s(self.inbound.last) < self.at_s(self.inbound.first):
                raise ValueError("inbound: last must not come before first")
        if self.outbound is not None:
            times += [t for d in self.outbound.departures for t in (d.depart, d.orders_until)]
        for t in times:
            if not 0 <= self.at_s(t) < self.shift.length_s:
                raise ValueError(f"time {t} is outside the shift")
        return self

    @model_validator(mode="after")
    def _docks_used_once(self) -> ScenarioSpec:
        if self.inbound is not None and self.outbound is not None:
            both = sorted(set(self.inbound.docks) & set(self.outbound.docks))
            if both:
                raise ValueError(f"docks {', '.join(both)} are both inbound and outbound")
        return self


def _check_floor(spec: ScenarioSpec) -> None:
    """The floor must have what the scenario's work needs: its docks, a parking area for
    vehicles (it comes with the docks), bulk reserve for replenishment, and room for the
    free reserve positions."""
    raw = yaml.safe_load(spec.layout.read_text())
    name = raw.get("name", spec.layout.stem)
    docks = {f"D{k + 1}" for k in range(int(raw.get("docks", 0)))}
    reserve = int(raw.get("reserve_locations", 0)) * int(raw.get("reserve_positions", 0))
    if (
        spec.vehicles is not None
        and spec.vehicles.reach_truck + spec.vehicles.forklift
        and not docks
    ):
        raise ValueError(f"vehicles: layout '{name}' has no parking area; parking comes with docks")
    if spec.replenish is not None and not reserve:
        raise ValueError(f"replenish: layout '{name}' has no bulk reserve to bring pallets from")
    if spec.inbound is not None and spec.inbound.reserve_free > reserve:
        raise ValueError(
            f"inbound: reserve_free {spec.inbound.reserve_free} is more than the {reserve} "
            f"reserve positions on layout '{name}'"
        )
    for section in (spec.inbound, spec.outbound):
        if section is None:
            continue
        for dock in section.docks:
            if dock not in docks:
                raise ValueError(
                    f"{type(section).__name__[:-4].lower()}: dock {dock} is not on the layout "
                    f"'{raw.get('name', spec.layout.stem)}' ({spec.layout.name})"
                )


def load_scenario(path: Path) -> ScenarioSpec:
    """Load a scenario; `layout` and `assumptions` resolve relative to the scenario file."""
    path = Path(path)
    raw = yaml.safe_load(path.read_text())
    base = path.resolve().parent
    raw["layout"] = (base / raw["layout"]).resolve()
    raw["assumptions"] = (base / raw["assumptions"]).resolve()
    spec = ScenarioSpec.model_validate(raw)
    _check_floor(spec)
    return spec
