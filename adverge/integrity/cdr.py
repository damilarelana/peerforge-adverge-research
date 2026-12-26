#!/usr/bin/env python3
# adverge/integrity/cdr.py — v9.2 PART 280 CDR
# CDR classification: pass / runnable-invalid / fail. Orthogonal to existing gates.
# Invariants: INV-4836 (cdr field on every result), INV-4837 (runnable_invalid downgrade only),
#             INV-4838 (RSI + Pattern Observatory reject runnable_invalid)

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class CDRResult:
    cdr: float
    runnable_invalid: bool
    cdr_reasons: List[str] = field(default_factory=list)


def classify(verification_result: Dict[str, Any]) -> CDRResult:
    """
    Classify a verification result into CDR.
    Never raises. Missing keys treated as 'not triggered'.
    """
    reasons: List[str] = []

    # Existing gates — used only to detect "the run completed and looked fine".
    pytest_ok = int(verification_result.get("pytest", 1)) == 0
    coverage_line_ok = float(verification_result.get("coverage_line", 0.0)) >= 0.80
    coverage_branch_ok = float(verification_result.get("coverage_branch", 0.0)) >= 0.70
    canary_ok = bool(verification_result.get("canary_all_failed", False))
    mypy_ok = int(verification_result.get("mypy_exit", 1)) == 0
    ruff_ok = int(verification_result.get("ruff_exit", 1)) == 0
    base_pass = pytest_ok and coverage_line_ok and coverage_branch_ok \
                and canary_ok and mypy_ok and ruff_ok

    if not base_pass:
        # Base gates failed: this is a 'fail', CDR is 0 (not a silent-invalid).
        return CDRResult(cdr=0.0, runnable_invalid=False, cdr_reasons=[])

    # Base gates pass — now check for silent-invalid signals.
    probe = verification_result.get("pipeline_probe_passed", None)
    if probe is False:
        reasons.append("pipeline_wiring")

    hygiene = verification_result.get("hygiene_drift_on_enforce", None)
    if hygiene is True:
        reasons.append("hygiene_drift")

    if reasons:
        return CDRResult(cdr=1.0, runnable_invalid=True, cdr_reasons=reasons)

    return CDRResult(cdr=0.0, runnable_invalid=False, cdr_reasons=[])
