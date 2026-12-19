"""Pinned reader snapshots over committed task generations.

A snapshot captures the pointer generation and manifest once.  Repeated reads
from the same snapshot keep returning that generation's files even after a
newer generation becomes current, which gives a request-level consistent view
without locking writers.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import generations


class TaskSnapshot:
    """A read-only view pinned to one committed generation (or direct files)."""

    def __init__(self, task_dir: Path | str, kind: str = "report") -> None:
        self.task_dir = Path(task_dir)
        self.kind = str(kind or "report")
        pointer = generations.current_pointer(self.task_dir, self.kind)
        manifest = generations._load_manifest(self.task_dir, self.kind, pointer) if pointer else None
        if pointer and manifest:
            self.generation = str(pointer.get("generation") or "")
            self.manifest_sha256 = str(pointer.get("manifest_sha256") or "")
            self.manifest = manifest
        else:
            self.generation = ""
            self.manifest_sha256 = ""
            self.manifest = None

    @property
    def files(self) -> List[str]:
        if not self.manifest:
            return []
        return sorted((self.manifest.get("files") or {}).keys())

    def is_stale(self) -> bool:
        current = generations.current_pointer(self.task_dir, self.kind)
        if not current:
            return bool(self.generation)
        return (str(current.get("generation") or "") != self.generation
                or str(current.get("manifest_sha256") or "") != self.manifest_sha256)

    def read_bytes(self, name: str) -> bytes:
        if self.generation and self.manifest:
            files = self.manifest.get("files") or {}
            if name not in files:
                raise FileNotFoundError(
                    "%s is not part of pinned generation %s"
                    % (name, self.generation))
            data = generations.read_from_generation(
                self.task_dir, self.kind, self.generation, name)
            if data is None:
                raise FileNotFoundError(
                    "generation file %s is missing or corrupt" % name)
            return data
        return generations.read_file(self.task_dir, name, kind=self.kind, heal=False)

    def read_text(self, name: str, encoding: str = "utf-8") -> str:
        return self.read_bytes(name).decode(encoding)

    def read_json(self, name: str) -> Any:
        return json.loads(self.read_text(name))

    def refresh(self) -> "TaskSnapshot":
        return TaskSnapshot(self.task_dir, self.kind)


def snapshot(task_dir: Path | str, kind: str = "report") -> TaskSnapshot:
    return TaskSnapshot(task_dir, kind)


__all__ = ["TaskSnapshot", "snapshot"]
