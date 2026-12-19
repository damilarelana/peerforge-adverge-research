"""Critique validator with ASD-STE100 informational measure (PART 272).

Absolute path:
    /opt/peerforge

INV-4614: applies to agent-facing prose only. INV-4615: informational, no gate
reads the score. INV-4616: never raises; failure returns ok=true score 0.0
with error measurement_failed. Stdlib only. No agent names referenced.
"""

from __future__ import annotations

import re


def ste_compliance_score(text: str) -> dict:
    """Measure Simplified Technical English compliance; never blocks."""
    try:
        if not isinstance(text, str) or not text.strip():
            return {"ok": True, "score": 0.0, "error": "measurement_failed"}
        sentences = [s.strip() for s in re.split(r"[.!?]+", text) if s.strip()]
        if not sentences:
            return {"ok": True, "score": 0.0, "error": "measurement_failed"}
        short = sum(1 for s in sentences if len(s.split()) <= 20)
        active = sum(1 for s in sentences if not s.lower().startswith(("it is ", "there is ", "there are ")))
        score = (0.5 * short / len(sentences)) + (0.5 * active / len(sentences))
        return {"ok": True, "score": round(score, 3), "error": ""}
    except Exception:
        return {"ok": True, "score": 0.0, "error": "measurement_failed"}


def validate_critique(critique: str) -> dict:
    """Validate critique shape; explicit result, never raises on content."""
    if not isinstance(critique, str) or not critique.strip():
        return {"ok": False, "error": "empty_critique"}
    score = ste_compliance_score(critique)
    return {"ok": True, "ste": score["score"], "length": len(critique)}
