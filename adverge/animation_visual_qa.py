# adverge/animation_visual_qa.py
"""Optional perceptual QA for rendered animation frames (G8).

Text/structural checks cannot answer "is the bicycle visibly there?"; this uses
the advisory typed-decision backend on rendered frames. It is opt-in, never
deletes/rewrites a frame, and an unavailable/abstaining model is reported, not
silently treated as a pass.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence

from .decision.artifact_qa import review_artifact
from .decision.contract import TypedDecisionBackend
from .decision.policy import DecisionCache


def review_frames(backend: TypedDecisionBackend, frames: Sequence[Path | str],
                  subject: str = "the requested subject", *,
                  min_confidence: float = 0.75,
                  cache: DecisionCache | None = None) -> Dict[str, Any]:
    paths = [Path(frame) for frame in frames]
    if not paths:
        return {"ok": False, "status": "unavailable", "reason": "no_frames",
                "frames": [], "advisory": True}
    rows: List[Dict[str, Any]] = []
    for path in paths:
        review = review_artifact(backend, path, subject,
                                 min_confidence=min_confidence, cache=cache)
        rows.append({"frame": str(path), "review": review})
    reviews = [row["review"] for row in rows]
    if not all(review.get("ok") for review in reviews):
        return {"ok": False, "status": "unavailable",
                "reason": "backend_or_image_unavailable", "frames": rows,
                "advisory": True}
    decisions = []
    for review in reviews:
        for result in review.get("results") or []:
            decisions.append({"question": result.get("question"),
                              "status": result.get("status"),
                              "answer": result.get("answer"),
                              "confidence": result.get("confidence"),
                              "advisory": True})
    abstained = [d for d in decisions if d["status"] == "abstain"]
    # A generic VLM readout can contradict itself (e.g. "present/intact = yes"
    # while the action is "regenerate"). That is evidence for review, not a pass.
    quality = [str(d.get("answer") or "").lower() for d in decisions
               if "present" in str(d.get("question") or "").lower()
               or "intact" in str(d.get("question") or "").lower()
               or "readable" in str(d.get("question") or "").lower()]
    action = next((str(d.get("answer") or "").lower() for d in decisions
                   if "happen next" in str(d.get("question") or "").lower()), "")
    inconsistent = False
    if action == "accept" and any(value != "yes" for value in quality):
        inconsistent = True
    if action == "regenerate" and quality and all(value == "yes" for value in quality):
        inconsistent = True
    status = "inconsistent" if inconsistent else (
        "reviewed_with_abstain" if abstained else "reviewed")
    return {"ok": True, "status": status,
            "inconsistent": inconsistent,
            "frames_reviewed": len(rows), "decisions": decisions,
            "abstained": len(abstained), "advisory": True,
            "authorized_action": False,
            "caveat": "advisory perceptual review; not a visual-quality guarantee"}
