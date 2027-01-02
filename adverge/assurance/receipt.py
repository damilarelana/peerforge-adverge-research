"""Portable, self-verifying assurance receipts.

An :mod:`adverge.assurance` report is evidence *in memory*.  A receipt is
what a second person (or a second machine) can actually receive: one JSON
file that names the artifact bytes, the checker run, the toolchain pins, the
statement that was frozen and the axioms that were declared — and carries a
SHA-256 over its own known fields so a recipient can tell a byte-identical
receipt from an edited one.

Guarantees
----------
* **Portable.**  The receipt records the artifact root only by basename and
  every file by POSIX-relative path, so copying ``artifact/`` and
  ``receipt.json`` to another directory or machine does not invalidate the
  file list.  :func:`export_receipt` writes canonical, sorted-key JSON and
  :func:`import_receipt` reads it back without dropping unknown fields.
* **Self-integrity.**  ``receipt_sha256`` is the SHA-256 of the canonical JSON
  of the receipt's *known* fields (see :data:`HASHED_FIELDS`).  The timestamp
  (``created_at``), the digest itself and any unknown/extra top-level fields
  are deliberately outside that payload, so the digest is deterministic for
  the same facts and forward-compatible fields do not invalidate it.
* **Verification never upgrades a verdict.**  :func:`verify_receipt`
  reconstructs the lower of (a) the recorded verdict and (b) every verdict
  implied by the recorded/supplied evidence.  A receipt that claims ``pass``
  next to a checker exit of 1 is a mismatch; a supplied checker result weaker
  than the receipt downgrades the effective verdict and fails verification;
  a stronger one is ignored (no upgrade).
* **Artifact binding.**  :func:`verify_receipt` re-hashes the artifact tree
  and reports every missing, modified and added file plus a tree-digest
  mismatch.  It only reads: no checker runs, no network, no writes.
* **No secrets, no absolute paths.**  The host fingerprint stores
  SHA-256(hostname), the kernel release, the machine and SHA-256(machine-id) —
  never the raw hostname or machine-id — and the builder never invents a
  checker result it was not given.

Limits
------
* **Integrity is not authenticity.**  ``receipt_sha256`` catches accidental
  corruption and naive edits; anyone who can rewrite the JSON can recompute
  it.  There is no signature and no secret key here, so a receipt's
  *authorship* is not proven — publish the digest over an authenticated
  channel if that matters.
* **A same-host receipt is not cross-machine reproduction.**  The isolated
  re-check (:func:`adverge.assurance.recheck.isolated_recheck`) shares the
  kernel, CPU and installed binaries with the generator.  Only running the
  documented second-host procedure on different hardware closes that gap.
* ``created_at`` is excluded from the digest (so the payload can be
  deterministic), so the timestamp is only format-checked, not
  tamper-evident.
* The checker binary is trusted as installed; its own provenance is not
  verified here.  A clean receipt does not mean the proof is true.
* VCS metadata and compiled object files are excluded from the artifact hash
  by the shared :mod:`adverge.assurance._util` traversal rules; symlinks are
  not followed and not hashed.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import tempfile
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from . import (
    _util,
    artifact_provenance,
    proof_manifest,
    statement_fidelity,
    toolchain_manifest,
)

#: Schema id for the receipt format this module builds and verifies.
RECEIPT_SCHEMA = "adverge.assurance.receipt/1"

#: Top-level fields covered by ``receipt_sha256``.  Everything not listed here
#: (``created_at``, ``receipt_sha256`` and future extra fields) is deliberately
#: outside the hashed payload.
HASHED_FIELDS: Tuple[str, ...] = (
    "schema",
    "artifact",
    "checker",
    "verdict",
    "toolchain",
    "statement_fidelity",
    "axiom_receipts",
    "environment",
    "host_fingerprint",
    "limits",
    "warnings",
)

#: Fields a receipt must carry to be considered schema-valid.  The builder
#: always emits all of them (``statement_fidelity``/``environment`` may be
#: ``None``).
REQUIRED_FIELDS: Tuple[str, ...] = HASHED_FIELDS + ("created_at", "receipt_sha256")

#: The residual-trust statement copied into every receipt.  Deterministic, so
#: it is part of the hashed payload and cannot be edited without detection.
LIMITS: Tuple[str, ...] = (
    "a receipt proves these bytes were bound to this checker result at this "
    "moment; it does not prove the checker is correct",
    "the self-hash detects corruption, not forgery: there is no signature, so "
    "authorship is not proven",
    "a same-host receipt is reproducibility evidence, not cross-machine "
    "reproduction; a different kernel/CPU/binary install is still required",
    "bubblewrap isolation shares the host kernel; it is not a different machine",
    "the checker binary is trusted as installed; its provenance is not verified",
    "VCS metadata and compiled object files are excluded from the artifact hash",
)

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

#: Default filename used by :func:`export_receipt` when given a directory.
DEFAULT_RECEIPT_NAME = "assurance_receipt.json"


class ReceiptError(ValueError):
    """Base error for malformed receipts or invalid export requests."""


class ReceiptFormatError(ReceiptError):
    """A receipt file/object is not a JSON object or is unusable as one."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical_json(value: Any) -> str:
    """Canonical JSON for hashing and on-disk export.

    Sorted keys, no insignificant whitespace, UTF-8 output, non-JSON objects
    stringified (the builder only stores JSON primitives).
    """
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str)


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256_RE.match(value))


