"""Evidence-bound command receipts for gate results.

A gate verdict without an executable receipt is only an assertion.  These
helpers bind a deterministic check result to a canonical payload log and its
SHA-256, so later readers can verify the bytes that produced the result rather
than trusting a summary boolean.  Receipts use the shape required by external
refutation gates: ``cmd``, ``rc``, ``log_path`` and ``log_sha256``.

In-process deterministic checks are recorded with an explicit
``transport="in_process"`` tag; this module never pretends a function call was
an external subprocess command.  When no task directory is available the
payload is carried inline and still hash-checked; when a task directory exists
the log is written under ``gate_receipts/`` and re-hashed on validation.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

EVIDENCE_SCHEMA = "adverge.gate_evidence/1"
DEFAULT_RECEIPT_DIR = "gate_receipts"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_payload(payload: Any) -> bytes:
    return (json.dumps(payload, sort_keys=True, ensure_ascii=False,
                       default=str) + "\n").encode("utf-8")


def _safe_name(value: Any) -> str:
    text = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value or "check")).strip("-._")
    return text[:120] or "check"


def payload_digest(payload: Any) -> str:
    """SHA-256 of the canonical JSON payload representation."""
    return _sha256_bytes(_canonical_payload(payload))


def bind_receipt(
    *,
    check: str,
    cmd: str,
    rc: int,
    payload: Mapping[str, Any],
    task_dir: Optional[Path] = None,
    artifact_sha256: str = "",
    name: str = "",
    transport: str = "in_process",
    extra: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Bind one check result to a canonical payload log + SHA-256.

    The payload is written to ``<task_dir>/gate_receipts/<name>.json`` when a
    task directory exists.  If writing fails or no task directory was supplied,
    the payload is stored inline in the receipt instead of inventing a path.
    """
    payload_map = dict(payload)
    raw = _canonical_payload(payload_map)
    digest = _sha256_bytes(raw)
    receipt: Dict[str, Any] = {
        "schema": EVIDENCE_SCHEMA,
        "check": str(check or ""),
        "cmd": str(cmd or ""),
        "rc": int(rc),
        "log_path": "",
        "log_sha256": digest,
        "payload_sha256": payload_digest(payload_map),
        "artifact_sha256": str(artifact_sha256 or "").strip().lower(),
        "transport": str(transport or "in_process"),
        "storage": "inline",
        "bound_at": _utc_now(),
    }
    if isinstance(task_dir, Path):
        directory = Path(task_dir) / DEFAULT_RECEIPT_DIR
        filename = "%s.json" % _safe_name(name or check)
        try:
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / filename
            path.write_bytes(raw)
            receipt["log_path"] = str(path.relative_to(Path(task_dir)))
            receipt["storage"] = "file"
        except (OSError, ValueError):
            receipt["storage"] = "inline"
    if receipt["storage"] == "inline":
        receipt["inline_payload"] = payload_map
    if extra:
        for key, value in extra.items():
            if key in receipt:
                continue
            receipt[str(key)] = value
    return receipt


def receipt_digest(receipt: Mapping[str, Any]) -> str:
    payload = {key: value for key, value in receipt.items()
               if key != "receipt_sha256"}
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                     default=str).encode("utf-8")
    return _sha256_bytes(raw)


def validate_receipt(
    receipt: Any,
    task_dir: Optional[Path] = None,
    *,
    artifact_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Re-hash one receipt's payload log and report missing/tampered evidence."""
    errors: List[str] = []
    if not isinstance(receipt, Mapping):
        return {"ok": False, "errors": ["receipt is not an object"]}
    if receipt.get("schema") != EVIDENCE_SCHEMA:
        errors.append("receipt schema is %r, expected %s" % (
            receipt.get("schema"), EVIDENCE_SCHEMA))
    cmd = str(receipt.get("cmd") or "").strip()
    if not cmd:
        errors.append("receipt has no cmd")
    rc = receipt.get("rc")
    if not isinstance(rc, int) or isinstance(rc, bool):
        errors.append("receipt rc must be an integer")
    expected = str(receipt.get("log_sha256") or "").strip().lower()
    if not _SHA256_RE.match(expected):
        errors.append("receipt log_sha256 is not a SHA-256 hex digest")
    storage = str(receipt.get("storage") or "")
    log_path = str(receipt.get("log_path") or "").strip()
    resolved_path = ""
    if storage == "inline" or not log_path:
        if not isinstance(receipt.get("inline_payload"), Mapping):
            errors.append("inline receipt carries no inline_payload")
        else:
            actual = payload_digest(receipt.get("inline_payload"))
            if expected and actual != expected:
                errors.append("inline payload digest mismatch")
    else:
        path = Path(log_path)
        if not path.is_absolute():
            if task_dir is None:
                errors.append("relative log_path requires task_dir")
                path = None
            else:
                path = Path(task_dir) / path
        if path is not None:
            if not path.is_file():
                errors.append("receipt log file is missing: %s" % log_path)
            else:
                if task_dir is not None:
                    try:
                        Path(path).resolve().relative_to(Path(task_dir).resolve())
                    except ValueError:
                        errors.append("receipt log path escapes task_dir")
                try:
                    actual = _sha256_bytes(Path(path).read_bytes())
                except OSError as exc:
                    errors.append("receipt log is unreadable: %s" % exc)
                    actual = ""
                resolved_path = str(path)
                if expected and actual and actual != expected:
                    errors.append("receipt log digest mismatch")
    claimed_artifact = str(receipt.get("artifact_sha256") or "").strip().lower()
    if artifact_path is not None:
        try:
            actual_artifact = _sha256_bytes(Path(artifact_path).read_bytes())
        except OSError:
            actual_artifact = ""
        if not actual_artifact:
            errors.append("artifact cannot be hashed: %s" % artifact_path)
        elif claimed_artifact and actual_artifact != claimed_artifact:
            errors.append("artifact digest mismatch")
    return {
        "ok": not errors,
        "errors": errors,
        "check": str(receipt.get("check") or ""),
        "cmd": cmd,
        "rc": rc,
        "log_path": log_path,
        "resolved_log_path": resolved_path,
        "log_sha256": expected,
    }


def summarize_receipts(
    receipts: Iterable[Mapping[str, Any]],
    task_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    rows = []
    errors: List[str] = []
    for receipt in receipts:
        result = validate_receipt(receipt, task_dir)
        if not result["ok"]:
            errors.extend("%s: %s" % (receipt.get("check") or "receipt", err)
                          for err in result["errors"])
        rows.append({
            "check": result.get("check", ""),
            "rc": result.get("rc"),
            "log_path": result.get("log_path", ""),
            "log_sha256": result.get("log_sha256", ""),
            "ok": result["ok"],
        })
    return {
        "ok": not errors,
        "receipt_count": len(rows),
        "receipts": rows,
        "errors": errors,
    }
