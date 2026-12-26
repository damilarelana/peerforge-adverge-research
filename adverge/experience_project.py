# adverge/experience_project.py
"""Experience project contract (workstream H1).

An `AnimationProject` is the 2D/animation version record. An `ExperienceProject`
is the parent record for a 2D scene, an interactive 3D model or a physics
simulation. It stores the scene, behaviour, interaction, runtime, assets,
versions and the claim the author is allowed to make; it does not claim that a
renderer or a physics engine exists.

The contract is deliberately additive: `from_animation` converts an existing
project without changing its scene or versions, and `animation` remains the
source of truth for that slice.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

SCHEMA = 1
CLAIMS = ("illustrative_animation", "interactive_model", "physics_simulation")
SIMULATION_KEYS = ("state_variables", "units", "dof", "integrator",
                   "timestep", "seed", "validity_checks")
REQUIRED = ("schema_version", "project_id", "title", "intent", "style",
            "scene", "behaviour", "interaction", "runtime", "assets",
            "versions", "claims")


@dataclass
class ExperienceProject:
    project_id: str
    title: str
    intent: str
    scene: Dict[str, Any]
    behaviour: Dict[str, Any] = field(default_factory=dict)
    interaction: Dict[str, Any] = field(default_factory=dict)
    runtime: Dict[str, Any] = field(default_factory=dict)
    assets: List[Dict[str, Any]] = field(default_factory=list)
    versions: List[Dict[str, Any]] = field(default_factory=list)
    claims: List[str] = field(default_factory=lambda: ["illustrative_animation"])
    style: str = "clean technical illustration"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    schema_version: int = SCHEMA

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def validate(data: Mapping[str, Any]) -> Dict[str, Any]:
    errors: List[str] = []
    if not isinstance(data, Mapping):
        return {"ok": False, "errors": ["project is not an object"]}
    for key in REQUIRED:
        if key not in data:
            errors.append(key + " is required")
    if not str(data.get("project_id") or "").strip():
        errors.append("project_id is required")
    if not str(data.get("title") or "").strip():
        errors.append("title is required")
    for key in ("scene", "behaviour", "interaction", "runtime"):
        if key in data and not isinstance(data.get(key), Mapping):
            errors.append(key + " must be an object")
    if not isinstance(data.get("assets"), (list, tuple)):
        errors.append("assets must be a list")
    if not isinstance(data.get("versions"), (list, tuple)):
        errors.append("versions must be a list")
    claims = data.get("claims")
    if not isinstance(claims, (list, tuple)) or not claims:
        errors.append("at least one claim is required")
    else:
        for claim in claims:
            if claim not in CLAIMS:
                errors.append("unknown claim: " + str(claim))
        if "physics_simulation" in claims:
            simulation = (data.get("behaviour") or {}).get("simulation")
            if not isinstance(simulation, Mapping):
                errors.append("physics_simulation needs behaviour.simulation")
            else:
                for key in SIMULATION_KEYS:
                    if key not in simulation or simulation.get(key) in (None, "", [], {}):
                        errors.append("behaviour.simulation." + key + " is required")
    if int(data.get("schema_version") or 0) != SCHEMA:
        errors.append("schema_version must be %d" % SCHEMA)
    return {"ok": not errors, "errors": errors}


def create(project_id: str, title: str, *, intent: str = "",
           scene: Optional[Mapping[str, Any]] = None,
           claims: Optional[List[str]] = None,
           style: str = "clean technical illustration",
           behaviour: Optional[Mapping[str, Any]] = None,
           interaction: Optional[Mapping[str, Any]] = None,
           runtime: Optional[Mapping[str, Any]] = None,
           assets: Optional[List[Dict[str, Any]]] = None,
           versions: Optional[List[Dict[str, Any]]] = None) -> ExperienceProject:
    now = time.time()
    project = ExperienceProject(
        project_id=str(project_id), title=str(title), intent=str(intent or ""),
        scene=dict(scene or {}), behaviour=dict(behaviour or {}),
        interaction=dict(interaction or {}), runtime=dict(runtime or {}),
        assets=list(assets or []), versions=list(versions or []),
        claims=list(claims or ["illustrative_animation"]), style=str(style),
        created_at=now, updated_at=now)
    check = validate(project.as_dict())
    if not check["ok"]:
        raise ValueError("invalid experience project: " + "; ".join(check["errors"]))
    return project


def from_animation(animation, *, claims: Optional[List[str]] = None,
                   runtime: Optional[Mapping[str, Any]] = None) -> ExperienceProject:
    """Wrap an existing AnimationProject without changing its scene or versions."""
    data = animation.as_dict() if hasattr(animation, "as_dict") else dict(animation)
    versions = []
    for row in data.get("versions") or []:
        versions.append(dict(row) if isinstance(row, Mapping) else row)
    now = time.time()
    project = ExperienceProject(
        project_id=str(data.get("project_id") or ""),
        title=str(data.get("title") or "Animation"),
        intent="2D animation",
        scene=dict(data.get("scene") or {}),
        behaviour={"animation": {"versions": len(versions)}},
        interaction={"playback": True},
        runtime=dict(runtime or {"renderer": "svg"}),
        assets=[], versions=versions,
        claims=list(claims or ["illustrative_animation"]),
        style="clean technical illustration",
        created_at=float(data.get("created_at") or now),
        updated_at=now)
    check = validate(project.as_dict())
    if not check["ok"]:
        raise ValueError("invalid experience project: " + "; ".join(check["errors"]))
    return project


def save(project: ExperienceProject, path: Path | str) -> Path:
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


def load(path: Path | str) -> ExperienceProject:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    check = validate(data)
    if not check["ok"]:
        raise ValueError("stored experience project is invalid: " +
                         "; ".join(check["errors"]))
    return ExperienceProject(
        project_id=str(data["project_id"]), title=str(data["title"]),
        intent=str(data.get("intent") or ""), scene=dict(data.get("scene") or {}),
        behaviour=dict(data.get("behaviour") or {}),
        interaction=dict(data.get("interaction") or {}),
        runtime=dict(data.get("runtime") or {}),
        assets=list(data.get("assets") or []),
        versions=list(data.get("versions") or []),
        claims=list(data.get("claims") or []),
        style=str(data.get("style") or "clean technical illustration"),
        created_at=float(data.get("created_at") or time.time()),
        updated_at=float(data.get("updated_at") or time.time()),
        schema_version=int(data.get("schema_version") or SCHEMA))


def reopen(path: Path | str) -> Dict[str, Any]:
    project = load(path)
    return {"project": project.as_dict(), "valid": validate(project.as_dict())}