def canonical_payload(receipt: Mapping[str, Any]) -> Dict[str, Any]:
    """Return the subset of ``receipt`` covered by ``receipt_sha256``.

    Only :data:`HASHED_FIELDS` participate.  Unknown/extra fields and the
    timestamp are excluded, so a recipient can add transport metadata or a
    newer producer can add fields without changing the sealed payload.
    """
    return {key: receipt[key] for key in HASHED_FIELDS if key in receipt}


def compute_receipt_sha256(receipt: Mapping[str, Any]) -> str:
    """SHA-256 of the canonical payload of ``receipt``."""
    return _sha256_text(_canonical_json(canonical_payload(receipt)))


# ---------------------------------------------------------------------------
# Host fingerprint (hashes only, no secrets)
# ---------------------------------------------------------------------------

def _machine_id() -> Tuple[Optional[str], Optional[str]]:
    """Return ``(sha256(machine_id), source_path)`` without exposing the id."""
    for path in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                value = handle.read().strip()
        except OSError:
            continue
        if value:
            return _sha256_text(value), path
    return None, None


def host_fingerprint() -> Dict[str, Any]:
    """Return a stable, non-secret fingerprint of the current host.

    The hostname and machine-id are hashed; the kernel release and machine
    architecture are recorded verbatim (they are not secrets and are useful
    for comparing generating hosts).  A missing machine-id is ``None``, never
    invented.
    """
    uname = os.uname()
    machine_id_sha256, machine_id_source = _machine_id()
    return {
        "hostname_sha256": _sha256_text(uname.nodename or ""),
        "kernel": uname.release,
        "machine": uname.machine,
        "machine_id_sha256": machine_id_sha256,
        "machine_id_source": machine_id_source,
    }


# ---------------------------------------------------------------------------
# Checker evidence normalisation
# ---------------------------------------------------------------------------

