#!/usr/bin/env python3
"""Bounded retrieval and observational citation weight (ScaleMAS discipline).

Three failures the source plan names: reading burden grows with the group,
unknown-quality shared work dilutes the signal, and coordination wired into a
particular agent becomes fragile. The narrow fix is a hard ``k`` bound on every
multi-writer read plus an observational ``citation_count`` that never replaces
verification scores.

The bound is enforced *after* ranking, so a caller cannot accidentally request
more than ``k`` items even when the store is huge. Malformed rows are skipped,
not raised, because a single bad ledger line must not stop a run.
"""

from __future__ import annotations

import heapq
import math
from typing import Any, Dict, List, Optional, Sequence


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return default
    if out != out or out in (float("inf"), float("-inf")):  # NaN / inf
        return default
    return out


def _usable(value: Any) -> bool:
    """A missing value is usable (defaults to 0); a malformed one is not."""
    if value is None:
        return True
    try:
        out = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(out)


def _tie_key(row: Dict[str, Any]) -> str:
    for key in ("lineage_id", "id", "artifact_id", "node_id"):
        value = row.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def bounded_top_k(
    candidates: Sequence[Dict[str, Any]],
    k: int = 3,
    relevance_key: str = "relevance_score",
    citation_key: str = "citation_count",
) -> List[Dict[str, Any]]:
    """Return at most ``k`` rows, ranked by relevance then citation count.

    * ``k <= 0`` returns ``[]``.
    * non-dict rows are skipped.
    * ties break on a stable identifier so the result is deterministic.
    """
    if k <= 0:
        return []
    rows = [
        row
        for row in (candidates or [])
        if isinstance(row, dict)
        and _usable(row.get(relevance_key))
        and _usable(row.get(citation_key))
    ]
    key = lambda row: (
        _as_float(row.get(relevance_key)),
        int(_as_float(row.get(citation_key))),
        _tie_key(row),
    )
    # O(n log k) instead of O(n log n): k is 3 by default, the store can be large.
    return heapq.nlargest(int(k), rows, key=key)


def increment_citation(node: Optional[Dict[str, Any]]) -> int:
    """Increment ``payload.citation_count`` in place; return the new count.

    Observational only. The caller must not feed this value into a
    verification, convergence, or tiebreaker score.
    """
    if not isinstance(node, dict):
        return 0
    payload = node.get("payload")
    if not isinstance(payload, dict):
        payload = {}
        node["payload"] = payload
    count = int(_as_float(payload.get("citation_count"))) + 1
    payload["citation_count"] = count
    return count
