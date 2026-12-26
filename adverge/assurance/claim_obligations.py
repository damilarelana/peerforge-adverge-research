"""Claim-level formal obligations checked at the kernel boundary.

A prose claim is not a theorem.  This module turns any claim that carries an
exported proof term into a kernel obligation and checks it through the shared
Rocq4All client.  A claim without a proof export is reported as
``unformalized``; it is never silently treated as verified, and a strict run
can make that a named blocker.

A kernel ``ACCEPT`` covers the exported proof term and its declared type.  It
does not prove that the natural-language claim is the intended specification;
that remains a human/review obligation recorded in ``residual_trust``.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional

SCHEMA = "adverge.assurance.claim_obligations/1"
CLAIM_FILES = ("claim_obligations.json", "claims.json", "report.json",
               "paper_artifacts.json")
RESIDUAL_TRUST = (
    "a kernel ACCEPT verdict covers the exported proof term and its stated "
    "type; it does not establish that the natural-language claim is the "
    "intended specification",
)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _read_json(path: Path) -> Optional[Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _claims_from_document(document: Any) -> List[Dict[str, Any]]:
    if not isinstance(document, Mapping):
        return []
    rows: Any = None
    for key in ("claims", "claim_source_map", "claim_evidence", "obligations"):
        value = document.get(key)
        if isinstance(value, list):
            rows = value
            break
    if rows is None:
        return []
    out: List[Dict[str, Any]] = []
    for index, row in enumerate(rows):
        if isinstance(row, Mapping):
            out.append(dict(row))
        elif isinstance(row, str):
            out.append({"claim_id": "c%04d" % (index + 1), "text": row})
    return out


def load_claims(task_dir: Path | str) -> List[Dict[str, Any]]:
    """Read claims from the first available task document (bounded order)."""
    root = Path(task_dir)
    for name in CLAIM_FILES:
        document = _read_json(root / name)
        rows = _claims_from_document(document)
        if rows:
            return rows
    return []


def _safe_path(task_root: Path, relative: Any) -> tuple[Optional[Path], str]:
    text = str(relative or "").strip()
    if not text:
        return None, "missing_path"
    candidate = Path(text)
    if candidate.is_absolute() or ".." in candidate.parts:
        return None, "outside_task"
    resolved = (task_root / candidate).resolve()
    try:
        resolved.relative_to(task_root)
    except ValueError:
        return None, "outside_task"
    if not resolved.is_file():
        return None, "missing_file"
    return resolved, ""


def _formal_fields(claim: Mapping[str, Any]) -> Dict[str, Any]:
    formal = claim.get("formal") if isinstance(claim.get("formal"), Mapping) else {}
    export = (claim.get("formal_proof_export") or claim.get("proof_export")
              or claim.get("formal_artifact") or formal.get("proof_export")
              or formal.get("artifact") or formal.get("export"))
    dialect = (claim.get("formal_dialect") or formal.get("dialect") or "auto")
    statement = (claim.get("formal_statement") or formal.get("statement")
                 or claim.get("statement") or "")
    return {"export": export, "dialect": str(dialect or "auto").lower(),
            "statement": str(statement or "")}


def _default_checker(path: Path, dialect: str, timeout: float) -> Mapping[str, Any]:
    from adverge import rocq4all_client
    return rocq4all_client.check_file(path, dialect=dialect or "auto",
                                      timeout=timeout)


def verify_claim_obligations(
    task_dir: Path | str,
    *,
    checker: Optional[Callable[[Path, str, float], Mapping[str, Any]]] = None,
    timeout: float = 120.0,
) -> Dict[str, Any]:
    """Check all claim obligations under ``task_dir``, never raising.

    ``checker`` is injectable for tests; the default is the fail-closed
    Rocq4All client over the exported proof artifact bytes.
    """
    root = Path(task_dir).resolve()
    check = checker or _default_checker
    claims = load_claims(root)
    rows: List[Dict[str, Any]] = []
    for index, claim in enumerate(claims):
        ident = str(claim.get("claim_id") or claim.get("id") or "c%04d" % (index + 1))
        text = str(claim.get("text") or claim.get("claim") or "")
        fields = _formal_fields(claim)
        export = fields["export"]
        row: Dict[str, Any] = {
            "claim_id": ident,
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "formal_statement_present": bool(fields["statement"].strip()),
            "dialect": fields["dialect"],
        }
        if not str(export or "").strip():
            row.update({"status": "unformalized",
                        "reason": "no_formal_proof_export",
                        "formal_export": None})
            rows.append(row)
            continue
        path, problem = _safe_path(root, export)
        if path is None:
            row.update({"status": "invalid" if problem in ("outside_task",) else "missing",
                        "reason": problem,
                        "formal_export": str(export)})
            rows.append(row)
            continue
        row["formal_export"] = str(path.relative_to(root))
        try:
            outcome = dict(check(path, fields["dialect"], float(timeout)) or {})
        except Exception as exc:  # noqa: BLE001 - unavailable kernel is a result, not a crash
            row.update({"status": "unavailable",
                        "reason": "%s:%s" % (type(exc).__name__, str(exc)[:180])})
            rows.append(row)
            continue
        verdict = str(outcome.get("verdict") or "")
        accepted = bool(outcome.get("accepted")) or verdict == "ACCEPT"
        row["kernel"] = {
            "verdict": verdict,
            "exit": outcome.get("exit"),
            "accepted": accepted,
            "cached": bool(outcome.get("cached")),
            "input_sha256": outcome.get("input_sha256") or hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        if accepted:
            row.update({"status": "verified", "reason": ""})
        else:
            row.update({"status": "failed",
                        "reason": str(outcome.get("error") or verdict or "kernel_rejected")})
        rows.append(row)

    counts = {"total": len(rows), "verified": 0, "unformalized": 0,
              "failed": 0, "missing": 0, "invalid": 0, "unavailable": 0}
    for row in rows:
        key = str(row.get("status") or "missing")
        if key in counts:
            counts[key] += 1
    if not rows:
        status = "no_claims"
    elif counts["failed"]:
        status = "failed"
    elif counts["unavailable"]:
        status = "unavailable"
    elif counts["invalid"] or counts["missing"] or counts["unformalized"]:
        status = "unverified"
    else:
        status = "clean"
    reasons: List[str] = []
    for row in rows:
        if row.get("status") != "verified":
            reasons.append("%s:%s%s" % (
                row.get("claim_id"),
                row.get("status"),
                (":" + str(row.get("reason"))) if row.get("reason") else "",
            ))
    return {
        "schema": SCHEMA,
        "task_id": root.name,
        "generated_at": _now(),
        "claims": rows,
        "counts": counts,
        "status": status,
        "ok": status in ("clean", "no_claims"),
        "reasons": reasons,
        "residual_trust": list(RESIDUAL_TRUST),
        "not_checked": [
            "natural-language equivalence between a prose claim and its formal statement",
            "specification intent and assumptions chosen by the author",
            "proofs or claims that ship no exported proof artifact",
        ],
    }


__all__ = ["CLAIM_FILES", "RESIDUAL_TRUST", "SCHEMA", "load_claims",
           "verify_claim_obligations"]
