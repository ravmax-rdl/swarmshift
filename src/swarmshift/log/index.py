"""A listing of the runs in a folder, shared by the API and the static hosting index."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from swarmshift.log.writer import read_log

LOG_SUFFIX = ".json.gz"


class RunInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    scenario: str
    policy: str
    seed: int
    schema_version: str


def build_index(runs_dir: Path) -> list[RunInfo]:
    infos = []
    for path in sorted(Path(runs_dir).glob(f"*{LOG_SUFFIX}")):
        header = read_log(path).header
        infos.append(
            RunInfo(
                id=path.name[: -len(LOG_SUFFIX)],
                scenario=header.run.scenario,
                policy=header.run.policy,
                seed=header.run.seed,
                schema_version=header.schema_version,
            )
        )
    return sorted(infos, key=lambda r: r.id)


def write_index(runs_dir: Path) -> Path:
    out = Path(runs_dir) / "index.json"
    out.write_text(
        json.dumps([r.model_dump() for r in build_index(runs_dir)], indent=2) + "\n",
        encoding="utf-8",
    )
    return out
