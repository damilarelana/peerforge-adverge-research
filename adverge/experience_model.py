"""H8/H9/H10/H11/H12/H14: modelling, IK, simulation and the experience compiler.

These are explicit deterministic models, not a validated physics engine. A
`physics_simulation` claim still requires the simulation contract from Part 461.
Units are metres/kilograms/seconds, the integrator is fixed-step semi-implicit
Euler, and every result carries the timestep and seed it used.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Sequence

SHAPES = ("box", "sphere", "plane", "cylinder", "cone", "torus")
DENSITY = 1000.0  # kg/m^3, an explicit nominal value, not a material claim


def _volume(shape: str, scale: Sequence[float]) -> float:
    x, y, z = [max(1e-6, abs(float(item))) for item in scale]
    if shape == "sphere":
        return (4.0 / 3.0) * math.pi * (x / 2.0) ** 3
    if shape == "cylinder":
        return math.pi * (x / 2.0) ** 2 * y
    if shape == "cone":
        return (math.pi * (x / 2.0) ** 2 * y) / 3.0
    if shape == "torus":
        return 2.0 * math.pi ** 2 * 0.4 * 0.15 ** 2
    if shape == "plane":
        return x * y * 0.01
    return x * y * z


def parts(project: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """H8/H12: one BOM part per scene object, with nominal mass."""
    scene = project.get("scene") if isinstance(project, Mapping) else None
    objects = scene.get("objects") if isinstance(scene, Mapping) else None
    if not isinstance(objects, list):
        return []
    out = []
    for row in objects:
        if not isinstance(row, Mapping):
            continue
        shape = str(row.get("shape") or "box")
        scale = row.get("scale") or [1, 1, 1]
        volume = _volume(shape, scale) if shape in SHAPES else 0.0
        out.append({
            "id": str(row.get("id") or ""),
            "label": str(row.get("label") or row.get("id") or ""),
            "shape": shape,
            "material": str(row.get("material") or "nominal"),
            "volume_m3": round(volume, 6),
            "mass_kg": round(volume * DENSITY, 3),
            "position": list(row.get("position") or [0, 0, 0]),
        })
    return out


def bom(rows: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """H12: aggregate identical shape/material parts into BOM rows."""
    grouped: Dict[tuple, Dict[str, Any]] = {}
    for row in rows:
        key = (str(row.get("shape")), str(row.get("material")))
        entry = grouped.setdefault(key, {
            "shape": key[0], "material": key[1], "count": 0,
            "mass_kg": 0.0, "ids": []})
        entry["count"] += 1
        entry["mass_kg"] = round(entry["mass_kg"] + float(row.get("mass_kg") or 0), 3)
        entry["ids"].append(str(row.get("id")))
    return [grouped[key] for key in sorted(grouped)]


def explode(rows: Sequence[Mapping[str, Any]], *, tier: float = 0.35
            ) -> List[Dict[str, Any]]:
    """H12: deterministic radial offsets for the teardown view."""
    if not rows:
        return []
    centre = [sum(float((row.get("position") or [0, 0, 0])[axis])
                  for row in rows) / len(rows) for axis in range(3)]
    out = []
    for index, row in enumerate(rows):
        pos = [float(item) for item in (row.get("position") or [0, 0, 0])]
        direction = [pos[axis] - centre[axis] for axis in range(3)]
        length = math.sqrt(sum(item * item for item in direction)) or 1.0
        offset = [round((item / length) * tier, 4) for item in direction]
        if not any(offset):
            offset = [0.0, round(tier * (index + 1), 4), 0.0]
        out.append({"id": str(row.get("id")), "offset": offset,
                    "tier": round(float(tier), 4)})
    return out


def two_bone_ik(root: Sequence[float], target: Sequence[float],
                upper: float, lower: float, *, bend: float = 1.0
                ) -> Dict[str, Any]:
    """H9: planar two-bone IK with a deterministic bend sign.

    Returns ``joint`` and ``end``. An unreachable target is clamped to the
    reachable circle and reported as ``clamped``; a degenerate root/target is
    ``invalid`` rather than NaN.
    """
    if len(root) != 3 or len(target) != 3 or upper <= 0 or lower <= 0:
        return {"ok": False, "unavailable": True, "reason": "invalid_input"}
    dx = float(target[0]) - float(root[0])
    dz = float(target[2]) - float(root[2])
    distance = math.hypot(dx, dz)
    clamped = False
    if distance < 1e-9:
        return {"ok": False, "unavailable": True, "reason": "coincident"}
    reach = upper + lower
    if distance > reach:
        scale = reach / distance
        dx, dz, distance = dx * scale, dz * scale, reach
        clamped = True
    minimum = abs(upper - lower)
    if distance < minimum:
        scale = minimum / distance
        dx, dz, distance = dx * scale, dz * scale, minimum
        clamped = True
    cos_alpha = max(-1.0, min(1.0, (upper ** 2 + distance ** 2 - lower ** 2) /
                               (2 * upper * distance)))
    alpha = math.acos(cos_alpha)
    base = math.atan2(dz, dx)
    angle = base + (alpha * (1.0 if bend >= 0 else -1.0))
    joint = [float(root[0]) + upper * math.cos(angle), float(root[1]),
             float(root[2]) + upper * math.sin(angle)]
    end = [float(root[0]) + dx, float(root[1]), float(root[2]) + dz]
    return {"ok": True, "clamped": clamped, "joint": [round(v, 4) for v in joint],
            "end": [round(v, 4) for v in end],
            "reach": round(reach, 4), "distance": round(distance, 4)}


def simulate(project: Mapping[str, Any], *, steps: int = 120,
             timestep: float = 1.0 / 60.0, seed: int = 0,
             gravity: float = -9.81) -> Dict[str, Any]:
    """H10: fixed-step semi-implicit Euler over the contract's bodies.

    The scene's ``behaviour.simulation`` must carry the Part 461 contract. Each
    body starts at its object position with the contract's velocity. A plane at
    y=0 is the only contact. This is a simplified model; it is not a validated
    physics engine.
    """
    behaviour = project.get("behaviour") if isinstance(project, Mapping) else None
    contract = behaviour.get("simulation") if isinstance(behaviour, Mapping) else None
    required = ("state_variables", "units", "dof", "integrator", "timestep",
                "seed", "validity_checks")
    if not isinstance(contract, Mapping):
        return {"ok": False, "unavailable": True, "reason": "missing_simulation_contract"}
    missing = [key for key in required if key not in contract]
    if missing:
        return {"ok": False, "unavailable": True,
                "reason": "incomplete_simulation_contract", "missing": missing}
    if str(contract.get("integrator")) not in ("semi_implicit_euler", "euler"):
        return {"ok": False, "unavailable": True, "reason": "unsupported_integrator"}
    bodies = []
    for row in (project.get("scene") or {}).get("objects") or []:
        if not isinstance(row, Mapping) or not row.get("dynamic"):
            continue
        bodies.append({"id": str(row.get("id")),
                       "position": [float(v) for v in (row.get("position") or [0, 0, 0])],
                       "velocity": [float(v) for v in (row.get("velocity") or [0, 0, 0])],
                       "mass": float(row.get("mass") or 1.0)})
    if not bodies:
        return {"ok": False, "unavailable": True, "reason": "no_dynamic_bodies"}
    frames = []
    for step in range(max(1, int(steps))):
        for body in bodies:
            body["velocity"][1] += gravity * timestep
            for axis in range(3):
                body["position"][axis] += body["velocity"][axis] * timestep
            floor = 0.0
            if body["position"][1] < floor:
                body["position"][1] = floor
                body["velocity"][1] = 0.0
        if step % 10 == 0 or step == steps - 1:
            frames.append({"step": step,
                           "bodies": [{"id": b["id"],
                                       "position": [round(v, 4) for v in b["position"]],
                                       "velocity": [round(v, 4) for v in b["velocity"]]}
                                      for b in bodies]})
    return {"ok": True, "timestep": timestep, "seed": seed,
            "integrator": "semi_implicit_euler", "units": "m/kg/s",
            "steps": steps, "frames": frames,
            "caveat": "simplified fixed-step model; not a validated engine"}


def audio_events(project: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """H11: deterministic procedural audio events, no external assets."""
    behaviour = project.get("behaviour") if isinstance(project, Mapping) else None
    events = behaviour.get("audio") if isinstance(behaviour, Mapping) else None
    if not isinstance(events, list):
        return []
    out = []
    for index, row in enumerate(events):
        if not isinstance(row, Mapping):
            continue
        out.append({"at_s": round(float(row.get("at_s") or index * 0.25), 3),
                    "frequency_hz": int(row.get("frequency_hz") or 440),
                    "duration_ms": int(row.get("duration_ms") or 120),
                    "gain": max(0.0, min(1.0, float(row.get("gain") or 0.15)))})
    return out


def compile_experience(project: Mapping[str, Any]) -> Dict[str, Any]:
    """H14: structured spec to scene/parts/BOM/IK/simulation/audio plan."""
    from . import experience_runtime

    scene = experience_runtime.compile_scene(project)
    rows = parts(project)
    plan = {"ok": True, "scene": scene, "parts": rows, "bom": bom(rows),
            "explode": explode(rows), "audio": audio_events(project)}
    ik = (project.get("behaviour") or {}).get("ik") if isinstance(
        project.get("behaviour"), Mapping) else None
    if isinstance(ik, Mapping):
        plan["ik"] = two_bone_ik(ik.get("root") or [0, 0, 0],
                                 ik.get("target") or [0, 0, 1],
                                 float(ik.get("upper") or 0.5),
                                 float(ik.get("lower") or 0.5),
                                 bend=float(ik.get("bend") or 1.0))
    simulation = simulate(project)
    if simulation.get("ok") or simulation.get("reason") != "missing_simulation_contract":
        plan["simulation"] = simulation
    return plan
