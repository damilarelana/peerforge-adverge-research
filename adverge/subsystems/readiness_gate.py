#!/usr/bin/env python3
"""PART 311 leaf: input-file readiness helpers.

This is the canonical leaf from PART 311 §311.5.8, not the full readiness
gate. The full gate lives in the specification; this module is materialised
because it is complete and testable.
"""
from pathlib import Path
from typing import List


def parse_input_files(task_md: Path) -> List[str]:
    """Read the comma-separated INPUT_FILES line from task.md, if present."""
    if not task_md.exists():
        return []
    for line in task_md.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if stripped.startswith("INPUT_FILES:"):
            raw = stripped.split(":", 1)[1]
            return [part.strip() for part in raw.split(",") if part.strip()]
    return []


def validate_input_files(task_dir: Path, task_md: Path) -> List[str]:
    """Return blockers for missing or unsafe input files (never raises)."""
    inputs_dir = Path(task_dir) / "inputs"
    if not inputs_dir.exists():
        return []
    blockers: List[str] = []
    for name in parse_input_files(task_md):
        if "/" in name or "\\" in name or ".." in name:
            blockers.append(f"INPUT_FILES entry is not a bare filename: {name!r}")
            continue
        if not (inputs_dir / name).is_file():
            blockers.append(f"INPUT_FILES missing from inputs/: {name}")
    return blockers
