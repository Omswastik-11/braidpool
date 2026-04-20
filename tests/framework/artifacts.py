"""Artifact directory and JSON output helpers for prototype runs."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import shutil
from typing import Any

from .config import ProfileConfig


@dataclass
class RunLayout:
    """Resolved directory and file paths for a single test run."""

    run_dir: Path
    logs_dir: Path
    nodes_dir: Path
    metadata_file: Path
    resources_file: Path


def prepare_run_layout(profile: ProfileConfig, *, clean_existing: bool = True) -> RunLayout:
    """Create deterministic run directories and return their layout description."""

    run_dir = profile.artifacts_root / profile.name / profile.run_id
    logs_dir = run_dir / "logs"
    nodes_dir = run_dir / "nodes"

    if clean_existing and run_dir.exists():
        shutil.rmtree(run_dir)

    logs_dir.mkdir(parents=True, exist_ok=True)
    nodes_dir.mkdir(parents=True, exist_ok=True)

    return RunLayout(
        run_dir=run_dir,
        logs_dir=logs_dir,
        nodes_dir=nodes_dir,
        metadata_file=run_dir / "run_metadata.json",
        resources_file=run_dir / "resource_snapshots.json",
    )


def node_datadir(layout: RunLayout, node_name: str) -> Path:
    """Return and create deterministic node datadir under the run layout."""

    path = layout.nodes_dir / node_name
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_json(path: Path, payload: Any) -> None:
    """Write a JSON payload to disk with stable formatting for review/debug."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
