# adverge/animation.py
"""Programmatic animation scene contract and SVG generators (G1-G3).

The first animation path is deterministic SVG, not a video provider. This module
validates an animation scene and renders a cartoon bird-on-a-bicycle scene,
static or animated with SMIL transforms. It is a real, editable source artifact;
it is not a claim that the rendered geometry matches a photorealistic request.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Sequence

WIDTH, HEIGHT = 640, 420
REQUIRED = ("title", "description", "duration_seconds", "loop", "frame_rate",
            "aspect_ratio", "resolution", "subjects", "motion_requirements",
            "output")
_MOTION = ("feet_remain_aligned_with_pedals", "legs_coordinate_with_crank_rotation",
           "wheels_rotate_with_forward_motion",
           "character_identity_remains_consistent",
           "bicycle_geometry_remains_stable")


def _esc(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


@dataclass
class Scene:
    title: str
    description: str
    duration_seconds: float = 8
    loop: bool = True
    frame_rate: int = 30
    aspect_ratio: str = "16:9"
    resolution: str = "1280x720"
    subjects: List[Dict[str, Any]] = field(default_factory=list)
    motion_requirements: List[str] = field(default_factory=list)
    formats: List[str] = field(default_factory=lambda: ["svg", "mp4", "gif"])


def validate_scene(row: Mapping[str, Any]) -> Dict[str, Any]:
    """Return {ok, errors}; missing subjects/motion/output is refused."""
    errors: List[str] = []
    if not isinstance(row, Mapping):
        return {"ok": False, "errors": ["scene is not an object"]}
    for key in REQUIRED:
        if key not in row:
            errors.append(key + " is required")
    subjects = row.get("subjects")
    if not isinstance(subjects, list) or not subjects:
        errors.append("subjects must be a non-empty list")
    else:
        for index, subject in enumerate(subjects):
            if not isinstance(subject, Mapping) or not subject.get("id") or not subject.get("actions"):
                errors.append("subjects[%d] needs id and actions" % index)
    motion = row.get("motion_requirements")
    if not isinstance(motion, list) or not motion:
        errors.append("motion_requirements must be non-empty")
    output = row.get("output")
    if not isinstance(output, Mapping) or not output.get("formats"):
        errors.append("output.formats is required")
    try:
        if float(row.get("duration_seconds") or 0) <= 0:
            errors.append("duration_seconds must be positive")
        if int(row.get("frame_rate") or 0) <= 0:
            errors.append("frame_rate must be positive")
    except (TypeError, ValueError):
        errors.append("duration/frame_rate must be numeric")
    return {"ok": not errors, "errors": errors}


def scene_from(row: Mapping[str, Any]) -> Scene:
    check = validate_scene(row)
    if not check["ok"]:
        raise ValueError("invalid animation scene: " + "; ".join(check["errors"]))
    output = row.get("output") or {}
    return Scene(
        title=str(row.get("title") or ""),
        description=str(row.get("description") or ""),
        duration_seconds=float(row.get("duration_seconds") or 8),
        loop=bool(row.get("loop", True)),
        frame_rate=int(row.get("frame_rate") or 30),
        aspect_ratio=str(row.get("aspect_ratio") or "16:9"),
        resolution=str(row.get("resolution") or "1280x720"),
        subjects=list(row.get("subjects") or []),
        motion_requirements=list(row.get("motion_requirements") or []),
        formats=list(output.get("formats") or ["svg"]),
    )


def _bird() -> str:
    return (
        '<g id="bird" aria-label="penguin">'
        '<ellipse cx="250" cy="205" rx="78" ry="98" fill="#1d2630"/>'
        '<ellipse cx="250" cy="225" rx="46" ry="64" fill="#f4efe6"/>'
        '<circle cx="250" cy="122" r="40" fill="#1d2630"/>'
        '<circle cx="264" cy="116" r="4" fill="#101419"/>'
        '<path d="M286 128 L320 140 L286 150 Z" fill="#ff8a3d"/>'
        '<path d="M190 205 Q160 230 190 255" stroke="#1d2630" stroke-width="12" fill="none"/>'
        '</g>'
    )


def _bicycle(animated: bool) -> str:
    rot = ('<animateTransform attributeName="transform" type="rotate" '
           'from="0 155 320" to="360 155 320" dur="2s" repeatCount="indefinite"/>')
    rot2 = ('<animateTransform attributeName="transform" type="rotate" '
            'from="0 440 320" to="360 440 320" dur="2s" repeatCount="indefinite"/>')
    crank = ('<animateTransform attributeName="transform" type="rotate" '
             'from="0 300 320" to="360 300 320" dur="2s" repeatCount="indefinite"/>')
    return (
        '<g id="bicycle" aria-label="bicycle">'
        '<circle cx="155" cy="320" r="54" fill="none" stroke="#2c3540" stroke-width="8">%s</circle>'
        '<circle cx="440" cy="320" r="54" fill="none" stroke="#2c3540" stroke-width="8">%s</circle>'
        '<path d="M155 320 L260 235 L390 235 L440 320 M260 235 L300 320 L390 235" '
        'stroke="#34d399" stroke-width="8" fill="none"/>'
        '<path d="M390 235 L420 200" stroke="#98a2ad" stroke-width="8"/>'
        '<path d="M300 320 L330 200" stroke="#98a2ad" stroke-width="6"/>'
        '<path d="M235 225 L285 225" stroke="#3aa9ff" stroke-width="9"/>'
        '<circle cx="300" cy="320" r="16" fill="#101419" stroke="#f5b53d" stroke-width="4">%s</circle>'
        '</g>' % (rot if animated else "", rot2 if animated else "",
                  crank if animated else "")
    )


def _legs(animated: bool) -> str:
    move = ('<animateTransform attributeName="transform" type="rotate" '
            'values="-10 300 250; 10 300 250; -10 300 250" dur="1s" '
            'repeatCount="indefinite"/>') if animated else ""
    return (
        '<g id="legs" aria-label="legs">'
        '<path d="M250 270 Q270 300 300 320" stroke="#ff8a3d" stroke-width="10" fill="none"/>'
        '<path d="M270 270 Q300 300 320 310" stroke="#ff8a3d" stroke-width="10" fill="none"/>'
        '%s</g>' % move
    )


def render_svg(scene: Scene | Mapping[str, Any], animated: bool = False) -> str:
    if not isinstance(scene, Scene):
        scene = scene_from(scene)
    title = _esc(scene.title)
    subtitle = _esc(scene.description)
    motion = "".join('<text x="24" y="%d" fill="#98a2ad" font-family="system-ui" font-size="9">%s</text>'
                     % (390 + index * 12, _esc(item)) for index, item in enumerate(scene.motion_requirements[:3]))
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d" role="img" aria-labelledby="t d">'
        '<title id="t">%s</title><desc id="d">%s</desc>'
        '<rect width="100%%" height="100%%" fill="#eaf4fb"/>'
        '<circle cx="560" cy="70" r="40" fill="#ffd166"/>'
        '<rect x="0" y="350" width="%d" height="70" fill="#a7d08c"/>'
        '%s%s%s'
        '<text x="24" y="30" fill="#101419" font-family="system-ui" font-size="14" font-weight="600">%s</text>'
        '<text x="24" y="48" fill="#2c3540" font-family="system-ui" font-size="10">%s</text>'
        '%s'
        '<text x="24" y="%d" fill="#2c3540" font-family="system-ui" font-size="9">'
        'Programmatic SVG animation · %s · %d FPS · %s</text>'
        '</svg>' % (WIDTH, HEIGHT, WIDTH, HEIGHT, title, subtitle, WIDTH,
                   _bicycle(animated), _bird(), _legs(animated), title, subtitle,
                   motion, HEIGHT - 10, _esc(scene.resolution), scene.frame_rate,
                   "loop" if scene.loop else "once"))