def _int_or_none(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def _normalize_argv(command: Any) -> Optional[List[str]]:
    if command is None:
        return None
    try:
        return _util.normalize_command(command)
    except (ValueError, TypeError):
        if isinstance(command, (list, tuple)):
            return [str(part) for part in command]
        return [str(command)]


def _checker_from_mapping(raw: Mapping[str, Any]) -> Dict[str, Any]:
    evidence: Dict[str, Any] = dict(raw)
    # ``recheck`` reports the checker result under ``runs``; take the last
    # run's exit/output facts so a caller can pass the report directly.
    runs = evidence.get("runs")
    if isinstance(runs, list) and runs and isinstance(runs[-1], Mapping):
        last = runs[-1]
        for key in ("exit", "timed_out", "command", "available"):
            if key in last and key not in evidence:
                evidence[key] = last[key]
    # ``second_checker.compare`` nests the primary checker result.
    primary = evidence.get("primary")
    if isinstance(primary, Mapping) and "exit" not in evidence:
        for key in ("exit", "timed_out", "command", "available", "verdict"):
            if key in primary:
                evidence[key] = primary[key]
    return evidence


def _checker_record(checker: Any, verdict: str,
                    warnings: List[str]) -> Dict[str, Any]:
    """Normalise a checker result into the receipt's ``checker`` field.

    Accepts a mapping (an isolated/recheck report, a second-checker result or
    a hand-built result), a command string/argv list (identity only), or
    ``None`` (no evidence — the caller's verdict is recorded as such).
    """
    record: Dict[str, Any] = {
        "identity": "unspecified",
        "command": None,
        "argv": None,
        "argv_sha256": None,
        "exit": None,
        "verdict": None,
        "reported_verdict": None,
        "available": None,
        "timed_out": None,
        "isolation": None,
    }
    if checker is None:
        warnings.append("no checker result was supplied; the verdict is caller-supplied")
        return record
    if isinstance(checker, Mapping):
        evidence = _checker_from_mapping(checker)
        identity = (evidence.get("identity") or evidence.get("checker")
                    or evidence.get("name"))
        if identity is None:
            identity = evidence.get("command")
        if isinstance(identity, (list, tuple)):
            identity = " ".join(str(part) for part in identity)
        if identity is not None:
            record["identity"] = str(identity)
        argv = _normalize_argv(evidence.get("command", evidence.get("argv")))
        if argv:
            record["command"] = argv
            record["argv"] = argv
            record["argv_sha256"] = _sha256_text(_canonical_json(argv))
            if record["identity"] == "unspecified":
                record["identity"] = " ".join(argv)
        record["exit"] = _int_or_none(evidence.get("exit"))
        reported = evidence.get("verdict", evidence.get("status"))
        if isinstance(reported, str):
            record["reported_verdict"] = reported
            record["verdict"] = artifact_provenance.normalize_verdict(reported)
        if isinstance(evidence.get("available"), bool):
            record["available"] = evidence["available"]
        elif record["exit"] is not None:
            record["available"] = True
        if isinstance(evidence.get("timed_out"), bool):
            record["timed_out"] = evidence["timed_out"]
        isolation = evidence.get("isolation")
        if isinstance(isolation, Mapping):
            record["isolation"] = {
                str(key): isolation[key] for key in isolation
                if isinstance(isolation[key], (str, int, float, bool, type(None)))
            }
        return record

    argv = _normalize_argv(checker)
    if argv:
        record["identity"] = " ".join(argv)
        record["command"] = argv
        record["argv"] = argv
        record["argv_sha256"] = _sha256_text(_canonical_json(argv))
    warnings.append("checker command was supplied without an exit code or verdict")
    return record


# ---------------------------------------------------------------------------
# Artifact, toolchain, fidelity, receipts
# ---------------------------------------------------------------------------

def _artifact_record(root: str) -> Dict[str, Any]:
    manifest = _util.tree_manifest(root)
    files: List[Dict[str, Any]] = []
    sha_map: Dict[str, Any] = {}
    unreadable = 0
    for relative in sorted(manifest):
        digest = manifest[relative]
        if _is_sha256(digest):
            sha_map[relative] = digest
            try:
                size: Optional[int] = os.path.getsize(os.path.join(root, relative))
            except OSError:
                size = None
            files.append({"path": relative, "sha256": digest, "size": size})
        else:
            unreadable += 1
            sha_map[relative] = None
            files.append({"path": relative, "sha256": None, "size": None})
    return {
        "root_name": os.path.basename(root.rstrip(os.sep)) or ".",
        "files": files,
        "sha256": sha_map,
        "tree_sha256": _util.manifest_digest(manifest),
        "file_count": len(files),
        "unreadable_files": unreadable,
        "excluded_rule": "VCS metadata and compiled object files (see "
                         "adverge.assurance._util.WALK_EXCLUDED_DIRS / "
                         "OBJECT_SUFFIXES); symlinks are not followed",
    }


def _statement_record(root: str, main_theorem: Optional[str],
                      warnings: List[str]) -> Optional[Dict[str, Any]]:
    if main_theorem is None:
        return None
    if not isinstance(main_theorem, str) or not main_theorem.strip():
        raise TypeError("main_theorem must be a non-empty declaration name or None")
    located = statement_fidelity.find_declaration(root, main_theorem)
    if not located.get("found"):
        warnings.append("main theorem %r was not found in the artifact sources"
                        % main_theorem)
        return {
            "main_theorem": main_theorem,
            "found": False,
            "sha256": None,
            "path": None,
            "line": None,
            "candidates": 0,
        }
    frozen = statement_fidelity.freeze(located["statement_text"])
    return {
        "main_theorem": main_theorem,
        "found": True,
        "sha256": frozen["sha256"],
        "canonical_length": len(frozen["canonical"]),
        "weakening_markers": [marker["kind"] for marker in
                              frozen.get("weakening_markers") or []],
        "path": located["path"],
        "line": located["line"],
        "candidates": located.get("candidates", 1),
    }


def _axiom_receipts(root: str, receipts: Any) -> List[Dict[str, Any]]:
    """Return sorted ``#print axioms`` receipt records.

    ``receipts=None`` derives them from the artifact with
    :func:`adverge.assurance.proof_manifest.scan` (the canonical source);
    a supplied list is recorded verbatim after shape checks.
    """
    if receipts is None:
        scanned = proof_manifest.scan(root).get("axiom_receipts") or []
        records = list(scanned)
    elif isinstance(receipts, Mapping):
        records = list(receipts.get("axiom_receipts") or [])
    elif isinstance(receipts, (list, tuple)):
        records = list(receipts)
    else:
        raise TypeError("receipts must be None, a mapping or a sequence")
    normalised: List[Dict[str, Any]] = []
    for entry in records:
        if not isinstance(entry, Mapping):
            raise TypeError("each axiom receipt must be a mapping")
        normalised.append({
            "path": entry.get("path"),
            "line": entry.get("line"),
            "theorem": entry.get("theorem"),
        })
    normalised.sort(key=lambda item: (str(item.get("path") or ""),
                                      item.get("line") if isinstance(item.get("line"), int) else 0,
                                      str(item.get("theorem") or "")))
    return normalised


def _normalize_environment(environment: Any,
                           warnings: List[str]) -> Optional[Dict[str, Any]]:
    if environment is None:
        return None
    if not isinstance(environment, Mapping):
        raise TypeError("environment must be a mapping of caller-known pins or None")
    normalised: Dict[str, Any] = {}
    for key in sorted(environment, key=str):
        value = environment[key]
        if isinstance(value, (str, int, float, bool, type(None))):
            normalised[str(key)] = value
        else:
            normalised[str(key)] = str(value)
            warnings.append("environment pin %r was stringified (not a JSON scalar)" % str(key))
    return normalised


# ---------------------------------------------------------------------------
# Build / export / import
# ---------------------------------------------------------------------------

def build_receipt(
    artifact_dir: "os.PathLike[str] | str",
    checker: Any,
    verdict: Any,
    *,
    main_theorem: Optional[str] = None,
    receipts: Any = None,
    environment: Any = None,
) -> Dict[str, Any]:
    """Build a portable, self-hashing receipt for ``artifact_dir``.

    ``checker`` is the checker evidence: a mapping such as an
    :func:`adverge.assurance.recheck.isolated_recheck` report, a
    ``second_checker.compare`` result, or a hand-built mapping with
    ``identity``/``command``/``exit``/``verdict``; a command string or argv
    list is accepted as identity only; ``None`` records "no evidence".

    ``verdict`` is the caller's verdict word (``pass``, ``fail``,
    ``unavailable``, ...); it is normalised on the shared ladder and never
    upgraded.  ``main_theorem`` freezes a declaration hash when given,
    ``receipts`` overrides the axiom receipts derived from the artifact when
    given, and ``environment`` records caller-known pins (never values read
    from the process environment).

    The timestamp is ``created_at`` and is outside ``receipt_sha256``; two
    builds over the same facts therefore have the same digest.
    """
    root = os.path.abspath(os.fspath(artifact_dir))
    if not os.path.isdir(root):
        raise FileNotFoundError("artifact directory does not exist: %s" % root)
    warnings: List[str] = []
    normalized_verdict = artifact_provenance.normalize_verdict(verdict)
    if isinstance(verdict, str) and normalized_verdict != verdict.strip().lower():
        warnings.append("verdict wording %r normalised to %r"
                        % (verdict, normalized_verdict))
    artifact = _artifact_record(root)
    if artifact["file_count"] == 0:
        warnings.append("artifact contains no hashable files")
    if artifact["unreadable_files"]:
        warnings.append("%d artifact file(s) could not be hashed"
                        % artifact["unreadable_files"])
    checker_record = _checker_record(checker, normalized_verdict, warnings)
    evidence_verdict = checker_record.get("verdict")
    if evidence_verdict is not None:
        caller_rank = artifact_provenance.VERDICT_RANK.get(normalized_verdict, 0)
        evidence_rank = artifact_provenance.VERDICT_RANK.get(evidence_verdict, 0)
        if caller_rank > evidence_rank:
            warnings.append("caller verdict %r is stronger than the checker "
                            "result %r; verification will report a contradiction"
                            % (normalized_verdict, evidence_verdict))
        elif caller_rank < evidence_rank:
            warnings.append("caller verdict %r is weaker than the checker result "
                            "%r; the receipt keeps the weaker verdict"
                            % (normalized_verdict, evidence_verdict))
    receipt: Dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "created_at": _utc_now(),
        "artifact": artifact,
        "checker": checker_record,
        "verdict": normalized_verdict,
        "toolchain": toolchain_manifest.record(root),
        "statement_fidelity": _statement_record(root, main_theorem, warnings),
        "axiom_receipts": _axiom_receipts(root, receipts),
        "environment": _normalize_environment(environment, warnings),
        "host_fingerprint": host_fingerprint(),
        "limits": list(LIMITS),
        "warnings": sorted(warnings),
    }
    receipt["receipt_sha256"] = compute_receipt_sha256(receipt)
    return receipt


