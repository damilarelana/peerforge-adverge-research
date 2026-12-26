# adverge/animation_benchmark.py
"""Structural animation benchmark (G8 first slice).

This checks what a generated SVG can prove about itself: scene schema, bicycle
and bird groups, SMIL motion elements, embedded labels, loop/camera metadata and
absence of external references. It does not claim semantic/visual correctness;
vision/human review is a separate, recorded status.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Mapping

from .animation import Scene, render_svg, scene_from, validate_scene

SVG_NS = "{http://www.w3.org/2000/svg}"


def structural_check(scene: Scene | Mapping[str, Any], animated: bool = True,
                     svg: str | None = None) -> Dict[str, Any]:
    if not isinstance(scene, Scene):
        check = validate_scene(scene)
        if not check["ok"]:
            return {"ok": False, "errors": check["errors"]}
        scene = scene_from(scene)
    text = svg if svg is not None else render_svg(scene, animated=animated)
    errors: List[str] = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return {"ok": False, "errors": ["malformed_svg"]}
    groups = {node.get("id") for node in root.iter(SVG_NS + "g")}
    for required in ("bicycle", "bird"):
        if required not in groups:
            errors.append("missing_group:" + required)
    labels = ["".join(node.itertext()) for node in root.iter(SVG_NS + "text")]
    if not any(scene.title[:20] in label for label in labels):
        errors.append("missing_title_label")
    if animated:
        transforms = list(root.iter(SVG_NS + "animateTransform"))
        if len(transforms) < 3:
            errors.append("too_few_motion_elements")
        # wheel/crank/legs loops must be indefinite
        if not all((node.get("repeatCount") or "") == "indefinite"
                   for node in transforms):
            errors.append("motion_not_looping")
    if "http://" in text.replace("http://www.w3.org/2000/svg", ""):
        errors.append("external_url")
    return {"ok": not errors, "errors": errors, "labels": labels,
            "groups": sorted(groups), "motion_elements": len(list(root.iter(SVG_NS + "animateTransform")))}


def run_suite() -> Dict[str, Any]:
    scene = {
        "title": "Penguin riding a bicycle",
        "description": "A penguin pedals a bicycle along a snowy path.",
        "duration_seconds": 8, "loop": True, "frame_rate": 30,
        "aspect_ratio": "16:9", "resolution": "1280x720",
        "subjects": [{"id": "penguin", "actions": ["pedal"]},
                     {"id": "bicycle", "actions": ["wheels_rotate"]}],
        "motion_requirements": ["wheels_rotate_with_forward_motion",
                                "legs_coordinate_with_crank_rotation",
                                "character_identity_remains_consistent"],
        "output": {"formats": ["svg", "mp4", "gif"]},
    }
    static = structural_check(scene, animated=False)
    animated = structural_check(scene, animated=True)
    return {"ok": bool(static["ok"] and animated["ok"]),
            "static": static, "animated": animated,
            "semantic_visual_review": "not_run"}


# ── geometry and motion by construction (G2/G3) ───────────────────────────
#
# The handoff's pelican/penguin test asks for coherent bicycle geometry and a
# coordinated loop. "Does it look like a penguin?" needs a human; the *declared*
# geometry and motion do not. The renderer emits named groups, wheels at known
# centres, a crank, a legs path that ends on the pedal and animation elements of
# known duration. This check measures exactly those, so the benchmark has a real
# label without an operator: the construction is the label.

def _numbers(value: Any) -> List[float]:
    """Every number in a path/attribute string, in order.

    Path data is ``M250 270 Q270 300 300 320``: splitting on spaces leaves the
    command letters attached to the first number of each segment, so a plain
    ``float()`` loses the whole path. The regex keeps the numbers and their
    order, which is all a geometry check needs.
    """
    import re

    return [float(token) for token in
            re.findall(r"-?\d+(?:\.\d+)?", str(value or ""))]


def _circle(node) -> Dict[str, float]:
    return {"cx": float(node.get("cx") or 0), "cy": float(node.get("cy") or 0),
            "r": float(node.get("r") or 0)}


def geometry_check(svg: str, *, animated: bool = True,
                   pedal_tolerance: float = 16.0) -> Dict[str, Any]:
    """Geometry and motion the SVG itself declares, checked by construction.

    Returns ``{ok, errors, wheels, crank, pedal_distance, durations, labels}``.
    A scene that does not claim a bicycle (no ``bicycle`` group) is measured for
    what it does declare: labels, motion count, loop and external references.
    """
    try:
        root = ET.fromstring(svg)
    except ET.ParseError:
        return {"ok": False, "errors": ["malformed_svg"]}
    errors: List[str] = []
    ns = SVG_NS
    groups = {node.get("id"): node for node in root.iter(ns + "g")}
    bicycle = groups.get("bicycle")
    wheels: List[Dict[str, float]] = []
    crank: Dict[str, float] = {}
    pedal_distance = None
    durations: List[str] = []
    if bicycle is not None:
        circles = [_circle(node) for node in bicycle.iter(ns + "circle")]
        wheels = sorted([c for c in circles if c["r"] >= 30], key=lambda c: c["cx"])
        small = [c for c in circles if 0 < c["r"] < 30]
        crank = small[0] if small else {}
        if len(wheels) != 2:
            errors.append("wheel_count:%d" % len(wheels))
        else:
            if abs(wheels[0]["r"] - wheels[1]["r"]) > 1.0:
                errors.append("wheel_radius_mismatch")
            if abs(wheels[0]["cy"] - wheels[1]["cy"]) > 1.0:
                errors.append("wheels_not_on_one_baseline")
            if wheels[1]["cx"] - wheels[0]["cx"] <= 0:
                errors.append("wheelbase_not_positive")
        if not crank:
            errors.append("crank_missing")
        elif len(wheels) == 2:
            if not (wheels[0]["cx"] < crank["cx"] < wheels[1]["cx"]):
                errors.append("crank_outside_wheelbase")
            if abs(crank["cy"] - wheels[0]["cy"]) > 1.0:
                errors.append("crank_not_on_wheel_baseline")
        legs = groups.get("legs")
        if legs is not None and crank:
            ends = []
            for path in legs.iter(ns + "path"):
                numbers = _numbers(path.get("d"))
                if len(numbers) >= 2:
                    ends.append((numbers[-2], numbers[-1]))
            if ends:
                pedal_distance = min(((end[0] - crank["cx"]) ** 2 +
                                      (end[1] - crank["cy"]) ** 2) ** 0.5
                                     for end in ends)
                if pedal_distance > pedal_tolerance:
                    errors.append("leg_not_on_pedal:%.1f" % pedal_distance)
            else:
                errors.append("legs_path_missing")
        for node in bicycle.iter():
            if node.tag.rsplit("}", 1)[-1] == "animateTransform":
                durations.append(str(node.get("dur") or ""))
    labels = ["".join(node.itertext()).strip()
              for node in root.iter(ns + "text")]
    if not labels:
        errors.append("no_labels")
    animations = [node for node in root.iter()
                  if node.tag.rsplit("}", 1)[-1] in
                  ("animate", "animateTransform", "animateMotion")]
    if animated:
        if not animations:
            errors.append("no_motion_elements")
        if animations and not all((node.get("repeatCount") or "") == "indefinite"
                                  for node in animations):
            errors.append("motion_not_looping")
        if len(set(durations)) > 1:
            # Wheels and crank turning at different periods is a gear coherence
            # defect, not a style: the legs cannot stay on the pedal.
            errors.append("gear_duration_mismatch")
    for node in root.iter():
        for value in node.attrib.values():
            text = str(value)
            if text.startswith(("http://", "https://")) and "w3.org/2000/svg" not in text:
                errors.append("external_reference")
                break
        if "external_reference" in errors:
            break
    return {"ok": not errors, "errors": errors, "wheels": wheels,
            "crank": crank,
            "pedal_distance": (round(pedal_distance, 2)
                               if pedal_distance is not None else None),
            "durations": sorted(set(durations)), "labels": labels[:8],
            "motion_elements": len(animations)}


def frame_motion(frames: List[Any], *, loop: bool = True,
                 seam_limit: float = 6.0, identity_cv_limit: float = 0.12
                 ) -> Dict[str, Any]:
    """Measure a rendered frame sequence without a human: loop seam + identity.

    ``frames`` are PIL images of one scene. The seam is the mean absolute
    per-channel difference between the first and last frame (a looping cycle
    returns to its start); identity is the coefficient of variation of two
    subject-palette pixel counts across the sequence. A frame that loses or
    recolours the subject changes the identity count; a cycle that does not
    close changes the seam.
    """
    if len(frames) < 2:
        return {"ok": False, "errors": ["too_few_frames"]}
    import numpy as np

    errors: List[str] = []
    first = np.asarray(frames[0].convert("RGB"), dtype=float)
    last = np.asarray(frames[-1].convert("RGB"), dtype=float)
    seam = float(np.abs(first - last).mean()) if loop else None
    if loop and seam is not None and seam > seam_limit:
        errors.append("loop_seam:%.2f" % seam)
    palette = {"dark": (29, 38, 48), "orange": (255, 138, 61)}
    counts = {name: [] for name in palette}
    for image in frames:
        array = np.asarray(image.convert("RGB"), dtype=int)
        for name, (r, g, b) in palette.items():
            near = (np.abs(array[:, :, 0] - r) < 24) & \
                   (np.abs(array[:, :, 1] - g) < 24) & \
                   (np.abs(array[:, :, 2] - b) < 24)
            counts[name].append(int(near.sum()))
    identity = {}
    for name, values in counts.items():
        mean = sum(values) / len(values) if values else 0
        if mean <= 0:
            identity[name] = {"mean": mean, "cv": None}
            errors.append("subject_palette_absent:" + name)
            continue
        var = sum((value - mean) ** 2 for value in values) / len(values)
        cv = (var ** 0.5) / mean
        identity[name] = {"mean": round(mean, 1), "cv": round(cv, 4)}
        if cv > identity_cv_limit:
            errors.append("identity_instability:%s:%.3f" % (name, cv))
    return {"ok": not errors, "errors": errors, "frames": len(frames),
            "loop_seam": (round(seam, 3) if seam is not None else None),
            "identity": identity}
