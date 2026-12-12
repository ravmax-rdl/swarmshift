"""Which trained models a run uses, and where they come from (spec §5.7).

The models live in `models/`: one file per model and `models.json`, the manifest that
`swarmshift train`, `tune` and `keep` each write their sections of. A run names its models,
or takes the ones `keep` kept. The forecaster, the anomaly detector and tuned parameters
act only under Swarmshift; the task-time model serves every policy's estimates.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

MODEL_NAMES = ("anomaly", "forecaster", "task_times", "tuned")
MODELS_DIR = Path("models")
MANIFEST = "models.json"
FILES = {"anomaly": "anomaly.npz", "forecaster": "forecaster.txt", "task_times": "task_times.txt"}
SWARMSHIFT_ONLY = frozenset({"anomaly", "forecaster", "tuned"})
INITIALS = {"anomaly": "a", "forecaster": "f", "task_times": "t", "tuned": "p"}


class ModelError(ValueError):
    """A model a run asked for isn't there; the message names what is missing."""


@dataclass(frozen=True)
class ModelSet:
    forecaster: Any = None
    task_times: Any = None
    detector: Any = None
    tuned: dict[str, float] | None = None
    files: dict[str, str] = field(default_factory=dict)  # name -> "file#<8 hex digits>"

    @classmethod
    def none(cls) -> ModelSet:
        return cls()

    def names(self) -> list[str]:
        return sorted(self.files)


def file_label(path: Path) -> str:
    """A file's name and the first 8 hex digits of its SHA-256, e.g. orders.csv#1a2b3c4d."""
    return f"{path.name}#{hashlib.sha256(Path(path).read_bytes()).hexdigest()[:8]}"


def models_code(names: Iterable[str]) -> str:
    """The run-id suffix for explicitly named models: `-kaftp`, or `-k0` for none."""
    return "-k" + ("".join(INITIALS[n] for n in sorted(names)) or "0")


def read_manifest(models_dir: Path = MODELS_DIR) -> dict:
    path = Path(models_dir) / MANIFEST
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def rounded(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [rounded(v) for v in value]
    return value


def update_manifest(models_dir: Path, section: str, value: Any) -> None:
    """Replace one section of the manifest, keeping the others; sorted keys, 4 decimals."""
    models_dir = Path(models_dir)
    models_dir.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(models_dir)
    manifest[section] = rounded(value)
    text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    (models_dir / MANIFEST).write_text(text, encoding="utf-8")


def _tuned_params(models_dir: Path) -> dict[str, float] | None:
    return read_manifest(models_dir).get("tuned", {}).get("params")


def _present(name: str, models_dir: Path) -> bool:
    if name == "tuned":
        return _tuned_params(models_dir) is not None
    return (models_dir / FILES[name]).is_file()


def resolve_names(
    names: Iterable[str] | None, policy: str, models_dir: Path = MODELS_DIR
) -> tuple[str, ...]:
    """The models a run of this policy uses. None means the kept ones that are present;
    a model named outright must be there."""
    models_dir = Path(models_dir)
    explicit = names is not None
    wanted = set(read_manifest(models_dir).get("kept", []) if names is None else names)
    unknown = sorted(wanted - set(MODEL_NAMES))
    if unknown:
        raise ModelError(f"unknown model {', '.join(unknown)}: choose from {MODEL_NAMES}")
    if policy != "swarmshift":
        wanted -= SWARMSHIFT_ONLY
    chosen = []
    for name in sorted(wanted):
        if _present(name, models_dir):
            chosen.append(name)
        elif explicit:
            where = models_dir / (MANIFEST if name == "tuned" else FILES[name])
            what = "tuned parameters in" if name == "tuned" else "the file"
            raise ModelError(
                f"the {name} model needs {what} {where}: run `swarmshift train`"
                + (" and `swarmshift tune`" if name == "tuned" else "")
            )
    return tuple(chosen)


@lru_cache(maxsize=16)
def _loaded(name: str, path: str, label: str) -> Any:  # label: reload when the file changes
    if name == "forecaster":
        from swarmshift.ml.forecast import Forecaster

        return Forecaster.load(Path(path))
    if name == "task_times":
        from swarmshift.ml.task_times import TaskTimeModel

        return TaskTimeModel.load(Path(path))
    from swarmshift.ml.anomaly import Detector

    return Detector.load(Path(path))


def load_models(
    names: Iterable[str] | None, policy: str, models_dir: Path = MODELS_DIR, *, load: bool = True
) -> ModelSet:
    """The models a run uses, loaded; each file is read once per process. With `load`
    false only their labels and tuned values are read, which is all a params hash needs."""
    models_dir = Path(models_dir)
    members: dict[str, Any] = {}
    files: dict[str, str] = {}
    for name in resolve_names(names, policy, models_dir):
        if name == "tuned":
            params = _tuned_params(models_dir)
            text = json.dumps(params, sort_keys=True).encode()
            members["tuned"] = dict(params)
            files["tuned"] = f"{MANIFEST}#{hashlib.sha256(text).hexdigest()[:8]}"
            continue
        path = models_dir / FILES[name]
        files[name] = file_label(path)
        if load:
            member = "detector" if name == "anomaly" else name
            members[member] = _loaded(name, str(path), files[name])
    return ModelSet(**members, files=files)
