"""Structured hunt for hidden assumptions in a formal artifact.

This combines the raw trust-token findings, the kernel-bypass markers and the
declared-axiom receipt coverage into one severity-ranked report.  It exists
because a flat token list is easy to wave away: the caller needs to know which
findings are blockers, which are warnings that force a stronger checker, and
which questions this static scan cannot answer at all.

Guarantees
----------
* Severity is explicit.  A disallowed declaration token (``sorry``, a real
  ``axiom`` declaration, ``native_decide``, ``unsafe``, ``implemented_by``,
  ``extern``, ``opaque``, ``skipKernelTC``, ``ofReduceBool``) is a
  ``BLOCKER``; a detected kernel bypass (``kexactB``, ``addDecl``) is a
  ``WARNING`` because it moves the burden to the kernel/export path rather
  than proving badness by itself.
* ``ok`` is false whenever any ``BLOCKER`` exists, and also when the artifact
  has no readable formal source (nothing can be determined).  A clean report
  is therefore never vacuous.
* The named main theorem must have a matching ``#print axioms <name>``
  receipt to be *blocking*: a missing receipt is a ``BLOCKER`` only when
  ``require_axiom_receipt`` is set, and a ``WARNING`` otherwise.
* ``not_checked`` names the questions this module does not answer (kernel
  replay, second checker, statement identity, cross-machine reproduction), so
  a clean report cannot be misread as a correctness proof.

Limits
------
* A clean report proves the absence of the *named* tokens/markers from the
  source text and the presence of declared receipt lines — not correctness,
  not kernel acceptance, not statement fidelity.  See
  :mod:`adverge.assurance.proof_manifest` and
  :mod:`adverge.assurance.statement_fidelity` for the adjacent checks, and
  :mod:`adverge.assurance.second_checker` for the external-tool path.
* The scanner is lexical; metaprogramming can hide tokens from it.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Mapping, Optional

from . import proof_manifest

BLOCKER = "BLOCKER"
WARNING = "WARNING"
INFO = "INFO"

RULES_RUN = (
    "disallowed_trust_token_scan",
    "kernel_bypass_scan",
    "axiom_receipt_coverage",
)

NOT_CHECKED = (
    "kernel replay of an exported artifact (needs an external Lean/kernel toolchain)",
    "independent second checker / Comparator (see second_checker.compare)",
    "statement fidelity (see statement_fidelity.verify and the frozen statement)",
    "dependency closure (see dependency_audit.audit)",
    "build/compiler acceptance (this package never compiles the artifact)",
    "cross-machine reproduction (single-host receipts are not reproduction)",
    "mathematical correctness, even with every receipt present",
)


def scan(
    artifact_dir: "os.PathLike[str] | str",
    *,
    main_theorem: Optional[str] = None,
    require_axiom_receipt: bool = False,
    manifest: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Scan an artifact and return severity-ranked hidden-assumption findings.

    ``ok`` is true only when there are zero ``BLOCKER`` findings and at least
    one formal source was read.  ``verdict`` is ``ok``, ``blockers`` or
    ``cannot_determine``.  See the module docstring for what a clean report
    does and does not prove.

    ``manifest`` optionally reuses a :func:`proof_manifest.scan` report the
    caller already has (the top-level :func:`adverge.assurance.assess` does),
    avoiding a second full read of the artifact; when omitted the scan is run
    here.  Reusing a stale report can only make this module report *less* than
    the tree contains, so callers must pass a report for the same directory.
    """
    root = os.fspath(artifact_dir)
    if manifest is None:
        manifest = proof_manifest.scan(root)
    findings: List[Dict[str, Any]] = []
    for finding in manifest.get("findings") or []:
        findings.append({
            "severity": BLOCKER,
            "kind": "disallowed_trust_token",
            "token": finding.get("token"),
            "path": finding.get("path"),
            "line": finding.get("line"),
            "message": "disallowed trust token %r in code" % finding.get("token"),
            "remediation": "remove/replace the token or declare it explicitly; "
                           "a static scan cannot verify what it hides",
        })
    for marker in manifest.get("kernel_bypass_markers") or []:
        findings.append({
            "severity": WARNING,
            "kind": "kernel_bypass_marker",
            "token": marker.get("token"),
            "path": marker.get("path"),
            "line": marker.get("line"),
            "message": ("kernel-bypass marker %r: elaboration may accept terms the "
                        "kernel is then the only check for" % marker.get("token")),
            "remediation": "replay the exported declarations through an independent "
                           "kernel/second checker; do not treat the source scan as proof",
        })
    findings.sort(key=lambda entry: (entry.get("severity") != BLOCKER,
                                     entry.get("path") or "",
                                     entry.get("line") or 0,
                                     entry.get("kind") or ""))

    receipts = list(manifest.get("axiom_receipts") or [])
    receipt_names = [entry.get("theorem") for entry in receipts if entry.get("theorem")]
    receipt_present = False
    if main_theorem:
        short = main_theorem.split(".")[-1]
        for name in receipt_names:
            if name == main_theorem or str(name).split(".")[-1] == short:
                receipt_present = True
                break
    if require_axiom_receipt:
        if not main_theorem:
            findings.append({
                "severity": BLOCKER,
                "kind": "axiom_receipt_undeclared",
                "token": None,
                "path": None,
                "line": None,
                "message": "an axiom receipt is required but no main theorem was named",
                "remediation": "name the target theorem so '#print axioms <name>' can be matched",
            })
        elif not receipt_present:
            findings.append({
                "severity": BLOCKER,
                "kind": "axiom_receipt_missing",
                "token": None,
                "path": None,
                "line": None,
                "message": "no '#print axioms %s' receipt was found" % main_theorem,
                "remediation": "run '#print axioms %s' and keep its output as the receipt"
                               % main_theorem,
            })
    elif main_theorem and not receipt_present:
        # The caller named the target theorem but did not require a receipt:
        # that is a warning (the discharge condition is an explicit caller
        # choice, not something this scan may silently upgrade to a blocker).
        findings.append({
            "severity": WARNING,
            "kind": "axiom_receipt_missing",
            "token": None,
            "path": None,
            "line": None,
            "message": "no '#print axioms %s' receipt was found (not required by "
                       "this scan)" % main_theorem,
            "remediation": "run '#print axioms %s' and keep its output as the "
                           "receipt; pass require_axiom_receipt=True to make its "
                           "absence a blocker" % main_theorem,
        })
    if not manifest.get("files"):
        findings.append({
            "severity": BLOCKER,
            "kind": "cannot_determine",
            "token": None,
            "path": None,
            "line": None,
            "message": "no readable formal source files were scanned",
            "remediation": "point the scanner at the directory that contains the "
                           "formal artifact sources",
        })
    findings.sort(key=lambda entry: (entry.get("severity") != BLOCKER,
                                     entry.get("path") or "",
                                     entry.get("line") or 0,
                                     entry.get("kind") or ""))
    counts = {BLOCKER: 0, WARNING: 0, INFO: 0}
    for finding in findings:
        counts[finding["severity"]] = counts.get(finding["severity"], 0) + 1
    reasons = [finding["message"] for finding in findings
               if finding["severity"] == BLOCKER]
    ok = counts[BLOCKER] == 0
    if not manifest.get("files"):
        verdict = "cannot_determine"
    elif ok:
        verdict = "ok"
    else:
        verdict = "blockers"
    return {
        "ok": ok,
        "verdict": verdict,
        "findings": findings,
        "blockers": [f for f in findings if f["severity"] == BLOCKER],
        "warnings": [f for f in findings if f["severity"] == WARNING],
        "counts": counts,
        "main_theorem": main_theorem,
        "require_axiom_receipt": bool(require_axiom_receipt),
        "receipt_present": receipt_present,
        "axiom_receipts": receipts,
        "rules_run": list(RULES_RUN),
        "not_checked": list(NOT_CHECKED),
        "artifact_sha256": manifest.get("artifact_sha256"),
        "files": manifest.get("files"),
        "reasons": reasons,
    }