def export_receipt(
    receipt: "Mapping[str, Any]",
    destination: "os.PathLike[str] | str",
) -> str:
    """Write ``receipt`` as canonical JSON; return the file path written.

    ``destination`` may be a file path or an existing directory (in which case
    :data:`DEFAULT_RECEIPT_NAME` is used).  Unknown/extra top-level fields are
    preserved verbatim.  A receipt whose ``receipt_sha256`` does not match its
    payload is refused: exporting a known-bad receipt would launder it.
    """
    if not isinstance(receipt, Mapping):
        raise ReceiptFormatError("receipt must be a mapping")
    recorded = receipt.get("receipt_sha256")
    if recorded is not None and recorded != compute_receipt_sha256(receipt):
        raise ReceiptError("refusing to export a receipt whose receipt_sha256 "
                           "does not match its canonical payload")
    target = os.fspath(destination)
    if os.path.isdir(target) or target.endswith(os.sep):
        target = os.path.join(target, DEFAULT_RECEIPT_NAME)
    parent = os.path.dirname(os.path.abspath(target))
    if not os.path.isdir(parent):
        raise FileNotFoundError("destination directory does not exist: %s" % parent)
    data = json.dumps(dict(receipt), indent=2, sort_keys=True,
                      ensure_ascii=False, default=str) + "\n"
    handle, temporary = tempfile.mkstemp(prefix=".assurance-receipt-", dir=parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return target


def import_receipt(path: "os.PathLike[str] | str") -> Dict[str, Any]:
    """Read a receipt JSON file, preserving every field (known or not)."""
    source = os.fspath(path)
    try:
        with open(source, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError:
        raise
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ReceiptFormatError("receipt is not valid JSON: %s" % exc) from exc
    if not isinstance(data, dict):
        raise ReceiptFormatError("receipt JSON must be an object")
    return data


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def _mismatch(kind: str, detail: str, path: Optional[str] = None) -> Dict[str, Any]:
    entry: Dict[str, Any] = {"kind": kind, "detail": detail}
    if path is not None:
        entry["path"] = path
    return entry


def _schema_mismatches(receipt: Mapping[str, Any]) -> List[Dict[str, Any]]:
    mismatches: List[Dict[str, Any]] = []
    schema = receipt.get("schema")
    if schema is None:
        mismatches.append(_mismatch("schema-missing", "receipt has no 'schema' field"))
    elif schema != RECEIPT_SCHEMA:
        mismatches.append(_mismatch(
            "schema-unsupported",
            "receipt schema %r is not %r; refusing to verify an unknown format"
            % (schema, RECEIPT_SCHEMA)))
    for field in REQUIRED_FIELDS:
        if field not in receipt:
            mismatches.append(_mismatch("missing-field",
                                        "receipt is missing required field %r" % field))
    created_at = receipt.get("created_at")
    if "created_at" in receipt:
        if not isinstance(created_at, str):
            mismatches.append(_mismatch("timestamp-invalid",
                                        "'created_at' is not a string"))
        else:
            try:
                datetime.datetime.fromisoformat(created_at)
            except ValueError:
                mismatches.append(_mismatch(
                    "timestamp-invalid",
                    "'created_at' is not an ISO-8601 timestamp"))
    artifact = receipt.get("artifact")
    if not isinstance(artifact, Mapping):
        mismatches.append(_mismatch("malformed-field", "'artifact' is not an object"))
    else:
        files = artifact.get("files")
        sha_map = artifact.get("sha256")
        tree_sha = artifact.get("tree_sha256")
        if not isinstance(files, list):
            mismatches.append(_mismatch("malformed-field",
                                        "'artifact.files' is not a list"))
        if not isinstance(sha_map, Mapping):
            mismatches.append(_mismatch("malformed-field",
                                        "'artifact.sha256' is not an object"))
        if not _is_sha256(tree_sha):
            mismatches.append(_mismatch("invalid-hash",
                                        "'artifact.tree_sha256' is not a sha256"))
    checker = receipt.get("checker")
    if checker is not None and not isinstance(checker, Mapping):
        mismatches.append(_mismatch("malformed-field", "'checker' is not an object"))
    if not isinstance(receipt.get("verdict"), str):
        mismatches.append(_mismatch("malformed-field", "'verdict' is not a string"))
    for field in ("toolchain", "host_fingerprint"):
        if field in receipt and not isinstance(receipt.get(field), Mapping):
            mismatches.append(_mismatch("malformed-field", "%r is not an object" % field))
    finite = receipt.get("statement_fidelity")
    if finite is not None and not isinstance(finite, Mapping):
        mismatches.append(_mismatch("malformed-field",
                                    "'statement_fidelity' is not an object or null"))
    if "axiom_receipts" in receipt and not isinstance(receipt.get("axiom_receipts"), list):
        mismatches.append(_mismatch("malformed-field", "'axiom_receipts' is not a list"))
    env = receipt.get("environment")
    if env is not None and not isinstance(env, Mapping):
        mismatches.append(_mismatch("malformed-field",
                                    "'environment' is not an object or null"))
    if "limits" in receipt and not isinstance(receipt.get("limits"), list):
        mismatches.append(_mismatch("malformed-field", "'limits' is not a list"))
    if "warnings" in receipt and not isinstance(receipt.get("warnings"), list):
        mismatches.append(_mismatch("malformed-field", "'warnings' is not a list"))
    recorded_sha = receipt.get("receipt_sha256")
    if recorded_sha is not None and not _is_sha256(recorded_sha):
        mismatches.append(_mismatch("invalid-hash",
                                    "'receipt_sha256' is not a sha256"))
    return mismatches


def _artifact_mismatches(receipt: Mapping[str, Any],
                         artifact_dir: "os.PathLike[str] | str",
                         result: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Re-hash ``artifact_dir`` against the receipt's recorded file list."""
    mismatches: List[Dict[str, Any]] = []
    root = os.path.abspath(os.fspath(artifact_dir))
    result["artifact_checked"] = True
    result["artifact_root_name"] = os.path.basename(root.rstrip(os.sep)) or "."
    if not os.path.isdir(root):
        mismatches.append(_mismatch("artifact-dir-missing",
                                    "artifact directory does not exist"))
        result["artifact"] = {"checked": 0, "missing": [], "modified": [],
                              "added": [], "tree_sha256_recorded": None,
                              "tree_sha256_observed": None}
        return mismatches
    artifact = receipt.get("artifact") if isinstance(receipt.get("artifact"), Mapping) else {}
    recorded_files = artifact.get("files") or []
    expected: Dict[str, Optional[str]] = {}
    for entry in recorded_files:
        if not isinstance(entry, Mapping) or not isinstance(entry.get("path"), str):
            mismatches.append(_mismatch("malformed-artifact-entry",
                                        "artifact file entry has no path"))
            continue
        path = entry["path"].replace(os.sep, "/")
        digest = entry.get("sha256")
        if digest is not None and not _is_sha256(digest):
            mismatches.append(_mismatch("invalid-hash",
                                        "recorded hash is not a sha256", path))
        expected[path] = digest if isinstance(digest, str) else None
    recorded_tree = artifact.get("tree_sha256")
    observed_manifest = _util.tree_manifest(root)
    observed_tree = _util.manifest_digest(observed_manifest)
    missing: List[str] = []
    modified: List[str] = []
    added: List[str] = []
    for relative in sorted(expected):
        if relative not in observed_manifest:
            missing.append(relative)
            mismatches.append(_mismatch("missing",
                                        "artifact file is missing", relative))
            continue
        observed = observed_manifest[relative]
        if expected[relative] is None or observed != expected[relative]:
            modified.append(relative)
            mismatches.append(_mismatch("modified",
                                        "artifact file content changed", relative))
    for relative in sorted(observed_manifest):
        if relative not in expected:
            added.append(relative)
            mismatches.append(_mismatch("added",
                                        "artifact has a file the receipt does not list",
                                        relative))
    if _is_sha256(recorded_tree):
        if observed_tree != recorded_tree:
            mismatches.append(_mismatch(
                "tree-digest-mismatch",
                "artifact tree sha256 %r does not match recorded %r"
                % (observed_tree, recorded_tree)))
    result["artifact"] = {
        "checked": len(expected),
        "observed": len(observed_manifest),
        "missing": missing,
        "modified": modified,
        "added": added,
        "tree_sha256_recorded": recorded_tree,
        "tree_sha256_observed": observed_tree,
    }
    return mismatches


def _verdict_rank(value: Any) -> int:
    return artifact_provenance.VERDICT_RANK.get(
        artifact_provenance.normalize_verdict(value), 0)


def _evidence_mismatches(receipt: Mapping[str, Any],
                         result: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Check the receipt's own verdict against its recorded checker evidence."""
    mismatches: List[Dict[str, Any]] = []
    recorded = artifact_provenance.normalize_verdict(receipt.get("verdict"))
    checker = receipt.get("checker") if isinstance(receipt.get("checker"), Mapping) else {}
    checker_verdict = checker.get("verdict")
    evidence: Dict[str, Any] = {
        "recorded_verdict": recorded,
        "checker_verdict": (artifact_provenance.normalize_verdict(checker_verdict)
                            if checker_verdict is not None else None),
        "checker_exit": checker.get("exit"),
        "consistent": None,
        "reasons": [],
    }
    effective = recorded
    if evidence["checker_verdict"] is not None:
        if _verdict_rank(effective) > _verdict_rank(evidence["checker_verdict"]):
            mismatches.append(_mismatch(
                "verdict-contradicts-checker",
                "receipt verdict %r is stronger than the recorded checker "
                "verdict %r" % (recorded, evidence["checker_verdict"])))
            effective = _weaker(effective, evidence["checker_verdict"])
        elif _verdict_rank(effective) < _verdict_rank(evidence["checker_verdict"]):
            evidence["reasons"].append(
                "receipt verdict is weaker than the checker verdict (conservative)")
    exit_code = checker.get("exit")
    if isinstance(exit_code, int) and not isinstance(exit_code, bool):
        if exit_code != 0 and _verdict_rank(recorded) >= _verdict_rank("pass"):
            mismatches.append(_mismatch(
                "verdict-contradicts-exit",
                "receipt verdict %r contradicts checker exit %d"
                % (recorded, exit_code)))
            effective = _weaker(effective, "fail")
    for key, label in (("argv_sha256", "argv"),):
        recorded_hash = checker.get(key)
        argv = checker.get("argv")
        if recorded_hash is not None and _is_sha256(recorded_hash) and isinstance(argv, list):
            observed = _sha256_text(_canonical_json(argv))
            if observed != recorded_hash:
                mismatches.append(_mismatch(
                    "checker-argv-hash-mismatch",
                    "recorded checker %s hash does not match the recorded argv" % label))
    evidence["consistent"] = not any(
        entry["kind"].startswith("verdict-contradicts") for entry in mismatches)
    result["evidence"] = evidence
    result["_effective_verdict"] = effective
    return mismatches


def _supplied_checker_mismatches(receipt: Mapping[str, Any],
                                 checker: Any,
                                 result: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Re-check a freshly supplied checker result against the receipt."""
    mismatches: List[Dict[str, Any]] = []
    recorded = artifact_provenance.normalize_verdict(receipt.get("verdict"))
    warnings: List[str] = []
    supplied = _checker_record(checker, recorded, warnings)
    supplied_verdict = supplied.get("verdict")
    result["checker_checked"] = True
    result["supplied_checker"] = {
        "identity": supplied.get("identity"),
        "argv_sha256": supplied.get("argv_sha256"),
        "exit": supplied.get("exit"),
        "verdict": supplied_verdict,
    }
    if supplied_verdict is not None:
        if _verdict_rank(supplied_verdict) < _verdict_rank(recorded):
            mismatches.append(_mismatch(
                "supplied-checker-weaker",
                "supplied checker verdict %r is weaker than the receipt verdict "
                "%r; the effective verdict is downgraded"
                % (supplied_verdict, recorded)))
            result["_effective_verdict"] = _weaker(
                result.get("_effective_verdict") or recorded, supplied_verdict)
        elif _verdict_rank(supplied_verdict) > _verdict_rank(recorded):
            result["warnings"].append(
                "supplied checker verdict %r is stronger than the receipt verdict "
                "%r; the receipt verdict is retained (no upgrade)"
                % (supplied_verdict, recorded))
    recorded_checker = (receipt.get("checker")
                        if isinstance(receipt.get("checker"), Mapping) else {})
    recorded_exit = recorded_checker.get("exit")
    supplied_exit = supplied.get("exit")
    if (isinstance(recorded_exit, int) and isinstance(supplied_exit, int)
            and not isinstance(recorded_exit, bool)
            and not isinstance(supplied_exit, bool)
            and recorded_exit != supplied_exit):
        mismatches.append(_mismatch(
            "checker-exit-mismatch",
            "supplied checker exit %d does not match the recorded exit %d"
            % (supplied_exit, recorded_exit)))
    recorded_argv_sha = recorded_checker.get("argv_sha256")
    supplied_argv_sha = supplied.get("argv_sha256")
    if (isinstance(recorded_argv_sha, str) and isinstance(supplied_argv_sha, str)
            and recorded_argv_sha != supplied_argv_sha):
        mismatches.append(_mismatch(
            "checker-command-mismatch",
            "supplied checker command does not match the receipt's argv hash"))
    recorded_identity = recorded_checker.get("identity")
    if (isinstance(recorded_identity, str)
            and recorded_identity not in ("", "unspecified")
            and supplied.get("identity") not in (None, "unspecified")
            and supplied.get("identity") != recorded_identity):
        mismatches.append(_mismatch(
            "checker-identity-mismatch",
            "supplied checker identity %r does not match the receipt's %r"
            % (supplied.get("identity"), recorded_identity)))
    return mismatches


def _host_comparison(receipt: Mapping[str, Any]) -> Dict[str, Any]:
    recorded = receipt.get("host_fingerprint")
    recorded = recorded if isinstance(recorded, Mapping) else {}
    current = host_fingerprint()
    same_hostname = (recorded.get("hostname_sha256") == current["hostname_sha256"])
    same_machine_id: Optional[bool] = None
    if isinstance(recorded.get("machine_id_sha256"), str) and current["machine_id_sha256"]:
        same_machine_id = recorded["machine_id_sha256"] == current["machine_id_sha256"]
    return {
        "recorded": {
            "hostname_sha256": recorded.get("hostname_sha256"),
            "kernel": recorded.get("kernel"),
            "machine": recorded.get("machine"),
            "machine_id_sha256": recorded.get("machine_id_sha256"),
        },
        "current": {
            "hostname_sha256": current["hostname_sha256"],
            "kernel": current["kernel"],
            "machine": current["machine"],
            "machine_id_sha256": current["machine_id_sha256"],
        },
        "same_hostname": same_hostname,
        "same_machine_id": same_machine_id,
        "same_host": bool(same_hostname and (same_machine_id is not False)),
    }


def verify_receipt(
    path: "os.PathLike[str] | str | Mapping[str, Any]",
    artifact_dir: "os.PathLike[str] | str | None" = None,
    *,
    checker: Any = None,
    claimed_verdict: Any = None,
) -> Dict[str, Any]:
    """Verify a receipt, optionally re-hashing the artifact and checker evidence.

    ``path`` is a receipt file or an already-loaded receipt mapping.
    ``artifact_dir`` is the directory to re-hash; when omitted the artifact is
    *not* checked and ``artifact_checked`` is false (self-integrity only).
    ``checker`` is an optional fresh checker result to compare with the
    recorded evidence; ``claimed_verdict`` is an optional verdict the caller
    wants to claim — it may weaken the receipt verdict but never strengthen it.

    Returns ``{ok, mismatches, ...}``.  ``mismatches`` is a list of
    ``{kind, detail[, path]}``; ``ok`` is true only when it is empty.  The
    result's ``verdict`` is the effective verdict (the recorded verdict,
    downgraded by weaker evidence, never upgraded).
    """
    result: Dict[str, Any] = {
        "ok": False,
        "mismatches": [],
        "warnings": [],
        "schema": None,
        "receipt_sha256": None,
        "observed_receipt_sha256": None,
        "self_hash_ok": None,
        "schema_ok": None,
        "artifact_checked": False,
        "checker_checked": False,
        "verdict": None,
        "recorded_verdict": None,
        "downgraded": False,
        "upgrade_attempt": False,
        "host": None,
        "artifact": None,
        "evidence": None,
        "_effective_verdict": None,
    }
    if isinstance(path, Mapping):
        receipt: Dict[str, Any] = dict(path)
    else:
        source = os.fspath(path)
        if not os.path.isfile(source):
            result["mismatches"] = [_mismatch(
                "receipt-file-missing", "receipt file does not exist")]
            return _finalize_verify(result)
        try:
            receipt = import_receipt(source)
        except ReceiptFormatError as exc:
            result["mismatches"] = [_mismatch("invalid-json", str(exc))]
            return _finalize_verify(result)
        except OSError as exc:
            result["mismatches"] = [_mismatch("receipt-unreadable", str(exc))]
            return _finalize_verify(result)

    schema_mismatches = _schema_mismatches(receipt)
    result["mismatches"].extend(schema_mismatches)
    result["schema"] = receipt.get("schema")
    result["schema_ok"] = not schema_mismatches
    recorded_sha = receipt.get("receipt_sha256")
    result["receipt_sha256"] = recorded_sha
    observed_sha = compute_receipt_sha256(receipt)
    result["observed_receipt_sha256"] = observed_sha
    if recorded_sha is None:
        result["self_hash_ok"] = False
        result["mismatches"].append(_mismatch(
            "self-hash-missing", "receipt has no 'receipt_sha256' field"))
    elif recorded_sha != observed_sha:
        result["self_hash_ok"] = False
        result["mismatches"].append(_mismatch(
            "self-hash-mismatch",
            "receipt_sha256 does not match the canonical payload"))
    else:
        result["self_hash_ok"] = True

    result["recorded_verdict"] = artifact_provenance.normalize_verdict(
        receipt.get("verdict"))
    result["_effective_verdict"] = result["recorded_verdict"]

    if artifact_dir is not None:
        try:
            result["mismatches"].extend(
                _artifact_mismatches(receipt, artifact_dir, result))
        except OSError as exc:
            result["mismatches"].append(_mismatch(
                "artifact-unreadable", "cannot read artifact directory: %s" % exc))
            result["artifact_checked"] = True
    else:
        result["warnings"].append(
            "artifact was not supplied; only receipt self-integrity was checked")

    result["mismatches"].extend(_evidence_mismatches(receipt, result))
    if checker is not None:
        result["mismatches"].extend(
            _supplied_checker_mismatches(receipt, checker, result))
    if claimed_verdict is not None:
        claimed = artifact_provenance.normalize_verdict(claimed_verdict)
        recorded_rank = _verdict_rank(result["recorded_verdict"])
        claimed_rank = _verdict_rank(claimed)
        if claimed_rank > recorded_rank:
            result["upgrade_attempt"] = True
            result["mismatches"].append(_mismatch(
                "refused-verdict-upgrade",
                "refusing to verify a claimed verdict %r stronger than the "
                "recorded verdict %r" % (claimed, result["recorded_verdict"])))
        elif claimed_rank < recorded_rank:
            result["downgraded"] = True
            result["_effective_verdict"] = _weaker(
                result["_effective_verdict"] or result["recorded_verdict"], claimed)
    result["host"] = _host_comparison(receipt)
    if result["host"]["same_host"]:
        result["warnings"].append(
            "receipt was generated on this host; a same-host receipt is not "
            "cross-machine reproduction")
    else:
        result["warnings"].append(
            "receipt was generated on a different host: this is second-host "
            "evidence only if the artifact bytes matched")
    return _finalize_verify(result)


def _weaker(current: Any, candidate: Any) -> str:
    """Return the lower-ranked of two verdict words (ties keep ``current``)."""
    current_word = artifact_provenance.normalize_verdict(current)
    candidate_word = artifact_provenance.normalize_verdict(candidate)
    if _verdict_rank(candidate_word) < _verdict_rank(current_word):
        return candidate_word
    return current_word


def _finalize_verify(result: Dict[str, Any]) -> Dict[str, Any]:
    effective = result.get("_effective_verdict")
    if effective is None:
        effective = artifact_provenance.normalize_verdict(
            result.get("recorded_verdict"))
    result["verdict"] = effective
    result["ok"] = not result["mismatches"]
    result.pop("_effective_verdict", None)
    return result


def verify_summary(result: Mapping[str, Any]) -> str:
    """Short human summary for the CLI; no absolute paths and no secrets."""
    lines: List[str] = []
    lines.append("schema:        %s" % (result.get("schema") or "<none>"))
    if result.get("self_hash_ok"):
        lines.append("self-integrity: OK (%s)" % str(result.get("observed_receipt_sha256"))[:16])
    elif result.get("self_hash_ok") is False:
        lines.append("self-integrity: FAILED")
    else:
        lines.append("self-integrity: not checked")
    artifact = result.get("artifact")
    if result.get("artifact_checked") and isinstance(artifact, Mapping):
        lines.append(
            "artifact:      %d file(s) checked, tree sha256 %s%s"
            % (artifact.get("checked") or 0,
               str(artifact.get("tree_sha256_recorded") or "<none>")[:16],
               "" if result.get("ok") else " (MISMATCH)"))
    else:
        lines.append("artifact:      not checked (pass --artifact-dir to re-hash)")
    evidence = result.get("evidence")
    if isinstance(evidence, Mapping):
        lines.append("verdict:       %s (recorded checker exit %r, checker verdict %r)"
                     % (result.get("verdict"),
                        evidence.get("checker_exit"),
                        evidence.get("checker_verdict")))
    else:
        lines.append("verdict:       %s" % (result.get("verdict"),))
    host = result.get("host")
    if isinstance(host, Mapping):
        recorded = host.get("recorded") or {}
        lines.append("host:          generated on %s host (kernel %s)"
                     % ("this" if host.get("same_host") else "a different",
                        recorded.get("kernel") or "<unrecorded>"))
    if result.get("ok"):
        lines.append("result:        OK")
    else:
        lines.append("result:        MISMATCH (%d)" % len(result.get("mismatches") or []))
        for entry in result.get("mismatches") or []:
            path = " [%s]" % entry["path"] if entry.get("path") else ""
            lines.append("  - %s%s: %s" % (entry.get("kind"), path, entry.get("detail")))
    for warning in result.get("warnings") or []:
        lines.append("note:          %s" % warning)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _read_checker_file(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ReceiptFormatError("checker result JSON must be an object")
    return data


def _default_artifact_dir(receipt: Mapping[str, Any],
                          receipt_path: str) -> Optional[str]:
    """Use ``<receipt dir>/<root_name>`` when it exists, else ``None``."""
    artifact = receipt.get("artifact")
    if not isinstance(artifact, Mapping):
        return None
    root_name = artifact.get("root_name")
    if not isinstance(root_name, str) or not root_name.strip():
        return None
    candidate = os.path.join(os.path.dirname(os.path.abspath(receipt_path)), root_name)
    return candidate if os.path.isdir(candidate) else None


def main(argv: Optional[Sequence[str]] = None) -> int:
    """``python3 -m adverge.assurance.receipt verify <receipt.json>``.

    Exit codes: ``0`` receipt verified, ``1`` mismatch, ``2`` usage/IO error.
    The human summary prints only basenames, relative artifact paths and
    hashes; ``--json`` prints the verification result.  Nothing secret is
    read or printed.
    """
    parser = argparse.ArgumentParser(
        prog="python3 -m adverge.assurance.receipt",
        description="Build/verify portable assurance receipts (stdlib only, no network).")
    subparsers = parser.add_subparsers(dest="command")
    verify_parser = subparsers.add_parser(
        "verify", help="verify a receipt and optionally re-hash its artifact")
    verify_parser.add_argument("receipt", help="receipt JSON file to verify")
    verify_parser.add_argument(
        "--artifact-dir",
        help="artifact directory to re-hash; defaults to a sibling directory "
             "named like the receipt's recorded root, when present")
    verify_parser.add_argument(
        "--checker-result", help="JSON file with a fresh checker result to compare")
    verify_parser.add_argument(
        "--claimed-verdict",
        help="a verdict the caller wants to claim (may weaken, never strengthen)")
    verify_parser.add_argument("--json", action="store_true",
                               help="print the full verification result as JSON")
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:  # argparse exits 2 on usage errors, 0 on --help
        return int(exc.code or 0)
    if args.command != "verify":
        parser.print_usage(sys.stderr)
        print("usage error: a subcommand is required (verify)", file=sys.stderr)
        return 2
    if not os.path.isfile(args.receipt):
        print("usage error: receipt file does not exist: %s"
              % os.path.basename(args.receipt), file=sys.stderr)
        return 2
    try:
        receipt = import_receipt(args.receipt)
    except ReceiptFormatError as exc:
        print("mismatch: %s" % exc, file=sys.stderr)
        return 1
    except OSError as exc:
        print("usage error: cannot read receipt: %s" % exc, file=sys.stderr)
        return 2
    artifact_dir = args.artifact_dir
    if artifact_dir is not None and not os.path.isdir(artifact_dir):
        print("usage error: --artifact-dir is not a directory: %s"
              % os.path.basename(artifact_dir.rstrip(os.sep)), file=sys.stderr)
        return 2
    if artifact_dir is None:
        artifact_dir = _default_artifact_dir(receipt, args.receipt)
    checker = None
    if args.checker_result:
        try:
            checker = _read_checker_file(args.checker_result)
        except (OSError, json.JSONDecodeError, ReceiptFormatError) as exc:
            print("usage error: cannot read --checker-result: %s" % exc, file=sys.stderr)
            return 2
    result = verify_receipt(receipt, artifact_dir,
                            checker=checker, claimed_verdict=args.claimed_verdict)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False,
                         default=str))
    else:
        print(verify_summary(result))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
