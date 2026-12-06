"""Deploy the Swarmshift API to a Hugging Face Docker Space.

Usage (CI): HF_TOKEN=… HF_SPACE_ID=owner/swarmshift-api SWARMSHIFT_CORS_ORIGINS=https://… \
            uv run --group deploy python scripts/deploy_space.py
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

FILES = ["pyproject.toml", "uv.lock", ".python-version"]
DIRS = ["src", "data", "models"]
SPACE_FILES = ["deploy/space/Dockerfile", "deploy/space/README.md"]
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc", "raw")


def build_space_bundle(repo_root: Path, out_dir: Path) -> Path:
    """Copy exactly what the Space image needs into a fresh `out_dir`."""
    repo_root, out_dir = Path(repo_root), Path(out_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    for name in FILES:
        shutil.copy2(repo_root / name, out_dir / name)
    for name in DIRS:
        shutil.copytree(repo_root / name, out_dir / name, ignore=SKIP)
    for rel in SPACE_FILES:
        shutil.copy2(repo_root / rel, out_dir / Path(rel).name)
    return out_dir


def main() -> int:
    from huggingface_hub import HfApi

    token = os.environ.get("HF_TOKEN")
    space = os.environ.get("HF_SPACE_ID")
    if not token or not space:
        print("HF_TOKEN and HF_SPACE_ID must be set", file=sys.stderr)
        return 2
    origins = os.environ.get("SWARMSHIFT_CORS_ORIGINS", "")
    sha = os.environ.get("GITHUB_SHA", "local")[:7]
    api = HfApi(token=token)
    # Public: the viewer calls the API from the browser with no login.
    api.create_repo(space, repo_type="space", space_sdk="docker", private=False, exist_ok=True)
    if origins:
        api.add_space_variable(space, "SWARMSHIFT_CORS_ORIGINS", origins)
    with tempfile.TemporaryDirectory() as tmp:
        bundle = build_space_bundle(Path(__file__).resolve().parents[1], Path(tmp) / "bundle")
        api.upload_folder(
            repo_id=space,
            repo_type="space",
            folder_path=bundle,
            commit_message=f"deploy {sha}",
        )
    print(f"deployed {sha} to https://huggingface.co/spaces/{space}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
