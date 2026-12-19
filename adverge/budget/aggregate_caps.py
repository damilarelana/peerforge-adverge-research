#!/usr/bin/env python3
"""Aggregate audit for the four fail-closed resource contracts (R-06).

The v9.9 body bounds four contracts independently:

1. per-owner concurrent jobs;
2. a universal timer ceiling;
3. aggregate /dev/shm across agents;
4. per-failure-code retry budgets.

Independently valid values can still breach the host envelope in aggregate.
This module checks the *relational* invariants across the four contracts. It
does not invent deployment values: every value is supplied by the caller, and
the defaults are the documented v9.9 envelope (4 agents, 512 MB per agent,
4 GiB aggregate /dev/shm, 100 queue depth, 24 h wall clock).

The production wiring is still absent; this is the reference contract used by
CHK-599's aggregate extension and by the runtime materialisation runbook.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass(frozen=True)
class AggregateCaps:
    owner_count: int = 4
    per_owner_jobs: int = 10
    queue_max_depth: int = 100
    timer_ceiling_s: float = 86_400.0
    wall_time_s: float = 86_400.0
    shm_per_agent_mb: int = 512
    agent_slots: int = 4
    shm_total_mb: int = 4_096
    retry_budgets: Dict[str, int] = field(
        default_factory=lambda: {"timeout": 2, "flaky": 3, "rate_limit": 5}
    )
    max_tool_calls: int = 50_000


def audit_aggregate_caps(caps: AggregateCaps) -> List[str]:
    """Return a list of relational violations; empty means the caps cohere."""
    violations: List[str] = []

    if caps.owner_count < 1 or caps.per_owner_jobs < 1:
        violations.append("owner_count and per_owner_jobs must be >= 1")
    elif caps.owner_count * caps.per_owner_jobs > caps.queue_max_depth:
        violations.append(
            "owner_count * per_owner_jobs "
            f"({caps.owner_count * caps.per_owner_jobs}) > queue_max_depth "
            f"({caps.queue_max_depth})"
        )

    if caps.timer_ceiling_s <= 0 or caps.wall_time_s <= 0:
        violations.append("timer ceilings must be positive")
    elif caps.timer_ceiling_s > caps.wall_time_s:
        violations.append(
            f"timer_ceiling_s ({caps.timer_ceiling_s}) > wall_time_s "
            f"({caps.wall_time_s})"
        )

    if caps.shm_per_agent_mb < 0 or caps.agent_slots < 1 or caps.shm_total_mb < 0:
        violations.append("shm values must be non-negative with agent_slots >= 1")
    elif caps.shm_per_agent_mb * caps.agent_slots > caps.shm_total_mb:
        violations.append(
            "shm_per_agent_mb * agent_slots "
            f"({caps.shm_per_agent_mb * caps.agent_slots}) > shm_total_mb "
            f"({caps.shm_total_mb})"
        )

    if any(v < 0 for v in caps.retry_budgets.values()):
        violations.append("retry budgets must be non-negative")
    elif sum(caps.retry_budgets.values()) > caps.max_tool_calls:
        violations.append(
            f"sum(retry_budgets) ({sum(caps.retry_budgets.values())}) > "
            f"max_tool_calls ({caps.max_tool_calls})"
        )

    return violations
