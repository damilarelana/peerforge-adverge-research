"""Commit-boundary gate for every swarm/mode result.

The canonical pipeline entry calls :func:`apply_commit_gate` once, after the
mode returns and before ``mode_handoff.finish_result`` publishes the trusted
state.  It delegates the evidence checks to
:mod:`adverge.assurance.pipeline_gate` and records one topology-independent
commit decision.  The gate is additive and default-off: with no assurance
configuration the result is returned unchanged.
"""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

SCHEMA = "adverge.assurance.commit_gate/1"


def commit_decision(assurance: Mapping[str, Any], status: Any) -> Dict[str, Any]:
    """Pure mapping from an assurance attachment to the commit decision."""
    blocked = bool(assurance.get("blocked"))
    return {
        "schema": SCHEMA,
        "allowed": not blocked,
        "blocked": blocked,
        "state": assurance.get("state"),
        "verdict": assurance.get("verdict"),
        "strict": assurance.get("strict"),
        "reasons": [str(item) for item in (assurance.get("reasons") or [])][:20],
        "result_status": str(status or ""),
    }


def apply_commit_gate(task_dir: str, result: Dict[str, Any], config: Any,
                      *, session_config: Any = None) -> Dict[str, Any]:
    """Apply the assurance checks and publish one commit decision.

    ``mode_handoff.finish_result`` is called after this function: a blocked
    decision therefore prevents the handoff from marking the run completed.
    Default-off runs attach neither ``assurance`` nor ``commit_gate``.
    """
    if not isinstance(result, dict):
        return result
    from .pipeline_gate import FAILURE_STATUSES, apply_assurance_gate

    result = apply_assurance_gate(task_dir, result, config,
                                  session_config=session_config)
    assurance = result.get("assurance")
    if not isinstance(assurance, dict):
        return result
    decision = commit_decision(assurance, result.get("status"))
    if decision["blocked"] and str(result.get("status") or "") not in FAILURE_STATUSES:
        result["status"] = "failed"
        decision["result_status"] = "failed"
    result["commit_gate"] = decision
    return result


__all__ = ["SCHEMA", "apply_commit_gate", "commit_decision"]
