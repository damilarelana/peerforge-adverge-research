# adverge/conjecture.py
"""Conjecture status contract (handoff C1).

This module is deliberately small: it does not prove anything. It makes it
impossible for a conjecture report to say "true" merely because a search found
no counterexample, and it requires the evidence that matches each status.

Statuses
--------
``formally_verified``      a proof checked by a named proof checker
``counterexample_verified`` a witness independently recomputed under all assumptions
``bounded_check``          a finite search over a stated domain; never "true"
``numerical_evidence``     experiments/measurements only; never "true"
``open_or_inconclusive``   no conclusion
``refuted_assumptions``    the formal statement is ill-posed or assumes something false

A report is a dict (or a :class:`ConjectureReport`) with statement, assumptions,
status, domain, searched_domain, evidence, reproducible_command and provenance.
Validation returns ``{ok, errors}`` and never invents a missing field.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Mapping

STATUSES = ("formally_verified", "counterexample_verified", "bounded_check",
            "numerical_evidence", "open_or_inconclusive", "refuted_assumptions")
#: Statuses that may carry a positive conclusion. The others must not.
POSITIVE_STATUSES = ("formally_verified", "counterexample_verified")


@dataclass
class ConjectureReport:
    statement: str
    assumptions: List[str] = field(default_factory=list)
    domain: str = ""
    status: str = "open_or_inconclusive"
    searched_domain: str = ""
    evidence: Dict[str, Any] = field(default_factory=dict)
    reproducible_command: str = ""
    provenance: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def validate(report: Mapping[str, Any] | ConjectureReport) -> Dict[str, Any]:
    """Return ``{ok, errors}``; the caller must not turn an invalid report into prose."""
    if isinstance(report, ConjectureReport):
        report = report.as_dict()
    if not isinstance(report, Mapping):
        return {"ok": False, "errors": ["conjecture report is not an object"]}
    errors: List[str] = []
    statement = str(report.get("statement") or "").strip()
    if not statement:
        errors.append("statement is required")
    status = str(report.get("status") or "").strip()
    if status not in STATUSES:
        errors.append("status is not one of " + ", ".join(STATUSES))
    evidence = report.get("evidence")
    if not isinstance(evidence, Mapping):
        evidence = {}
        errors.append("evidence must be an object")
    assumptions = report.get("assumptions")
    if assumptions is not None and not isinstance(assumptions, list):
        errors.append("assumptions must be a list")
    if status == "formally_verified":
        if not evidence.get("proof") or not evidence.get("checker"):
            errors.append("formally_verified requires proof and checker")
    elif status == "counterexample_verified":
        if not evidence.get("witness") or not evidence.get("verified_by"):
            errors.append("counterexample_verified requires witness and verified_by")
    elif status == "bounded_check":
        if not str(report.get("searched_domain") or "").strip():
            errors.append("bounded_check requires searched_domain")
        if str(evidence.get("conclusion") or "").strip().lower() in ("true", "proved", "proven"):
            errors.append("bounded_check cannot conclude true/proved")
    elif status in ("numerical_evidence", "open_or_inconclusive"):
        if str(evidence.get("conclusion") or "").strip().lower() in ("true", "proved", "proven"):
            errors.append(status + " cannot conclude true/proved")
    elif status == "refuted_assumptions":
        if not evidence.get("assumption_violated"):
            errors.append("refuted_assumptions requires assumption_violated")
    # A positive conclusion must come from a positive status, never from a
    # free-text field that a renderer might highlight.
    for key in ("conclusion", "claim", "verdict"):
        if str(evidence.get(key) or "").strip().lower() in ("true", "proved", "proven"):
            if status not in POSITIVE_STATUSES:
                errors.append("a non-positive status cannot carry conclusion=true")
    return {"ok": not errors, "errors": errors}
