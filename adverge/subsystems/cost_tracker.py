#!/usr/bin/env python3
"""Minimal per-task cost tracker used by the pipeline entry.

PART 330 adds an accounting seam beside the existing counters. The old fields
are unchanged (`tokens`, `cost`, `errors`), because a caller may have been
aggregating them since PART 281. The new part is `usage`: a list of
`UsageRecord`s that say, per model call, whether a number was actually
reported. A run with no records is `unaccounted` — not free, and not
"within budget". See `adverge/budget/usage.py` for why that distinction is
kept rather than collapsed into zero.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable

try:  # the seam is a leaf; import it lazily-ish so this module stays importable alone
    from adverge.budget import usage as _usage
except Exception:  # pragma: no cover - only if the package is vendored alone
    _usage = None


class CostTracker:
    def __init__(self, task_id: str):
        self.task_id = task_id
        self.tokens = 0
        self.cost = 0.0
        self.errors: list[Dict[str, Any]] = []
        self.usage: list[Any] = []

    def record_agent_cost(self, agent_id: str, tokens: int = 0, cost: float = 0.0) -> None:
        self.tokens += max(0, int(tokens))
        self.cost += max(0.0, float(cost))

    def record_usage(self, record: Any) -> None:
        """Record what a source measured (or reported that it measured nothing)."""
        self.usage.append(record)
        if _usage is not None and getattr(record, "accounted", False):
            tokens = int(getattr(record, "tokens_in", 0) or 0) + \
                int(getattr(record, "tokens_out", 0) or 0)
            if tokens:
                self.tokens += tokens
            if getattr(record, "cost_usd", None) is not None:
                self.cost += float(record.cost_usd)

    def record_error(self, agent_id: str, message: str) -> None:
        self.errors.append({"agent_id": agent_id, "message": str(message)})

    def usage_state(self) -> Dict[str, Any]:
        """Accounting, not compliance: `unaccounted` is a fact about this run."""
        if _usage is None:
            return {"state": "unaccounted", "records": len(self.usage),
                    "accounted_records": 0, "partial": False, "sources": [],
                    "tokens_in": 0, "tokens_out": 0}
        return _usage.summarise(self.usage)

    # PART 331 §331.4: `budget` already means the ceiling in a run result.
    # This block is accounting, so it is named `usage` in both places, and
    # the old name stays as an alias so no caller breaks.
    budget_state = usage_state

    def summary(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "tokens": self.tokens,
            "cost": self.cost,
            "errors": list(self.errors),
            "usage": self.usage_state(),
        }
