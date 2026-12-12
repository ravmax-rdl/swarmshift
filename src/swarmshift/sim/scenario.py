"""Scenario files: who works, for how long, on what floor, with how much work.

Each class of work beyond picking has its own optional section. Without it that work is
off, so a pick-only scenario stays pick-only: `vehicles`, `replenish`, `inbound`,
`outbound` and `counts`. Faults are off by default too: `absent` and `scans_missing`
(shares, at most half), `breaks`, `breakdowns` and `overrides`. Times in sections are clock
times ("HH:MM") on the shift's day.

A file may say `extends: peak.yaml`: its mappings merge into the base's key by key, and
lists and plain values replace the base's.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from swarmshift.floor.layout import Layout, load_layout

Clock = str  # "HH:MM"
CLOCK = r"^\d{2}:\d{2}$"
ROLES = ("pick", "count", "reach", "forklift")
MAX_OVERRIDES = 20  # spec §5.9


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
        if self.group == "temporary" and set(self.licences) != {"pick"}:
            raise ValueError(f"{self.id}: temporary staff hold only the pick licence")
        return self


class SurgeSpec(_Model):
    """Order arrivals multiplied by `factor` for `minutes` from a clock time."""

    from_: Clock = Field(alias="from", pattern=CLOCK)
    minutes: int = Field(gt=0)
    factor: float = Field(gt=0)


class OrderSpec(_Model):
    lines_per_hour: float = Field(ge=0)
    lines_per_order: tuple[int, int] | None = None  # the old generator's uniform range
    demand: Path | None = None  # a demand profile: order shape and arrival curve from data
    surges: list[SurgeSpec] = []

    @field_validator("lines_per_order")
    @classmethod
    def _ordered_range(cls, v: tuple[int, int] | None) -> tuple[int, int] | None:
        if v is not None and not 1 <= v[0] <= v[1]:
            raise ValueError("lines_per_order must be [lo, hi] with 1 <= lo <= hi")
        return v

    @model_validator(mode="after")
    def _shape(self) -> OrderSpec:
        if self.lines_per_order is None and self.demand is None:
            raise ValueError("orders need lines_per_order or demand")
        if self.surges and self.demand is None:
            raise ValueError("surges need a demand profile")
        return self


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


class BreaksSpec(_Model):
    """One break per person: person k in id order starts at starts[k mod len(starts)]."""

    starts: list[Annotated[str, Field(pattern=CLOCK)]] = Field(min_length=1)
    length_min: int = Field(gt=0)


class BreakdownSpec(_Model):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    vehicle: str
    from_: Clock = Field(alias="from", pattern=CLOCK)
    until: Clock = Field(pattern=CLOCK)


class ReassignOverride(_Model):
    """Give a waiting task to a named worker as their next task."""

    t: Clock = Field(pattern=CLOCK)
    type: Literal["reassign"]
    task: str
    worker: str


class SendVehicleOverride(_Model):
    """Send a vehicle's driver to a node after their current task."""

    t: Clock = Field(pattern=CLOCK)
    type: Literal["send_vehicle"]
    vehicle: str
    to: str


Override = Annotated[ReassignOverride | SendVehicleOverride, Field(discriminator="type")]


def fleet(vehicles: VehiclesSpec | None) -> list[tuple[str, str]]:
    """(id, kind) of every vehicle, sorted by id: FL1… forklifts and RT1… reach trucks."""
    if vehicles is None:
        return []
    out = [(f"RT{i + 1}", "reach_truck") for i in range(vehicles.reach_truck)]
    out += [(f"FL{i + 1}", "forklift") for i in range(vehicles.forklift)]
    return sorted(out)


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
    absent: float = Field(0.0, ge=0, le=0.5)  # share of people absent all shift
    scans_missing: float = Field(0.0, ge=0, le=0.5)  # share of scans the system never gets
    breaks: BreaksSpec | None = None
    breakdowns: list[BreakdownSpec] = Field(default_factory=list)
    overrides: list[Override] = Field(default_factory=list)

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
        if self.breaks is not None:
            times += self.breaks.starts
        times += [t for b in self.breakdowns for t in (b.from_, b.until)]
        for t in times:
            self.check_time(t)
        return self

    def check_time(self, t: str) -> None:
        if not 0 <= self.at_s(t) < self.shift.length_s:
            raise ValueError(f"time {t} is outside the shift")

    @model_validator(mode="after")
    def _breakdowns_fit_the_fleet(self) -> ScenarioSpec:
        ids = {vid for vid, _ in fleet(self.vehicles)}
        for b in self.breakdowns:
            if b.vehicle not in ids:
                raise ValueError(f"breakdowns: {b.vehicle} is not in the fleet")
            if self.at_s(b.until) <= self.at_s(b.from_):
                raise ValueError(f"breakdowns: {b.vehicle} must be repaired after {b.from_}")
        spans = sorted(
            (b.vehicle, self.at_s(b.from_), self.at_s(b.until), b.from_) for b in self.breakdowns
        )
        for (v1, _, until, _), (v2, start, _, clock) in zip(spans, spans[1:], strict=False):
            if v1 == v2 and start < until:  # back to back is fine
                raise ValueError(f"breakdowns: {v2} is already down at {clock}")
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
    raw = yaml.safe_load(spec.layout.read_text(encoding="utf-8"))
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
    if spec.overrides:
        check_overrides(spec.overrides, spec, load_layout(spec.layout))
    for section in (spec.inbound, spec.outbound):
        if section is None:
            continue
        for dock in section.docks:
            if dock not in docks:
                raise ValueError(
                    f"{type(section).__name__[:-4].lower()}: dock {dock} is not on the layout "
                    f"'{raw.get('name', spec.layout.stem)}' ({spec.layout.name})"
                )


