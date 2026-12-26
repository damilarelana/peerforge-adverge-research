#!/usr/bin/env python3
"""Minimal execution graph for the pipeline entry.

The spec's full ExecuGraph has richer projections; this module supplies the
contract the pipeline needs: create nodes, read them, finalize, persist.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Optional


class ExecuGraph:
    def __init__(self, task_id: str, task_dir: Path):
        self.task_id = task_id
        self.task_dir = Path(task_dir)
        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.created_at = time.time()
        self.status = "running"

    def add_node(self, node_id: str, kind: str, payload: Optional[Dict[str, Any]] = None) -> str:
        self.nodes[node_id] = {
            "id": node_id,
            "kind": kind,
            "payload": dict(payload or {}),
            "created_at": time.time(),
        }
        return node_id

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        return self.nodes.get(node_id)

    def finalize(self, status: str = "complete") -> Dict[str, Any]:
        self.status = status
        return self.to_dict()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "status": self.status,
            "nodes": list(self.nodes.values()),
            "created_at": self.created_at,
        }

    def save(self, path: Optional[Path] = None) -> Path:
        path = Path(path) if path else self.task_dir / "execugraph.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.to_dict(), indent=2, sort_keys=True)
        fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        return path
