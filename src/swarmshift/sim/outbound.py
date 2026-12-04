"""Outbound: orders onto trucks, and whether they make them (spec §5.3, KPI 3).

Each order goes on the first truck whose order cut-off is later than the order's creation.
A finished pick list is staged in its dock's staging lane, on that truck's open pallet. A
pallet closes at `pallet_orders` orders, or `close_lead_s` before its truck leaves, and
becomes one load task. After that close, each staged order is a pallet of its own. An order
is on time if its pallet is loaded before the truck leaves, and late otherwise, loaded or
not. Orders with no truck this shift are staged and never loaded, and are not due.
"""

from __future__ import annotations

from collections import defaultdict

Key = tuple[str, int]  # (dock, departure in s from shift start)


def departure_for(created_s: float, departures: list[tuple[int, int]]) -> int | None:
    """The first departure whose `orders_until` is later than `created_s`, or None.
    `departures` are (orders_until_s, depart_s) in time order."""
    for until_s, depart_s in departures:
        if created_s < until_s:
            return depart_s
    return None


class Outbound:
    def __init__(self, pallet_orders: int, close_lead_s: int) -> None:
        self.pallet_orders = pallet_orders
        self.close_lead_s = close_lead_s
        self._due: dict[Key, list[str]] = defaultdict(list)
        self._open: dict[Key, list[str]] = defaultdict(list)
        self._closed: set[Key] = set()
        self._departed: set[Key] = set()
        self._loaded_s: dict[str, float] = {}

    def expect(self, order: str, dock: str, depart_s: int) -> None:
        """An order due on a truck."""
        self._due[(dock, depart_s)].append(order)

    def due(self) -> int:
        return sum(len(orders) for orders in self._due.values())

    def stage(self, order: str, dock: str, depart_s: int, now_s: float) -> tuple[str, ...] | None:
        """Stage an order; the orders of a pallet that closes now, or None."""
        key = (dock, depart_s)
        if key in self._departed or now_s >= depart_s:
            return None
        if key in self._closed:
            return (order,)
        pallet = self._open[key]
        pallet.append(order)
        if len(pallet) >= self.pallet_orders:
            del self._open[key]
            return tuple(pallet)
        return None

    def close_due(self, now_s: float) -> list[tuple[str, int, tuple[str, ...]]]:
        """Close every pallet whose close time has come: (dock, depart_s, orders) each."""
        out = []
        for key in sorted({*self._open, *self._due}):
            dock, depart_s = key
            if key in self._closed or now_s < depart_s - self.close_lead_s:
                continue
            self._closed.add(key)
            orders = self._open.pop(key, [])
            if orders:
                out.append((dock, depart_s, tuple(orders)))
        return out

    def loaded(self, orders: tuple[str, ...], now_s: float) -> None:
        for order in orders:
            self._loaded_s[order] = now_s

    def depart(self, dock: str, depart_s: int) -> tuple[int, int]:
        """The truck leaves: (on time, late) of the orders due on it."""
        key = (dock, depart_s)
        self._departed.add(key)
        self._open.pop(key, None)
        orders = self._due.get(key, [])
        on_time = sum(1 for o in orders if self._loaded_s.get(o, depart_s) < depart_s)
        return on_time, len(orders) - on_time
