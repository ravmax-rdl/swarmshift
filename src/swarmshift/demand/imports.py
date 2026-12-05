"""Orders from a WMS export, in place of generated ones (spec §5.3, scene 8).

Order lines are `order_id, sku, qty, created_at`. An order arrives at its first line's
time, read as a clock time on the shift's day. Orders from before the shift wait at its
start, the overnight backlog; orders from after it ends are left out and counted. A SKU
twice in one order is one line with the quantities added, and no order may have more lines
than a trolley holds.

Without a location master, `sku` is a layout SKU. With one (`sku, aisle, bay, side, level`,
bays and levels counting from 1), `sku` is the export's own code and the master says which
face holds it. Bad input raises CsvError naming the file, the row and the column.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from swarmshift.floor.layout import Layout
from swarmshift.sim.scenario import ScenarioSpec
from swarmshift.sim.work import PickLine, PickTask

ORDER_COLUMNS = ("order_id", "sku", "qty", "created_at")
LOCATION_COLUMNS = ("sku", "aisle", "bay", "side", "level")
CLOCK = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}(?:\.\d+)?))?$")


class CsvError(ValueError):
    """An import file the run can't use, with the row and column that say why."""


@dataclass(frozen=True)
class Imported:
    tasks: list[PickTask]
    backlog: int  # orders from before the shift, waiting at its start
    after_shift: int  # orders from after the shift ends, left out


def _rows(path: Path, columns: tuple[str, ...]) -> Iterator[tuple[str, dict[str, str]]]:
    """Each data row with its place ("orders.csv row 2"), cells stripped."""
    try:
        f = open(path, newline="", encoding="utf-8-sig")
    except OSError as exc:
        raise CsvError(f"{path}: {exc.strerror or exc}") from exc
    with f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise CsvError(f"{path.name}: the file is empty")
        header = [c.strip() for c in reader.fieldnames]
        missing = [c for c in columns if c not in header]
        if missing:
            raise CsvError(f"{path.name} row 1: missing column {', '.join(missing)}")
        reader.fieldnames = header
        for raw in reader:
            row = {k: (v or "").strip() for k, v in raw.items() if k in columns}
            if any(row.values()):
                yield f"{path.name} row {reader.line_num}", row


def _cell(at: str, row: dict[str, str], column: str) -> str:
    if not row[column]:
        raise CsvError(f"{at}, column {column}: empty")
    return row[column]


def _count(at: str, row: dict[str, str], column: str) -> int:
    value = _cell(at, row, column)
    if not value.isdigit() or int(value) < 1:
        raise CsvError(f"{at}, column {column}: '{value}' is not a whole number above 0")
    return int(value)


def _clock_s(at: str, value: str) -> float:
    """Seconds after midnight of a clock time or an ISO date-time's time of day."""
    if m := CLOCK.match(value):
        hours, minutes, seconds = int(m[1]), int(m[2]), float(m[3] or 0)
        if hours < 24 and minutes < 60 and seconds < 60:
            return hours * 3600 + minutes * 60 + seconds
    else:
        try:
            t = datetime.fromisoformat(value)
            return t.hour * 3600 + t.minute * 60 + t.second + t.microsecond / 1e6
        except ValueError:
            pass
    raise CsvError(f"{at}, column created_at: '{value}' is not HH:MM, HH:MM:SS or an ISO date-time")


def read_locations(path: Path, layout: Layout) -> dict[str, str]:
    """The export's codes, each to the layout SKU whose face the master puts it at."""
    faces = {(f.aisle, f.slot, f.side, f.level): f.sku for f in layout.faces.values()}
    codes: dict[str, str] = {}
    held: dict[tuple[str, str, str, int], str] = {}
    for at, row in _rows(path, LOCATION_COLUMNS):
        code = _cell(at, row, "sku")
        aisle = _cell(at, row, "aisle")
        if aisle.isdigit():
            aisle = f"A{int(aisle):02d}"
        bay, level = _count(at, row, "bay"), _count(at, row, "level")
        side = _cell(at, row, "side").upper()
        where = f"{aisle} bay {bay} side {side} level {level}"
        key = (aisle, f"{aisle}.s{bay - 1:02d}", side, level)
        if key not in faces:
            raise CsvError(f"{at}: no face at {where} on {layout.name}")
        if key in held:
            raise CsvError(f"{at}: {code} and {held[key]} are both at {where}")
        if code in codes:
            raise CsvError(f"{at}: {code} is listed twice")
        held[key] = code
        codes[code] = faces[key]
    if not codes:
        raise CsvError(f"{path.name}: no locations")
    return codes


def read_orders(
    path: Path,
    layout: Layout,
    scenario: ScenarioSpec,
    locations: dict[str, str] | None,
    trolley_lines: int,
) -> Imported:
    start_s = scenario.at_s("00:00") * -1  # the shift's start, seconds after midnight
    first_s: dict[str, float] = {}  # order -> its first line's time, from the shift start
    units: dict[str, dict[str, int]] = {}  # order -> SKU -> units
    for at, row in _rows(path, ORDER_COLUMNS):
        order = _cell(at, row, "order_id")
        code = _cell(at, row, "sku")
        if locations is None:
            if code not in layout.faces:
                raise CsvError(f"{at}, column sku: {code} is not a SKU on {layout.name}")
            sku = code
        elif code in locations:
            sku = locations[code]
        else:
            raise CsvError(f"{at}, column sku: {code} is not in the location master")
        qty = _count(at, row, "qty")
        t = _clock_s(at, _cell(at, row, "created_at")) - start_s
        first_s.setdefault(order, t)
        lines = units.setdefault(order, {})
        lines[sku] = lines.get(sku, 0) + qty
        if len(lines) > trolley_lines:
            raise CsvError(f"{at}: order {order} has more than {trolley_lines} lines")
    if not units:
        raise CsvError(f"{path.name}: no order lines")
    shift = scenario.shift.length_s
    backlog = sum(1 for t in first_s.values() if t < 0)
    kept = [o for o in first_s if first_s[o] < shift]  # file order breaks equal times
    kept.sort(key=lambda o: max(0.0, first_s[o]))
    tasks = []
    for order in kept:
        lines = tuple(
            PickLine(sku=sku, slot=layout.faces[sku].slot, aisle=layout.faces[sku].aisle, units=n)
            for sku, n in sorted(units[order].items())
        )
        created = round(max(0.0, first_s[order]), 3)
        tasks.append(PickTask(id=f"T{len(tasks) + 1:04d}", created_s=created, lines=lines))
    return Imported(tasks, backlog, len(first_s) - len(kept))
