# adverge/conjecture_runner.py
"""Bounded falsification + independent witness check for a conjecture.

This module does not prove a universal statement. It searches a **stated finite
domain** for a counterexample and, when it finds one, recomputes the predicate
on the witness under the caller's assumptions. The returned report is validated
by `adverge.conjecture`, so a bounded search can never be rendered as "true".

Callers pass Python callables, never source strings: no eval, no shell, no
network. A formal proof/proof-checker status is left to C4 adapters.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence

from .conjecture import ConjectureReport, validate


@dataclass
class SearchResult:
    found: bool
    witness: Any
    checked: int
    searched_domain: str
    exhausted: bool


def bounded_search(predicate: Callable[[Any], bool], values: Iterable[Any],
                   domain_label: str, max_checks: int = 10000) -> SearchResult:
    """Find the first value for which ``predicate`` is false.

    ``predicate`` is the universal claim's body: it must return True for every
    value if the claim holds. A false return is a candidate counterexample; it
    is not reported as verified until :func:`verify_witness` recomputes it.
    """
    limit = max(1, int(max_checks))
    checked = 0
    for value in values:
        if checked >= limit:
            return SearchResult(False, None, checked, domain_label, False)
        checked += 1
        if not predicate(value):
            return SearchResult(True, value, checked, domain_label, False)
    return SearchResult(False, None, checked, domain_label, True)


def verify_witness(predicate: Callable[[Any], bool],
                   assumptions: Sequence[Callable[[Any], bool]],
                   witness: Any) -> Dict[str, Any]:
    """Recompute the witness under every stated assumption, independently."""
    failed = []
    for index, check in enumerate(assumptions):
        try:
            if not check(witness):
                failed.append("assumption_%d" % index)
        except Exception as exc:  # noqa: BLE001 - a broken assumption is a failed check
            failed.append("assumption_%d:%s" % (index, type(exc).__name__))
    try:
        holds = bool(predicate(witness))
    except Exception as exc:  # noqa: BLE001
        return {"verified": False, "reason": "predicate_error:" + type(exc).__name__,
                "failed_assumptions": failed}
    if failed:
        return {"verified": False, "reason": "assumption_violated",
                "failed_assumptions": failed}
    if holds:
        return {"verified": False, "reason": "witness_does_not_falsify",
                "failed_assumptions": []}
    return {"verified": True, "reason": "", "failed_assumptions": []}


def report_from_search(statement: str, predicate: Callable[[Any], bool],
                       values: Iterable[Any], domain_label: str,
                       assumptions: Optional[Sequence[Callable[[Any], bool]]] = None,
                       max_checks: int = 10000,
                       reproducible_command: str = "") -> Dict[str, Any]:
    """Return a validated status record: counterexample or bounded check."""
    assumptions = list(assumptions or [])
    result = bounded_search(predicate, values, domain_label, max_checks)
    if result.found:
        verified = verify_witness(predicate, assumptions, result.witness)
        status = "counterexample_verified" if verified["verified"] else "bounded_check"
        evidence = {
            "witness": result.witness,
            "verified_by": "verify_witness",
            "conclusion": "false" if verified["verified"] else "candidate_only",
            "checked": result.checked,
        }
        if not verified["verified"]:
            evidence["reason"] = verified["reason"]
    else:
        status = "bounded_check"
        evidence = {"checked": result.checked, "exhausted": result.exhausted,
                    "conclusion": "not_found"}
    report = ConjectureReport(
        statement=statement,
        assumptions=[],
        domain=domain_label,
        status=status,
        searched_domain=domain_label,
        evidence=evidence,
        reproducible_command=reproducible_command,
        provenance={"searcher": "bounded_python", "max_checks": max_checks},
    )
    row = report.as_dict()
    check = validate(row)
    # The contract must hold for the producer itself; fail closed if it does not.
    row["valid"] = check["ok"]
    row["validation_errors"] = check["errors"]
    return row
