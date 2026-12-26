"""Deterministic task-kind preflight for the domain gate.

The domain gate runs after the pipeline has spent its agents. A prompt that is
not what this product makes ("say hello" in a product whose gate requires a
domain artifact) therefore burns a whole run only to be rejected. This module is
the cheap, LLM-free check the gate consults first.

It reads the *declared* keyword sets from the repo's ``adverge/config.json``
(``task_kind`` section); it never calls a model, so the same prompt always
yields the same answer. The default is **advisory**: the run proceeds and the
gate result records the mismatch. Only a config that sets
``task_kind_preflight: "refuse"`` refuses up front, so no existing accepted run
breaks.

Record shape::

    classify(task_description, config) ->
        {"kind": "<domain>" | "out_of_domain" | "unknown",
         "confidence": "high" | "medium" | "low",
         "matched": ["keyword", ...],
         "domain": "<product domain>"}

    preflight(task_description, config) -> {
        "task_kind": {...}, "task_kind_mismatch": bool,
        "task_kind_reason": str, "task_kind_refuse": bool,
    }
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping

UNKNOWN = "unknown"
OUT_OF_DOMAIN = "out_of_domain"
DEFAULT_PREFLIGHT = "advisory"
REFUSE = "refuse"

__all__ = [
    "UNKNOWN", "OUT_OF_DOMAIN", "DEFAULT_PREFLIGHT", "REFUSE",
    "classify", "preflight",
]


def _section(config: Any) -> Mapping[str, Any]:
    if not isinstance(config, Mapping):
        return {}
    value = config.get("task_kind")
    return value if isinstance(value, Mapping) else {}


def _keywords(section: Mapping[str, Any], key: str) -> List[str]:
    raw = section.get(key)
    if isinstance(raw, str):
        raw = [part.strip() for part in raw.split(",")]
    if not isinstance(raw, (list, tuple)):
        return []
    out: List[str] = []
    for item in raw:
        text = str(item or "").strip().lower()
        if text and text not in out:
            out.append(text)
    return out


def _matches(text: str, keywords: List[str]) -> List[str]:
    """Whole-word/phrase matches, so "ml" never matches inside "html"."""
    found: List[str] = []
    for keyword in keywords:
        pattern = r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])"
        if re.search(pattern, text):
            found.append(keyword)
    return found


def _policy(config: Any, section: Mapping[str, Any]) -> str:
    """The preflight mode: ``task_kind.preflight`` or top-level ``task_kind_preflight``.

    The top-level spelling wins when both are present, because it is the most
    explicit statement of the operator's intent.
    """
    value = None
    if isinstance(config, Mapping):
        value = config.get("task_kind_preflight")
    if not value:
        value = section.get("preflight")
    text = str(value or DEFAULT_PREFLIGHT).strip().lower()
    return text or DEFAULT_PREFLIGHT


def classify(task_description: Any, config: Any = None) -> Dict[str, Any]:
    """Classify a task against the declared keyword sets. Pure and total."""
    section = _section(config)
    domain = str(section.get("domain") or UNKNOWN).strip() or UNKNOWN
    text = str(task_description or "").lower()
    in_domain = _matches(text, _keywords(section, "in_domain_keywords"))
    out_of_domain = _matches(text, _keywords(section, "out_of_domain_keywords"))
    matched = in_domain + [word for word in out_of_domain if word not in in_domain]

    in_score, out_score = len(in_domain), len(out_of_domain)
    if in_score > out_score:
        kind, margin = domain, in_score - out_score
    elif out_score > in_score:
        kind, margin = OUT_OF_DOMAIN, out_score - in_score
    else:
        # A tie with matches is treated as out-of-domain (the conservative read);
        # no evidence at all is honestly "unknown".
        kind, margin = (OUT_OF_DOMAIN if in_score else UNKNOWN), 0
    if margin >= 2:
        confidence = "high"
    elif margin == 1:
        confidence = "medium"
    else:
        confidence = "low"
    return {"kind": kind, "confidence": confidence, "matched": matched,
            "domain": domain}


def preflight(task_description: Any, config: Any = None) -> Dict[str, Any]:
    """The advisory a gate can record, plus whether a strict config refuses."""
    section = _section(config)
    result = classify(task_description, config)
    domain = result["domain"]
    # Nothing declared -> nothing to judge; a gate must not invent a mismatch.
    mismatch = bool(domain != UNKNOWN and result["kind"] != domain)
    reason = ""
    if mismatch:
        reason = (
            "task_kind %r does not match the %s domain (matched: %s)"
            % (result["kind"], domain,
               ", ".join(result["matched"]) or "no declared keyword"))
    # The route record (domain, intent, applicable sources, stage set) is
    # computed here because this is the one deterministic pre-run point every
    # caller already reaches. It is evidence, never a gate: a route fault must
    # not refuse a run a config would have accepted.
    route: Dict[str, Any] = {}
    try:
        from . import route_plan
        route = route_plan.plan(task_description, config)
    except Exception:  # noqa: BLE001 - a route is a record, not a verdict
        route = {}
    return {
        "task_kind": result,
        "task_kind_mismatch": mismatch,
        "task_kind_reason": reason,
        "task_kind_refuse": bool(mismatch and _policy(config, section) == REFUSE),
        "route": route,
    }


def record(result: Dict[str, Any], advisory: Dict[str, Any]) -> Dict[str, Any]:
    """Merge the advisory fields into a gate/run result without changing its shape."""
    if not isinstance(result, dict):
        return result
    result.setdefault("task_kind", advisory.get("task_kind") or {})
    result.setdefault("task_kind_mismatch", bool(advisory.get("task_kind_mismatch")))
    if advisory.get("route"):
        # `task_route` is the applicability record. `route` is already the
        # provider receipt in the study console; one key cannot carry both.
        result.setdefault("task_route", advisory["route"])
    if advisory.get("task_kind_mismatch"):
        result.setdefault("task_kind_reason", advisory.get("task_kind_reason") or "")
    return result
