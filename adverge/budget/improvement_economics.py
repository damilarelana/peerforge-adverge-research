#!/usr/bin/env python3
"""Improvement-economics gate (IEG-1).

An improvement is admitted only when it clears both a quality delta and a
causal delta, at a bounded cost. This is the anti-bloat mechanism that stops
"it might help" changes from compounding into an unmaintainable pipeline. It is
a *promotion* gate: it never blocks a running task, only a proposed change.

The gate is deliberately strict and fail-closed. NaN, infinity, a negative
cost, or a missing measurement is a rejection, not a silent pass.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict


@dataclass(frozen=True)
class EconomicsLimits:
    min_quality_delta: float = 0.02
    min_causal_delta: float = 0.05
    max_cost_units: float = 1_000.0


def _finite(value: Any) -> bool:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(out)


def evaluate(
    quality_delta: Any,
    causal_delta: Any,
    cost_units: Any,
    limits: EconomicsLimits = EconomicsLimits(),
) -> Dict[str, Any]:
    """Return ``{admitted, reasons, score}``; reasons explain every rejection."""
    reasons = []
    if not _finite(quality_delta):
        reasons.append("quality_delta is not a finite number")
    if not _finite(causal_delta):
        reasons.append("causal_delta is not a finite number")
    if not _finite(cost_units):
        reasons.append("cost_units is not a finite number")

    if reasons:
        return {"admitted": False, "reasons": reasons, "score": 0.0}

    q = float(quality_delta)
    c = float(causal_delta)
    cost = float(cost_units)

    if cost < 0:
        reasons.append("cost_units must be >= 0")
    if q < limits.min_quality_delta:
        reasons.append(
            f"quality_delta {q:.6f} < min_quality_delta {limits.min_quality_delta:.6f}"
        )
    if c < limits.min_causal_delta:
        reasons.append(
            f"causal_delta {c:.6f} < min_causal_delta {limits.min_causal_delta:.6f}"
        )
    if cost > limits.max_cost_units:
        reasons.append(
            f"cost_units {cost:.6f} > max_cost_units {limits.max_cost_units:.6f}"
        )

    admitted = not reasons
    score = (q * c) / (1.0 + max(0.0, cost)) if admitted else 0.0
    return {"admitted": admitted, "reasons": reasons, "score": score}


def check_improvement_economics(config: Dict[str, Any]) -> Dict[str, Any]:
    """Doctor entry point: validate threshold ordering, do not run a candidate."""
    if not (config or {}).get("anti_bloat", {}).get("improvement_economics", True):
        return {"status": "skipped", "reason": "improvement_economics disabled"}
    raw = (config or {}).get("anti_bloat", {})
    try:
        q = float(raw.get("quality_delta_min", 0.02))
        c = float(raw.get("causal_delta_min", 0.05))
    except (TypeError, ValueError) as exc:
        return {"status": "fail", "error": str(exc)}
    if not (0.0 <= q <= 1.0 and 0.0 <= c <= 1.0):
        return {"status": "fail", "error": "thresholds must be in [0, 1]"}
    return {"status": "pass", "quality_delta_min": q, "causal_delta_min": c}
