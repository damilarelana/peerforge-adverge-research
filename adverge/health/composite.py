#!/usr/bin/env python3
"""One health number and one categorical state for the operator (PART 317 §317.5).

The score exists so "how bad is it" has a single answer on a status strip; the
category exists so the answer is legible without arithmetic. Both are derived
from four things the system actually knows, and nothing is imputed:

    0.40  alive ratio            present / configured-in-workflow
    0.25  harness-axis ratio      cells whose executable probe passed
    0.20  llm-axis ratio          cells whose LLM circuit is not open
    0.15  margin over the floor  min(1, (alive - floor) / floor), 0 below floor

Weights are fixed constants, not configuration: a health score that can be
re-weighted is a score two operators cannot compare. `measured_at` and the
component map ship with every value so a stale number can be recognised as stale
rather than read as fresh.

States: `nominal` (score >= 0.75 and alive >= floor), `degraded` (some loss but a
workable pool), `critical` (exactly one survivor, or score < 0.35), `halted`
(no survivor). `halted` is the only state in which nothing can be generated.
"""

from __future__ import annotations

import time
from typing import Dict, Iterable, Mapping, Sequence

STATE_NOMINAL = "nominal"
STATE_DEGRADED = "degraded"
STATE_CRITICAL = "critical"
STATE_HALTED = "halted"

WEIGHTS = {"alive": 0.40, "harness": 0.25, "llm": 0.20, "margin": 0.15}


def _ratio(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 1.0
    return max(0.0, min(1.0, float(numerator) / float(denominator)))


def state_for(score: float, alive: int, floor: int) -> str:
    """Categorical state. Total over every (score, alive, floor) triple."""
    if alive <= 0:
        return STATE_HALTED
    if alive == 1 or score < 0.35:
        return STATE_CRITICAL
    if score < 0.75 or alive < max(1, floor):
        return STATE_DEGRADED
    return STATE_NOMINAL


def compute_health(*,
                   configured: int,
                   alive: int,
                   harness_ok: int,
                   llm_ok: int,
                   floor: int = 2,
                   measured_at: float | None = None,
                   stale_after_seconds: float = 15.0,
                   now: float | None = None) -> Dict[str, object]:
    """Compute the composite.

    `configured` is the number of cells the active workflow expects, not the
    roster size: a deliberately disabled harness must not depress health, and a
    harness that was never assigned was never expected.
    """
    configured = max(0, int(configured))
    alive = max(0, min(int(alive), configured))
    harness_ok = max(0, min(int(harness_ok), configured))
    llm_ok = max(0, min(int(llm_ok), configured))
    floor = max(1, int(floor))

    components = {
        "alive": _ratio(alive, configured),
        "harness": _ratio(harness_ok, configured),
        "llm": _ratio(llm_ok, configured),
        "margin": _ratio(alive - floor, floor) if alive >= floor else 0.0,
    }
    score = round(sum(components[k] * WEIGHTS[k] for k in WEIGHTS), 4)
    stamp = time.time() if measured_at is None else float(measured_at)
    reference = time.time() if now is None else float(now)
    age = max(0.0, reference - stamp)
    return {
        "score": score,
        "state": state_for(score, alive, floor),
        "components": components,
        "weights": dict(WEIGHTS),
        "counts": {"configured": configured, "alive": alive,
                   "harness_ok": harness_ok, "llm_ok": llm_ok,
                   "floor": floor},
        "measured_at": stamp,
        "age_seconds": round(age, 3),
        "stale": bool(age > float(stale_after_seconds)),
        "stale_after_seconds": float(stale_after_seconds),
    }


def from_resolutions(resolutions: Iterable[Mapping[str, object]], *,
                     floor: int = 2,
                     measured_at: float | None = None,
                     stale_after_seconds: float = 15.0) -> Dict[str, object]:
    """Compute health from `MatrixState.effective(...)` rows.

    Each row is expected to carry `expected` (bool), `eligible` (bool),
    `harness_ok` (bool) and `llm_ok` (bool). Rows that are not expected — an
    unassigned or deliberately disabled cell — are excluded from every count, so
    choosing to run with three harnesses scores the same as a healthy three.
    """
    rows: Sequence[Mapping[str, object]] = list(resolutions)
    expected = [r for r in rows if r.get("expected")]
    alive = [r for r in expected if r.get("eligible")]
    return compute_health(
        configured=len(expected),
        alive=len(alive),
        harness_ok=sum(1 for r in expected if r.get("harness_ok")),
        llm_ok=sum(1 for r in expected if r.get("llm_ok")),
        floor=floor,
        measured_at=measured_at,
        stale_after_seconds=stale_after_seconds,
    )
