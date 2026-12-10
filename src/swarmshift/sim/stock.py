"""Stock at the pick faces, and pallets in bulk reserve and overflow (spec §5.3).

Each forward face holds up to a capacity of units, and a replenishment is raised when a
pick leaves it at or below its reorder level; one is open per SKU at most. Short picks are
not modelled: a face stops at 0 and picking goes on.

Bulk reserve holds pallets at locations with a few positions each. Stock already there at
shift start is not tracked: it stands behind every SKU at its home location. Pallets put
away during the shift are tracked, in reserve or in overflow (one pallet per overflow slot),
so a replenishment can take the nearest one, and taking it frees its position.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from swarmshift.floor.layout import Layout


class Stock:
    def __init__(
        self, skus: list[str], capacity: int, reorder_at: int, rng: np.random.Generator
    ) -> None:
        self.capacity = capacity
        self.reorder_at = reorder_at
        self._units = {sku: int(rng.integers(reorder_at + 1, capacity + 1)) for sku in sorted(skus)}
        self._open: set[str] = set()

    def units(self, sku: str) -> int:
        return self._units[sku]

    def pick(self, sku: str, units: int) -> bool:
        """Take units from a face; True when this pick makes a replenishment due."""
        self._units[sku] = max(0, self._units[sku] - units)
        if self._units[sku] <= self.reorder_at and sku not in self._open:
            self._open.add(sku)
            return True
        return False

    def refill(self, sku: str) -> None:
        self._units[sku] = self.capacity
        self._open.discard(sku)


class Storage:
    def __init__(self, layout: Layout, reserve_free: int, metres: Callable[[str, str], float]):
        self.layout = layout
        self._metres = metres
        n = len(layout.reserve)
        self._free = {
            loc: (i + 1) * reserve_free // n - i * reserve_free // n
            for i, loc in enumerate(layout.reserve)
        }
        self._pallets: dict[str, list[str]] = {loc: [] for loc in layout.reserve}
        self._overflow: dict[str, str | None] = {slot: None for slot in layout.overflow}

    # --- reserve ---------------------------------------------------------------------------

    def free_reserve(self) -> int:
        return sum(self._free.values())

    def nearest_free_reserve(self, origin: str) -> str:
        free = [loc for loc, n in self._free.items() if n > 0]
        if not free:
            raise ValueError("no free reserve position")
        return min(free, key=lambda loc: (self._metres(origin, loc), loc))

    # --- overflow --------------------------------------------------------------------------

    def free_overflow(self) -> tuple[str, ...]:
        return tuple(slot for slot, sku in self._overflow.items() if sku is None)

    # --- pallets ---------------------------------------------------------------------------

    def put(self, location: str, sku: str) -> None:
        self.claim(location)
        self.store(location, sku)

    def claim(self, location: str) -> None:
        """Take a free position for a pallet on its way, so nobody else is sent there."""
        if location in self._overflow:
            if self._overflow[location] is not None:
                raise ValueError(f"overflow slot {location} is taken")
            self._overflow[location] = ""
            return
        if self._free.get(location, 0) <= 0:
            raise ValueError(f"reserve location {location} has no free position")
        self._free[location] -= 1

    def store(self, location: str, sku: str) -> None:
        """The pallet has arrived at a position claimed for it."""
        if location in self._overflow:
            self._overflow[location] = sku
        else:
            self._pallets[location].append(sku)

    def home(self, sku: str) -> str:
        """The reserve location that stands for a SKU's stock at shift start."""
        return self.layout.reserve[(int(sku[1:]) - 1) % len(self.layout.reserve)]

    def _node(self, location: str) -> str:
        """Where a truck goes for a location: the location, or an overflow slot's aisle entry."""
        if location in self._overflow:
            return self.layout.aisle(location.split(".")[0]).entry
        return location

    def source_for(self, sku: str, near: str) -> str:
        """The nearest tracked pallet of a SKU, in overflow or reserve, else its home."""
        held = [loc for loc, pallets in self._pallets.items() if sku in pallets]
        held += [slot for slot, s in self._overflow.items() if s == sku]
        if not held:
            return self.home(sku)
        return min(held, key=lambda loc: (self._metres(near, self._node(loc)), loc))

    def take(self, location: str, sku: str) -> None:
        """Take a pallet of a SKU; a tracked one frees its position."""
        if self._overflow.get(location) == sku:
            self._overflow[location] = None
        elif sku in self._pallets.get(location, []):
            self._pallets[location].remove(sku)
            self._free[location] += 1
