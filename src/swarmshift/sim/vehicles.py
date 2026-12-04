"""The vehicle pool: reach trucks and forklifts parked together, collected by drivers.

A vehicle is free while it is parked, up and not reserved. A breakdown takes a parked
vehicle down at once, and one in use when its driver parks it. The system hears of it
`report_s` later (spec §5.3), so until then the observed state still counts it free;
the pool itself never hands out a vehicle that is down. The engine reserves one for a
person at assignment, the person walks to the parking area and takes it, and parks it
again when their next task needs no vehicle of its kind (spec §5.3).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import simpy

from swarmshift.log.models import VehicleEvent
from swarmshift.log.writer import LogWriter, to_ms
from swarmshift.sim.motion import Mover


@dataclass(eq=False)
class Vehicle:
    id: str
    kind: str
    mover: Mover
    parked: bool = True
    reserved: bool = False
    up: bool = True
    driver: str | None = field(default=None)
    failing: bool = False  # broken down while in use: it goes down when parked
    reported_down: bool = False  # the system knows it is down
    downs: int = 0  # times it has gone down, so a late report matches its breakdown

    @property
    def free(self) -> bool:
        """Truly free: parked, up and unreserved."""
        return self.parked and self.up and not self.reserved

    @property
    def seen_free(self) -> bool:
        """Free as the system sees it: parked, unreserved, and not reported down."""
        return self.parked and not self.reserved and not self.reported_down


class VehiclePool:
    def __init__(
        self,
        env: simpy.Environment,
        writer: LogWriter,
        vehicles: list[Vehicle],
        parking: str,
        on_change: Callable[[str, bool], None] | None = None,
        report_s: float = 120.0,
    ) -> None:
        self.env = env
        self.writer = writer
        self.vehicles = sorted(vehicles, key=lambda v: v.id)
        self.parking = parking
        self.on_change = on_change  # (vehicle id, free) whenever a vehicle's freedom changes
        self.report_s = report_s
        self._freed = env.event()

    def free_count(self, kind: str) -> int:
        """Free vehicles of a kind, as the system sees them."""
        return sum(1 for v in self.vehicles if v.kind == kind and v.seen_free)

    def get(self, vid: str) -> Vehicle:
        return next(v for v in self.vehicles if v.id == vid)

    def kinds(self) -> list[str]:
        return sorted({v.kind for v in self.vehicles})

    def freed(self) -> simpy.Event:
        """Fires the next time a vehicle becomes free."""
        return self._freed

    def reserve(self, kind: str) -> Vehicle | None:
        """The lowest-id free vehicle of a kind, now reserved; None if there is none."""
        for v in self.vehicles:
            if v.kind == kind and v.free:
                v.reserved = True
                self._changed(v)
                return v
        return None

    def release(self, vehicle: Vehicle) -> None:
        """Give back a reservation that was never used."""
        vehicle.reserved = False
        self._changed(vehicle)

    def take(self, vehicle: Vehicle, driver: str) -> None:
        vehicle.parked, vehicle.reserved, vehicle.driver = False, False, driver
        self.writer.emit(
            VehicleEvent(t=to_ms(self.env.now), vehicle=vehicle.id, state="taken", driver=driver)
        )

    def park(self, vehicle: Vehicle) -> None:
        vehicle.parked, vehicle.driver = True, None
        self.writer.emit(VehicleEvent(t=to_ms(self.env.now), vehicle=vehicle.id, state="parked"))
        if vehicle.failing:
            self._down(vehicle)
        else:
            self._changed(vehicle)

    def strike(self, vehicle: Vehicle) -> None:
        """A breakdown: down now if parked, else when its driver next parks it."""
        if not vehicle.up:  # already down
            return
        if vehicle.parked:
            self._down(vehicle)
        else:
            vehicle.failing = True

    def repair(self, vehicle: Vehicle) -> None:
        """Back in service; the system sees a repair at once."""
        vehicle.failing = False
        if vehicle.up:
            return
        vehicle.up, vehicle.reported_down = True, False
        self.writer.emit(VehicleEvent(t=to_ms(self.env.now), vehicle=vehicle.id, state="up"))
        self._changed(vehicle)

    def _down(self, vehicle: Vehicle) -> None:
        vehicle.up, vehicle.failing = False, False
        vehicle.downs += 1
        self.writer.emit(VehicleEvent(t=to_ms(self.env.now), vehicle=vehicle.id, state="down"))
        self._changed(vehicle)
        self.env.process(self._report(vehicle, vehicle.downs))

    def _report(self, vehicle: Vehicle, down: int):
        yield self.env.timeout(self.report_s)
        if not vehicle.up and vehicle.downs == down:
            vehicle.reported_down = True
            self.writer.emit(
                VehicleEvent(t=to_ms(self.env.now), vehicle=vehicle.id, state="reported_down")
            )

    def _changed(self, vehicle: Vehicle) -> None:
        if self.on_change is not None:
            self.on_change(vehicle.id, vehicle.free)
        if vehicle.free:
            fired, self._freed = self._freed, self.env.event()
            fired.succeed()
