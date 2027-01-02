"""Additive assurance package for verifying "correct output" claims.

This package is a *hardening layer*, not a new pipeline: it reads an
artifact directory and produces receipts/reports.  It never edits the
artifact, never runs the main Adverge pipeline, never touches the network,
and imports only the Python standard library.  Every check returns an
explicit verdict and a ``reasons`` list; a clean result states exactly what
was and was not checked.

:func:`assess` composes the individual checks in order::

    proof_manifest.scan      -> named trust tokens, receipts, toolchain
    statement_fidelity       -> frozen claim vs declared statement
    dependency_audit.audit   -> import closure (closed or declared)
    hidden_assumptions.scan  -> severity-ranked blockers/warnings

What a clean report *does* prove: the named trust tokens and kernel-bypass
markers are absent from the scanned source text, the declared
``#print axioms`` receipts exist for the named theorem, the import closure is
closed-or-pinned at source level, and the supplied statement canonicalises to
the frozen hash.  What it does **not** prove: mathematical correctness, kernel
acceptance of an export, statement fidelity beyond text equality, library
integrity, or anything about a second machine.  Those require the external
toolchain path (see :mod:`adverge.assurance.second_checker`) plus expert
review; the top-level report lists them under ``residual_trust``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence

from . import (
    artifact_provenance,
    dependency_audit,
    hidden_assumptions,
    proof_manifest,
    receipt,
    recheck,
    second_checker,
    statement_fidelity,
    toolchain_manifest,
)

SCHEMA_VERSION = "adverge.assurance/1"

__all__ = [
    "SCHEMA_VERSION",
    "assess",
    "main",
    "proof_manifest",
    "statement_fidelity",
    "artifact_provenance",
    "toolchain_manifest",
    "receipt",
    "recheck",
    "second_checker",
    "dependency_audit",
    "hidden_assumptions",
]

RESIDUAL_TRUST = (
    "the scanner is lexical: metaprogramming or an exotic macro can hide a token",
    "a clean source scan does not mean the kernel/checker accepts the artifact",
    "the toolchain/checker binaries themselves are trusted as installed",
    "a single-host receipt is not cross-machine reproduction",
    "the statement is only as faithful as the canonicalisation + frozen hash it was compared with",
    "mathematical correctness remains an expert-review question even with every receipt present",
)

NOT_CHECKED = (
    "kernel replay / export checking (external Lean toolchain required)",
    "Comparator or second-checker agreement (external commands required)",
    "build/compiler acceptance",
    "cross-machine reproducibility",
    "mathematical correctness",
)


def _claim_text(claim: Any) -> Optional[str]:
    if claim is None:
        return None
    if isinstance(claim, str):
        return claim
    if isinstance(claim, Mapping):
        value = claim.get("statement") or claim.get("text") or claim.get("claim")
        return value if isinstance(value, str) else None
    raise TypeError("claim must be a statement string or a mapping with 'statement'/'text'")


def _fidelity(root: str, claim: Any, main_theorem: Optional[str]) -> Dict[str, Any]:
    """Compare the supplied claim with the artifact's declaration, honestly."""
    declared = _claim_text(claim)
    if declared is None and main_theorem is None:
        return {
            "ok": None,
            "status": "not_checked",
            "reasons": ["no claim text and no main theorem were supplied; "
                        "statement identity was not checked"],
        }
    if main_theorem:
        located = statement_fidelity.find_declaration(root, main_theorem)
        if not located.get("found"):
            return {
                "ok": False,
                "status": "declaration_not_found",
                "main_theorem": main_theorem,
                "reasons": ["main theorem %r was not found in the artifact sources"
                            % main_theorem],
            }
        frozen = statement_fidelity.freeze(located["statement_text"])
        if declared is None:
            return {
                "ok": None,
                "status": "frozen",
                "main_theorem": main_theorem,
                "declaration": {"path": located["path"], "line": located["line"],
                                "candidates": located.get("candidates", 1)},
                "frozen": frozen,
                "reasons": ["declaration frozen but no claim text was supplied to compare"],
            }
        result = statement_fidelity.verify(frozen, declared)
        result.update({
            "main_theorem": main_theorem,
            "declaration": {"path": located["path"], "line": located["line"],
                            "candidates": located.get("candidates", 1)},
            "frozen": frozen,
            "status": "verified" if result["ok"] else "mismatch",
        })
        return result
    # Claim text but no named theorem: the best available check is verbatim
    # presence after canonicalisation, which is weaker than declaration-level
    # comparison and is reported as such.
    canonical_claim = statement_fidelity.canonicalize(declared)
    sources, _ = _iter_sources(root)
    for source in sources:
        canonical_source = statement_fidelity.canonicalize(source["text"])
        if canonical_claim and canonical_claim in canonical_source:
            return {
                "ok": True,
                "status": "verbatim_present",
                "frozen": statement_fidelity.freeze(declared),
                "reasons": ["claim text found verbatim in %s; name --main-theorem "
                            "for declaration-level comparison" % source["rel"]],
            }
    return {
        "ok": False,
        "status": "not_found",
        "frozen": statement_fidelity.freeze(declared),
        "reasons": ["claim text was not found verbatim in any artifact source; "
                    "name --main-theorem for declaration-level comparison"],
    }


def _iter_sources(root: str):
    from . import _util
    return _util.iter_text_sources(root)


