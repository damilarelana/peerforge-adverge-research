#!/usr/bin/env python3
"""Critique-saturation stopping rule (CS-1).

More critique rounds stop paying when the marginal unique-issue rate collapses.
The rule counts *unique* issues per round, not raw objection volume, so an
agent that repeats the same objection cannot keep a loop alive. Two consecutive
sub-threshold rounds are required before stopping, which avoids stopping on a
single noisy round.

Telemetry only: the caller decides whether to stop. This function never mutates
the AC engine or a loop counter.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional, Sequence


def marginal_unique_rate(new_issues: Any, total_issues: Any) -> Optional[float]:
    """``new / total`` in [0, 1], or None when the inputs are not usable."""
    try:
        new = float(new_issues)
        total = float(total_issues)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(new) and math.isfinite(total)):
        return None
    if total <= 0 or new < 0 or new > total:
        return None
    return new / total


def is_saturated(
    rates: Sequence[Optional[float]],
    threshold: float = 0.15,
    consecutive: int = 2,
) -> bool:
    """True iff the last ``consecutive`` usable rates are all below threshold."""
    if consecutive < 1:
        return False
    window = list(rates)[-consecutive:]
    if len(window) < consecutive:
        return False
    for value in window:
        if value is None:
            return False
        try:
            rate = float(value)
        except (TypeError, ValueError):
            return False
        if not math.isfinite(rate) or rate >= threshold:
            return False
    return True


def decision(
    rounds: Sequence[Dict[str, Any]],
    threshold: float = 0.15,
    consecutive: int = 2,
) -> Dict[str, Any]:
    """Build the stop/continue decision from per-round telemetry.

    Each round should provide ``new_issues`` and ``total_issues``. Missing or
    malformed rows are skipped; they never count as saturation evidence.
    """
    rates = []
    for row in rounds or []:
        if not isinstance(row, dict):
            rates.append(None)
            continue
        rates.append(marginal_unique_rate(row.get("new_issues"), row.get("total_issues")))
    stop = is_saturated(rates, threshold, consecutive)
    return {
        "stop": stop,
        "rates": rates,
        "threshold": threshold,
        "consecutive": consecutive,
        "reason": "marginal_unique_rate_below_threshold" if stop else "continue",
    }
