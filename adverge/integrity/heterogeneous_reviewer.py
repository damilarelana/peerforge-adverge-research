#!/usr/bin/env python3
# adverge/integrity/heterogeneous_reviewer.py — v9.2 PART 280 Gap 5
# Default-enabled heterogeneous reviewer for flagged stages.
# Invariants: INV-4833 (default ON), INV-4834 (HDU-3 preserved for main pool),
#             INV-4835 (reviewer identity recorded in receipt)

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class ReviewerAssignment:
    stage_category: str
    main_pool_agents: List[str]
    alternate_agent: Optional[str]
    heterogeneous: bool
    reason: str


def assign_reviewer(
    stage_category: str,
    main_pool_agents: List[str],
    alternate_agents: List[Dict],
    config: Dict,
) -> ReviewerAssignment:
    """
    Decide whether to fill one CRITIQUE slot with an alternate-backend reviewer.

    `alternate_agents` is a list of {"id": str, "harness": str, "api_backend": str, "api_base": str}.
    """
    hr = config.get("heterogeneous_reviewer", {}) or {}
    if not hr.get("enabled", True):
        return ReviewerAssignment(
            stage_category=stage_category, main_pool_agents=main_pool_agents,
            alternate_agent=None, heterogeneous=False,
            reason="heterogeneous_reviewer disabled",
        )
    flagged = set(hr.get("stages", ["security", "crypto", "formal_proof"]) or [])
    if stage_category not in flagged:
        return ReviewerAssignment(
            stage_category=stage_category, main_pool_agents=main_pool_agents,
            alternate_agent=None, heterogeneous=False,
            reason=f"stage '{stage_category}' not flagged",
        )
    if not alternate_agents:
        return ReviewerAssignment(
            stage_category=stage_category, main_pool_agents=main_pool_agents,
            alternate_agent=None, heterogeneous=False,
            reason="no alternate-backend agents configured",
        )
    # Pick the first alternate agent that is not already in the main pool.
    main_set = set(main_pool_agents)
    for alt in alternate_agents:
        if alt.get("id") and alt["id"] not in main_set:
            return ReviewerAssignment(
                stage_category=stage_category, main_pool_agents=main_pool_agents,
                alternate_agent=alt["id"], heterogeneous=True,
                reason=f"flagged stage '{stage_category}' → alternate reviewer '{alt['id']}'",
            )
    return ReviewerAssignment(
        stage_category=stage_category, main_pool_agents=main_pool_agents,
        alternate_agent=None, heterogeneous=False,
        reason="all alternates already in main pool",
    )


def emit_heterogeneous_reviewer_receipt(task_dir, stage_category: str, assignment: ReviewerAssignment) -> None:
    """Append a reviewer-assignment record to config_receipts.jsonl."""
    import json
    import time
    from pathlib import Path
    record = {
        "timestamp": time.time(),
        "kind": "heterogeneous_reviewer_assignment",
        "stage_category": stage_category,
        "main_pool_agents": assignment.main_pool_agents,
        "alternate_agent": assignment.alternate_agent,
        "heterogeneous": assignment.heterogeneous,
        "reason": assignment.reason,
    }
    path = Path(task_dir) / "config_receipts.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