def assess(
    artifact_dir: "os.PathLike[str] | str",
    *,
    claim: Any = None,
    require_axiom_receipt: bool = False,
    main_theorem: Optional[str] = None,
) -> Dict[str, Any]:
    """Run every assurance check over ``artifact_dir`` and compose one report.

    ``claim`` is the statement the caller says is proved (a string, or a
    mapping with ``statement``/``text``); it is canonicalised and compared to
    the artifact's ``main_theorem`` declaration when both are supplied.
    ``require_axiom_receipt`` makes a missing ``#print axioms <main_theorem>``
    line a blocker.

    Returns ``{schema_version, artifact_sha256, manifest, fidelity,
    dependencies, hidden_assumptions, verdict, reasons, ...}``.  ``verdict``
    is ``clean``, ``assumptions_present`` or ``failed``; ``reasons`` lists
    every finding behind that verdict.  The report is JSON-able and the
    function writes nothing.
    """
    root = os.fspath(artifact_dir)
    manifest = proof_manifest.scan(root)
    fidelity = _fidelity(root, claim, main_theorem)
    dependencies = dependency_audit.audit(root, strict=True)
    hidden = hidden_assumptions.scan(
        root, main_theorem=main_theorem,
        require_axiom_receipt=require_axiom_receipt,
        # Reuse the manifest scan: a second full read would report the same
        # facts while doubling the cost on a multi-GB artifact.
        manifest=manifest)
    toolchain = toolchain_manifest.record(root)

    reasons: List[str] = []
    hard_failure = False

    def _add(items: Sequence[str]) -> None:
        for item in items:
            if item not in reasons:
                reasons.append(item)

    if manifest["verdict"] != "clean":
        _add(manifest.get("reasons") or [])
    for finding in hidden.get("findings") or []:
        if finding.get("severity") == hidden_assumptions.BLOCKER:
            _add([finding.get("message") or "blocker finding"])
            if finding.get("kind") in ("axiom_receipt_missing",
                                        "axiom_receipt_undeclared",
                                        "cannot_determine"):
                hard_failure = True
        else:
            # Warnings (kernel-bypass evidence, a non-required missing receipt)
            # are reported in ``reasons`` but never promote to ``failed``.
            _add([finding.get("message") or "warning finding"])
    if not dependencies.get("ok"):
        hard_failure = True
        _add(dependencies.get("reasons") or ["dependency closure is open"])
    if fidelity.get("ok") is False:
        hard_failure = True
        _add(fidelity.get("reasons") or ["statement fidelity check failed"])
    # ``ok is None`` means the check did not run (no claim / no theorem); it is
    # reported through fidelity.status and the report's ``not_checked`` list,
    # never silently promoted into a reason or a stronger verdict.

    if hard_failure:
        verdict = "failed"
    elif manifest["verdict"] != "clean" or hidden.get("findings"):
        verdict = "assumptions_present"
    else:
        verdict = "clean"

    return {
        "schema_version": SCHEMA_VERSION,
        "artifact_dir": os.path.abspath(root),
        "artifact_sha256": manifest.get("artifact_sha256"),
        "manifest": manifest,
        "fidelity": fidelity,
        "dependencies": dependencies,
        "hidden_assumptions": hidden,
        "toolchain": toolchain,
        "verdict": verdict,
        "reasons": reasons,
        "residual_trust": list(RESIDUAL_TRUST),
        "not_checked": list(NOT_CHECKED),
    }


def _human_summary(report: Mapping[str, Any]) -> str:
    lines = [
        "artifact: %s" % report.get("artifact_dir"),
        "sha256:   %s" % (report.get("artifact_sha256") or "<none: no formal source files>"),
        "verdict:  %s" % report.get("verdict"),
        "files:    %s" % (report.get("manifest") or {}).get("files"),
        "loc:      %s" % (report.get("manifest") or {}).get("loc"),
    ]
    reasons = report.get("reasons") or []
    if reasons:
        lines.append("reasons:")
        lines.extend("  - %s" % reason for reason in reasons)
    else:
        lines.append("reasons:  none for the checks that ran")
    lines.append("not checked: %s" % "; ".join(report.get("not_checked") or []))
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry point: ``python3 -m adverge.assurance <dir> [options]``.

    Exit codes: ``0`` clean, ``1`` findings, ``2`` usage error.  ``--json``
    prints the whole report; without it a short human summary is printed.
    """
    parser = argparse.ArgumentParser(
        prog="python3 -m adverge.assurance",
        description="Static assurance scan for a formal artifact (stdlib only, no network).")
    parser.add_argument("artifact_dir", help="directory containing the formal artifact sources")
    parser.add_argument("--claim-file", help="file containing the claimed theorem statement")
    parser.add_argument("--main-theorem", help="declaration name to locate and compare")
    parser.add_argument("--require-axiom-receipt", action="store_true",
                        help="fail when '#print axioms <main-theorem>' is absent")
    parser.add_argument("--json", action="store_true", help="print the full JSON report")
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:  # argparse exits 2 on usage errors, 0 on --help
        return int(exc.code or 0)
    if not os.path.isdir(args.artifact_dir):
        print("usage error: artifact_dir is not a directory: %s" % args.artifact_dir,
              file=sys.stderr)
        return 2
    claim = None
    if args.claim_file:
        try:
            with open(args.claim_file, "r", encoding="utf-8") as handle:
                claim = handle.read()
        except OSError as exc:
            print("usage error: cannot read --claim-file: %s" % exc, file=sys.stderr)
            return 2
    report = assess(
        args.artifact_dir,
        claim=claim,
        require_axiom_receipt=bool(args.require_axiom_receipt),
        main_theorem=args.main_theorem,
    )
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True,
                         ensure_ascii=False, default=str))
    else:
        print(_human_summary(report))
    return 0 if report.get("verdict") == "clean" else 1