def check_overrides(overrides: list, spec: ScenarioSpec, layout: Layout) -> None:
    """Overrides must fit the scenario: at most 20, inside the shift, and naming its people,
    its vehicles and open-floor nodes of its layout. Whether one can apply is decided when
    it is due."""
    if len(overrides) > MAX_OVERRIDES:
        raise ValueError(f"overrides: at most {MAX_OVERRIDES} overrides, got {len(overrides)}")
    people = {p.id for p in spec.people}
    vehicles = {vid for vid, _ in fleet(spec.vehicles)}
    for o in overrides:
        spec.check_time(o.t)
        if isinstance(o, ReassignOverride) and o.worker not in people:
            raise ValueError(f"overrides: worker {o.worker} is not one of the people")
        if isinstance(o, SendVehicleOverride):
            if o.vehicle not in vehicles:
                raise ValueError(f"overrides: vehicle {o.vehicle} is not in the fleet")
            if o.to not in layout.nodes:
                raise ValueError(f"overrides: node {o.to} is not on layout '{layout.name}'")
            if o.to not in layout.open_nodes:
                raise ValueError(
                    f"overrides: node {o.to} is inside an aisle; send vehicles to the open floor"
                )


# Paths a scenario file may set, each resolved against the folder of the file that sets it.
PATH_KEYS: tuple[tuple[str, ...], ...] = (("layout",), ("assumptions",), ("orders", "demand"))


def _merge(base: dict, child: dict) -> dict:
    """The child's mappings merge into the base's key by key; anything else replaces."""
    out = dict(base)
    for key, value in child.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def _read(path: Path, chain: tuple[Path, ...] = ()) -> tuple[dict, list[Path]]:
    """A scenario file merged over the files it extends, and those files, nearest first."""
    if path in chain:
        names = " -> ".join(p.name for p in (*chain, path))
        raise ValueError(f"scenarios extend each other in a cycle: {names}")
    if chain and not path.exists():
        raise ValueError(f"{chain[-1].name} extends {path.name}, which does not exist")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for keys in PATH_KEYS:
        section = raw
        for key in keys[:-1]:
            section = section.get(key) if isinstance(section.get(key), dict) else {}
        if keys[-1] in section:
            section[keys[-1]] = str((path.parent / section[keys[-1]]).resolve())
    parent = raw.pop("extends", None)
    if parent is None:
        return raw, []
    base_path = (path.parent / parent).resolve()
    if "name" not in raw:
        raise ValueError(f"{path.name} extends {base_path.name} and must give its own name")
    base, bases = _read(base_path, (*chain, path))
    return _merge(base, raw), [base_path, *bases]


def scenario_sources(path: Path) -> list[Path]:
    """The files a scenario reads besides itself, its layout and its assumptions: the files
    it extends, nearest first, then its demand profile if it has one."""
    raw, bases = _read(Path(path).resolve())
    demand = (raw.get("orders") or {}).get("demand")
    return bases + ([Path(demand)] if demand else [])


SCENARIOS = Path("data/scenarios")  # the shipped scenarios, found by name


def find_scenario(name: str, folder: Path = SCENARIOS) -> Path:
    """A scenario file, given its path or its name in `folder` (`peak` for peak.yaml)."""
    path = Path(name)
    if path.is_file():
        return path
    named = folder / f"{name}.yaml"
    if path.name == name and not path.suffix and named.is_file():
        return named
    known = ", ".join(sorted(p.stem for p in folder.glob("*.yaml")))
    raise ValueError(f"no scenario '{name}': give a scenario file, or one of {known}")


def load_scenario(path: Path) -> ScenarioSpec:
    """Load a scenario, merged over any file it `extends`. Paths resolve against the folder
    of the file that sets them."""
    raw, _ = _read(Path(path).resolve())
    spec = ScenarioSpec.model_validate(raw)
    _check_floor(spec)
    return spec
