# adverge/animation_checkpoints.py
"""Ordered checkpoints for an animation, with the cheapest repair named (G7).

The handoff asks the animation path to reuse the AC engine at every stage —
intent, scene plan, source/prompt review, execution, visual inspection, motion
inspection, repair/final review — and to *not* regenerate a whole video when a
source geometry correction suffices. The pieces already exist and are shipped:
`animation.validate_scene` (the contract), `media_prompts.critique` (the
pre-provider review), `media_qa.inspect_file` (structural file QA) and the
advisory frame review (Part 455). Nothing composed them, so a caller had to know
which validator to run in which order and what a failure meant for repair.

This module is that composition and nothing more: it runs the checkpoints in
order, records each verdict, and names the cheapest stage to re-run. It is
deterministic, calls no model, starts no provider and authorises nothing. An
advisory visual review may be attached; it is recorded beside the structural
verdict and can never turn a failure into a pass (the same rule as Part 452).

    from adverge.animation_checkpoints import review
    report = review(scene, source=svg_text, rendered="out.mp4", mime="video/mp4")
    report["ok"]            # required checkpoints only
    report["repair"]        # {"checkpoint": "motion", "stage": "source", ...}
"""
from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional, Sequence

from . import animation, media_prompts
from .retrieval import media_qa

#: The order is the pipeline, and a repair re-enters at the first failed stage.
ORDER = ("intent", "scene", "prompt", "execution", "motion", "visual", "final")

#: Which re-run a failure asks for. "source" is an edit to the SVG/JS source, not
#: a new render; "render" re-runs the renderer over unchanged source; "prompt"
#: revises the provider-neutral spec; "scene" fixes the declared scene.
_REPAIR = {
    "intent": "intent",
    "scene": "scene",
    "prompt": "prompt",
    "execution": "source",
    "motion": "source",
    "visual": "render",
}

#: A visual failure that is really a source problem: the file decodes, but the
#: labels are missing or it points at the network. Re-rendering would reproduce
#: the same defect, so the repair is the source.
_SOURCE_VISUAL_REASONS = ("no_embedded_labels", "external_url", "not_an_svg_root")

_STATUS = {"pass": "pass", "fail": "fail", "unavailable": "unavailable"}


def _row(ok: Optional[bool], findings: Sequence[str],
         repair: str = "") -> Dict[str, Any]:
    status = "pass" if ok is True else ("fail" if ok is False else "unavailable")
    return {"ok": ok, "status": status, "findings": list(findings),
            "repair": "" if status == "pass" else repair}


