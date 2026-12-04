"""The vehicle pool: reach trucks and forklifts parked together, collected by drivers.

A vehicle is free while it is parked, up and not reserved. The engine reserves one for a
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

    @property
    def free(self) -> bool:
        return self.parked and self.up and not self.reserved


class VehiclePool:
    def __init__(
        self,
        env: simpy.Environment,
        writer: LogWriter,
        vehicles: list[Vehicle],
        parking: str,
        on_change: Callable[[str, bool], None] | None = None,
    ) -> None:
        self.env = env
        self.writer = writer
        self.vehicles = sorted(vehicles, key=lambda v: v.id)
        self.parking = parking
        self.on_change = on_change  # (vehicle id, free) whenever a vehicle's freedom changes
        self._freed = env.event()

    def free_count(self, kind: str) -> int:
        return sum(1 for v in self.vehicles if v.kind == kind and v.free)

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
        self._changed(vehicle)

    def _changed(self, vehicle: Vehicle) -> None:
        if self.on_change is not None:
            self.on_change(vehicle.id, vehicle.free)
        if vehicle.free:
            fired, self._freed = self._freed, self.env.event()
            fired.succeed()
