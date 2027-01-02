# adverge/media_prompts.py
"""Deterministic media-prompt forge (B5 first half).

Turns a scene/context into a provider-neutral prompt specification and applies
AC-style checks *before* a provider is called. It does not call a model; the
existing AC engine can consume the critique/revise result, and a prompt snapshot
is reproducible by hash.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Mapping, Optional

KINDS = ("image", "video", "animation", "chart", "workbook", "html")
_REQUIRED = ("kind", "subject", "output", "negative", "safety")
_DEFAULT_NEGATIVE = [
    "no fabricated citations", "no unreadable text", "no logos/watermarks",
    "no extra limbs or merged geometry", "no unrequested style transfer",
]


@dataclass
class PromptSpec:
    kind: str
    subject: str
    style: str = "clean technical illustration"
    motion: List[str] = field(default_factory=list)
    output: Dict[str, Any] = field(default_factory=lambda: {
        "formats": ["png"], "aspect_ratio": "16:9", "duration_seconds": 0,
        "resolution": "1280x720", "fps": 0})
    negative: List[str] = field(default_factory=lambda: list(_DEFAULT_NEGATIVE))
    safety: List[str] = field(default_factory=lambda: [
        "no real-person likeness without consent", "no private data"])
    labels: List[str] = field(default_factory=list)
    source: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def build(kind: str, subject: str, *, style: Optional[str] = None,
          motion: Optional[List[str]] = None, labels: Optional[List[str]] = None,
          output: Optional[Mapping[str, Any]] = None,
          source: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    if kind not in KINDS:
        raise ValueError("unknown media kind: " + str(kind))
    spec = PromptSpec(
        kind=kind, subject=str(subject or "").strip(),
        style=str(style or "clean technical illustration"),
        motion=list(motion or []), labels=list(labels or []),
        output={**PromptSpec(kind=kind, subject="").output, **dict(output or {})},
        source=dict(source or {}))
    return spec.as_dict()


def validate(spec: Mapping[str, Any]) -> Dict[str, Any]:
    errors: List[str] = []
    if not isinstance(spec, Mapping):
        return {"ok": False, "errors": ["prompt is not an object"]}
    for key in _REQUIRED:
        value = spec.get(key)
        if value in (None, "", [], {}):
            errors.append(key + " is required")
    if spec.get("kind") not in KINDS:
        errors.append("kind is not a known media kind")
    if spec.get("kind") in ("animation", "video") and not spec.get("motion"):
        errors.append("animation/video needs motion requirements")
    return {"ok": not errors, "errors": errors}


def critique(spec: Mapping[str, Any]) -> Dict[str, Any]:
    """AC-style pre-provider review; deterministic and explainable."""
    check = validate(spec)
    issues: List[str] = list(check["errors"])
    text = json.dumps(spec, sort_keys=True).lower()
    if "citation" not in text:
        issues.append("negative constraints should forbid fabricated citations")
    if spec.get("kind") in ("image", "animation", "video") and not spec.get("labels"):
        issues.append("add embedded labels/caption intent")
    if "consent" not in " ".join(spec.get("safety") or []).lower():
        issues.append("add consent/safety constraint")
    return {"ok": not issues, "issues": issues,
            "snapshot": snapshot(spec)}


def revise(spec: Mapping[str, Any], issues: List[str]) -> Dict[str, Any]:
    out = dict(spec)
    negative = list(out.get("negative") or [])
    if any("citation" in issue for issue in issues) and not any(
            "citation" in item.lower() for item in negative):
        negative.append("no fabricated citations")
    if any("labels" in issue for issue in issues) and not out.get("labels"):
        out["labels"] = [str(out.get("subject") or "figure")]
    if any("safety" in issue or "consent" in issue for issue in issues):
        safety = list(out.get("safety") or [])
        if not any("consent" in item.lower() for item in safety):
            safety.append("no real-person likeness without consent")
        out["safety"] = safety
    out["negative"] = negative
    return out


def ac_review(spec: Mapping[str, Any]) -> Dict[str, Any]:
    """The self-contained AC-style contract for a media prompt.

    A model panel is deliberately not invoked: this is the deterministic
    critique/revise option. It reports its issues, the revised spec and both
    snapshots. It is advisory and never authorizes a provider call.
    """
    first = critique(spec)
    revised = revise(spec, first["issues"])
    after = critique(revised)
    return {
        "advisory": True,
        "authoritative": False,
        "model": "",
        "issues": list(first["issues"]),
        "remaining_issues": list(after["issues"]),
        "clean": bool(after["ok"]),
        "revised": revised,
        "before_sha256": snapshot(spec),
        "after_sha256": snapshot(revised),
    }


def snapshot(spec: Mapping[str, Any]) -> str:
    raw = json.dumps(spec, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def prompt_text(spec: Mapping[str, Any]) -> str:
    """One provider-neutral prompt string; labels remain separate and embedded."""
    lines = ["%s: %s" % (spec.get("kind"), spec.get("subject")),
             "Style: " + str(spec.get("style") or "")]
    if spec.get("motion"):
        lines.append("Motion: " + "; ".join(map(str, spec["motion"])))
    if spec.get("labels"):
        lines.append("Labels: " + "; ".join(map(str, spec["labels"])))
    lines.append("Output: " + json.dumps(spec.get("output") or {}, sort_keys=True))
    lines.append("Avoid: " + "; ".join(map(str, spec.get("negative") or [])))
    return "\n".join(lines)