def snapshot(scene: Mapping[str, Any]) -> str:
    raw = json.dumps(dict(scene or {}), sort_keys=True,
                     separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _intent(scene: Mapping[str, Any]) -> Dict[str, Any]:
    findings: list[str] = []
    title = str(scene.get("title") or "").strip()
    description = str(scene.get("description") or "").strip()
    if not title:
        findings.append("intent.title_missing")
    if len(description) < 20:
        findings.append("intent.description_too_short")
    subjects = scene.get("subjects") or []
    if isinstance(subjects, list) and subjects:
        named = " ".join(description.lower().split())
        ids = [str((row or {}).get("id") or "").lower() for row in subjects
               if isinstance(row, Mapping)]
        if ids and not any(identifier and identifier in named for identifier in ids):
            findings.append("intent.description_names_no_subject")
    output = scene.get("output") if isinstance(scene.get("output"), Mapping) else {}
    if not (output or {}).get("formats"):
        findings.append("intent.output_formats_missing")
    if not isinstance(scene.get("loop"), bool):
        findings.append("intent.loop_not_declared")
    return _row(not findings, findings, _REPAIR["intent"])


def _scene(scene: Mapping[str, Any]) -> Dict[str, Any]:
    check = animation.validate_scene(scene)
    return _row(bool(check.get("ok")), check.get("errors") or [],
                _REPAIR["scene"])


def _prompt(scene: Mapping[str, Any],
            prompt_spec: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    if prompt_spec is not None:
        verdict = media_prompts.critique(prompt_spec)
        return _row(bool(verdict.get("ok")), verdict.get("issues") or [],
                    _REPAIR["prompt"])
    try:
        spec = media_prompts.build(
            "animation", str(scene.get("title") or "animation"),
            motion=[str(item) for item in (scene.get("motion_requirements") or [])],
            labels=[str(scene.get("title") or "figure")],
            output=dict(scene.get("output") or {}))
    except (TypeError, ValueError) as exc:
        return _row(False, ["prompt.build:" + str(exc)], _REPAIR["prompt"])
    verdict = media_prompts.critique(spec)
    return _row(bool(verdict.get("ok")), verdict.get("issues") or [],
                _REPAIR["prompt"])


def _parse_svg(source: str | Path | None) -> tuple[Optional[ET.Element], list[str]]:
    if source is None:
        return None, []
    looks_like_path = (isinstance(source, Path)
                       or (isinstance(source, str)
                           and "<" not in source
                           and "\n" not in source
                           and Path(source).is_file()))
    if looks_like_path:
        try:
            text = Path(source).read_text(encoding="utf-8")
        except OSError as exc:
            return None, ["execution.source_unreadable:" + type(exc).__name__]
    else:
        text = str(source)
    if not text.strip():
        return None, ["execution.source_empty"]
    try:
        return ET.fromstring(text), []
    except ET.ParseError:
        return None, ["execution.svg_malformed"]


def _execution(scene: Mapping[str, Any], source: Any) -> Dict[str, Any]:
    root, problems = _parse_svg(source)
    if root is None:
        if source is None:
            return _row(None, [], _REPAIR["execution"])
        return _row(False, problems or ["execution.no_source"], _REPAIR["execution"])
    findings: list[str] = []
    if not root.tag.lower().endswith("svg"):
        findings.append("execution.not_an_svg_root")
    labels = ["".join(node.itertext()).strip()
              for node in root.iter("{http://www.w3.org/2000/svg}text")]
    title = str(scene.get("title") or "")[:12]
    if title and not any(title in label for label in labels):
        findings.append("execution.title_label_missing")
    for node in root.iter():
        for key, value in node.attrib.items():
            text = str(value)
            if text.startswith(("http://", "https://")) and "w3.org/2000/svg" not in text:
                findings.append("execution.external_reference")
                break
        if "execution.external_reference" in findings:
            break
    return _row(not findings, findings, _REPAIR["execution"])


def _motion(scene: Mapping[str, Any], source: Any) -> Dict[str, Any]:
    root, problems = _parse_svg(source)
    if root is None:
        if source is None:
            return _row(None, [], _REPAIR["motion"])
        return _row(False, problems or ["motion.no_source"], _REPAIR["motion"])
    animations = [node for node in root.iter()
                  if node.tag.rsplit("}", 1)[-1] in
                  ("animate", "animateTransform", "animateMotion")]
    findings: list[str] = []
    if not animations:
        findings.append("motion.no_animation_elements")
    if bool(scene.get("loop")):
        if animations and not all((node.get("repeatCount") or "") == "indefinite"
                                  for node in animations):
            findings.append("motion.loop_not_indefinite")
    # One animation element per subject that declares actions is the structural
    # floor: a scene with two moving subjects and one transform is a source gap.
    # Which element animates which subject, and whether the result looks right, is
    # a visual question the advisory review records separately.
    moving = [row for row in (scene.get("subjects") or [])
              if isinstance(row, Mapping) and row.get("actions")]
    if moving and len(animations) < len(moving):
        findings.append("motion.too_few_animation_elements")
    return _row(not findings, findings, _REPAIR["motion"])


def _visual(rendered: Any, mime: str,
            advisory: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    if rendered in (None, ""):
        return _row(None, [], _REPAIR["visual"])
    path = Path(str(rendered))
    verdict = media_qa.inspect_file(path, mime=mime)
    findings = [] if verdict.get("ok") else [str(verdict.get("reason") or "visual.failed")]
    row = _row(bool(verdict.get("ok")), findings, _REPAIR["visual"])
    reason = str(verdict.get("reason") or "")
    if reason in _SOURCE_VISUAL_REASONS or reason.startswith("svg_parse"):
        row["repair"] = "source"
    row["structural"] = verdict
    if advisory:
        # Advisory is recorded, never authoritative: a model cannot turn this
        # checkpoint into a pass (Part 452), and it is never a repair trigger.
        row["advisory"] = {
            "ok": advisory.get("ok"),
            "status": str(advisory.get("status") or "recorded"),
            "model": str(advisory.get("model") or ""),
            "authoritative": False,
        }
    return row


def review(scene: Mapping[str, Any], *, source: Any = None,
           rendered: Any = None, mime: str = "",
           prompt_spec: Optional[Mapping[str, Any]] = None,
           advisory: Optional[Mapping[str, Any]] = None,
           require: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """Run the ordered checkpoints over a scene and whatever artifacts exist.

    ``require`` names the checkpoints whose availability is mandatory; it defaults
    to intent, scene and prompt. A required checkpoint that has nothing to inspect
    is ``unavailable`` and fails the review with that reason — it is never a
    silent pass. Checkpoints outside ``require`` may be ``unavailable`` without
    failing, which is how a plan-stage review differs from a final review.
    """
    raw_scene = scene
    scene = dict(scene) if isinstance(scene, Mapping) else {}
    required = set(require or ("intent", "scene", "prompt"))
    rows: Dict[str, Dict[str, Any]] = {
        "intent": _intent(scene),
        "scene": _scene(raw_scene),
        "prompt": _prompt(scene, prompt_spec),
        "execution": _execution(scene, source),
        "motion": _motion(scene, source),
        "visual": _visual(rendered, mime, advisory),
    }
    required.add("final")
    # A requirement that names no checkpoint is a typo, not a pass: it fails the
    # review by name instead of being silently ignored.
    unknown = sorted(name for name in required if name not in rows and name != "final")
    failures = [name for name, row in rows.items()
                if row["status"] == "fail"
                or (row["status"] == "unavailable" and name in required)]
    first = failures[0] if failures else ""
    repair = {"checkpoint": first, "stage": rows[first]["repair"] if first else "",
              "findings": rows[first]["findings"] if first else []}
    findings = [name + ":" + str(rows[name]["status"]) for name in failures]
    findings += ["unknown_required:" + name for name in unknown]
    final_ok = not findings
    rows["final"] = {
        "ok": final_ok,
        "status": _STATUS["pass"] if final_ok else _STATUS["fail"],
        "findings": findings,
        "repair": repair["stage"] if failures else "",
    }
    return {
        "ok": final_ok,
        "advisory": bool(advisory),
        "authorized_action": False,
        "order": list(ORDER),
        "required": sorted(required),
        "checkpoints": rows,
        "repair": repair,
        "snapshot": snapshot(scene),
    }
