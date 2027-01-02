#!/usr/bin/env python3
"""Stall-diversification gate (pre-dispatch, no spawning).

Exploration collapse is the failure mode where a lineage keeps revising its
local minimum. The fix is bounded and deliberately boring: when existing
telemetry says the last round stalled, emit up to four *divergence directives*
for the existing agent slots. The gate does not spawn, kill, or reorder
anything, so FREEZE-1 holds by construction.

The overlay is a pure function of (oscillation_flag, churn_score, lineages).
That makes it testable and replayable, and it means a missing DiscoveryLog or a
corrupt metrics row can only degrade to "no trigger", never to a crash.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

MAX_AGENTS = 4


def should_trigger(
    oscillation_flag: Optional[bool],
    churn_score: Optional[float],
    threshold: float = 0.01,
) -> bool:
    """True when the last round oscillated or churn fell below ``threshold``."""
    if oscillation_flag is None:
        oscillation_flag = False
    if churn_score is None:
        return bool(oscillation_flag)
    try:
        churn = float(churn_score)
    except (TypeError, ValueError):
        return bool(oscillation_flag)
    if churn != churn:  # NaN
        return bool(oscillation_flag)
    return bool(oscillation_flag) or churn < float(threshold)


def _directive(agent_index: int, lineage_id: str, score_delta: float) -> Dict[str, Any]:
    if lineage_id and lineage_id != "NULL":
        text = (
            f"AGENT {agent_index} DIVERGENCE DIRECTIVE: Do not iterate on the current "
            f"local minimum. Build upon historical lineage '{lineage_id}' "
            f"(delta: {score_delta:.4f}). Explore a structurally different starting point."
        )
    else:
        text = (
            "AGENT DIVERGENCE DIRECTIVE: No distinct historical lineage found. "
            "Generate a fundamentally new hypothesis orthogonal to the current approach."
        )
    return {
        "agent_index": agent_index,
        "lineage_id": lineage_id or "NULL",
        "score_delta": score_delta,
        "directive": text,
    }


def build_directives(
    lineages: Optional[Sequence[Dict[str, Any]]],
    max_agents: int = MAX_AGENTS,
) -> List[Dict[str, Any]]:
    """One directive per slot, padded with orthogonal fallbacks, capped at 4."""
    limit = max(0, min(int(max_agents or 0), MAX_AGENTS))
    rows = [row for row in (lineages or []) if isinstance(row, dict)][:limit]
    out: List[Dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        lineage_id = str(row.get("lineage_id") or "NULL")
        try:
            delta = float(row.get("score_delta") or 0.0)
        except (TypeError, ValueError):
            delta = 0.0
        out.append(_directive(index, lineage_id, delta))
    while len(out) < limit:
        out.append(_directive(len(out) + 1, "NULL", 0.0))
    return out


def evaluate(
    task_id: str,
    oscillation_flag: Optional[bool],
    churn_score: Optional[float],
    lineages: Optional[Sequence[Dict[str, Any]]],
    max_agents: int = MAX_AGENTS,
    threshold: float = 0.01,
) -> Dict[str, Any]:
    """Return the gate decision. Side-effect free; the caller applies it."""
    triggered = should_trigger(oscillation_flag, churn_score, threshold)
    if not triggered:
        return {
            "task_id": task_id,
            "triggered": False,
            "reason": "no_stall",
            "directives": [],
        }
    return {
        "task_id": task_id,
        "triggered": True,
        "reason": "oscillation" if oscillation_flag else "low_churn",
        "directives": build_directives(lineages, max_agents),
    }
