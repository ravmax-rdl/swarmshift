"""Write and read event logs as deterministic gzipped JSON."""

from __future__ import annotations

import gzip
import io
import json
from pathlib import Path

from pydantic import BaseModel

from swarmshift.log.models import Event, RunHeader, RunLog, RunSummary


def to_ms(seconds: float) -> int:
    """Simulation seconds to integer log milliseconds."""
    return int(round(seconds * 1000))


class LogWriter:
    """Collects events during a run; `finish` orders them stably by start time."""

    def __init__(self, header: RunHeader) -> None:
        self.header = header
        self._events: list[Event] = []

    def emit(self, event: Event) -> None:
        self._events.append(event)

    def finish(self, summary: RunSummary) -> RunLog:
        events = sorted(self._events, key=lambda e: e.t)  # sorted() is stable
        return RunLog(header=self.header, events=events, summary=summary)


def write_log(log: RunLog, path: Path) -> None:
    """Gzip with mtime 0 and no stored filename, so the same log gives the same bytes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, compresslevel=9, mtime=0) as gz:
        gz.write(log.model_dump_json().encode("utf-8"))
    path.write_bytes(buf.getvalue())


def read_log(path: Path) -> RunLog:
    return RunLog.model_validate_json(gzip.decompress(Path(path).read_bytes()))


def _strip_property_titles(node: object) -> None:
    """Drop per-property titles so generated TypeScript inlines field types."""
    if isinstance(node, dict):
        for prop in node.get("properties", {}).values():
            if isinstance(prop, dict):
                prop.pop("title", None)
        for value in node.values():
            _strip_property_titles(value)
    elif isinstance(node, list):
        for item in node:
            _strip_property_titles(item)


def export_schema(path: Path, model: type[BaseModel] = RunLog) -> None:
    """The serialization schema: what a log file (or, given its model, a grid summary)
    contains, every field always present."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    schema = model.model_json_schema(mode="serialization")
    _strip_property_titles(schema)
    path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
