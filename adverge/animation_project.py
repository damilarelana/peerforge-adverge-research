# adverge/animation_project.py
"""Persistent animation project/version model (G6).

A rendered file is not the project. This module stores the scene, editable source
versions and links to rendered artifacts, with hashes and atomic JSON writes, so
a project can be reopened after the conversation ends.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from .animation import scene_from, validate_scene

SCHEMA = 1


@dataclass
class SourceVersion:
    version: int
    source: str
    sha256: str
    created_at: float
    rendered: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class AnimationProject:
    project_id: str
    title: str
    scene: Dict[str, Any]
    created_at: float
    updated_at: float
    versions: List[SourceVersion] = field(default_factory=list)
    schema: int = SCHEMA

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def create(project_id: str, scene: Mapping[str, Any]) -> AnimationProject:
    check = validate_scene(scene)
    if not check["ok"]:
        raise ValueError("invalid animation scene: " + "; ".join(check["errors"]))
    now = time.time()
    return AnimationProject(str(project_id), str(scene.get("title") or "Animation"),
                            dict(scene), now, now)


def add_version(project: AnimationProject, source: str,
                rendered: Optional[list] = None) -> AnimationProject:
    """Append an editable source version; identical source is idempotent."""
    text = str(source or "")
    if not text.strip():
        raise ValueError("source is required")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    for row in project.versions:
        if row.sha256 == digest:
            return project
    project.versions.append(SourceVersion(
        version=len(project.versions) + 1, source=text, sha256=digest,
        created_at=time.time(), rendered=list(rendered or [])))
    project.updated_at = time.time()
    return project


def link_rendered(project: AnimationProject, version: int, path: Path | str,
                  kind: str, metadata: Optional[Mapping[str, Any]] = None) -> AnimationProject:
    row = next((item for item in project.versions if item.version == int(version)), None)
    if row is None:
        raise KeyError("unknown version")
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(str(path))
    row.rendered.append({
        "kind": kind, "path": str(p), "bytes": p.stat().st_size,
        "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        "metadata": dict(metadata or {}),
    })
    project.updated_at = time.time()
    return project


def save(project: AnimationProject, path: Path | str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(project.as_dict(), indent=2, sort_keys=True)
    tmp = Path(tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))[1])
    try:
        tmp.write_text(raw, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return path


def load(path: Path | str) -> AnimationProject:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    versions = [SourceVersion(**row) for row in data.get("versions") or []]
    project = AnimationProject(
        project_id=str(data["project_id"]), title=str(data["title"]),
        scene=dict(data.get("scene") or {}), created_at=float(data["created_at"]),
        updated_at=float(data["updated_at"]), versions=versions,
        schema=int(data.get("schema") or SCHEMA))
    check = validate_scene(project.scene)
    if not check["ok"]:
        raise ValueError("stored project has an invalid scene")
    return project


def reopen(path: Path | str) -> Dict[str, Any]:
    project = load(path)
    return {"project": project.as_dict(),
            "latest_source": project.versions[-1].source if project.versions else "",
            "rendered_count": sum(len(v.rendered) for v in project.versions)}
