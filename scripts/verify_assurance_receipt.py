#!/usr/bin/env python3
"""Standalone verifier for a portable PeerForge assurance receipt.

Copy this one file to a second machine, together with the artifact directory
and its ``assurance_receipt.json``, and run it there.  It imports **only the
Python standard library** and never imports the PeerForge repository, so the
second host does not need the checkout (or the same Python environment).

What it checks
--------------
1. The receipt is a JSON object with the expected schema and required fields.
2. ``receipt_sha256`` still matches the SHA-256 of the receipt's canonical
   known payload (so the receipt was not accidentally edited in transit).
3. When ``--artifact-dir`` is supplied (or a sibling directory named like the
   receipt's recorded artifact root exists), every recorded file is re-hashed
   and compared: missing, modified and added files are reported, and the
   artifact tree SHA-256 is compared with the recorded value.
4. The receipt's own verdict is checked against its recorded checker evidence
   (checker exit code / checker verdict); a receipt claiming ``pass`` next to
   a failing checker is a mismatch.
5. With ``--checker-result``, a fresh checker result is compared with the
   recorded evidence: a weaker verdict downgrades the effective verdict, a
   stronger one is ignored (never upgraded), and exit/identity/argv-hash
   mismatches are reported.
6. ``--claimed-verdict`` may weaken the effective verdict; claiming a stronger
   one is refused as an upgrade attempt.

Exit codes
----------
``0``  receipt verified (all performed checks passed)
``1``  verification mismatch (including unreadable/invalid receipt JSON)
``2``  usage or I/O error (missing receipt file, bad arguments, missing
       ``--artifact-dir`` directory, unreadable checker-result file)

What is proven, and what is not
-------------------------------
* A sha256 match proves the artifact bytes are the ones the receipt bound and
  that the receipt JSON was not corrupted.  It does **not** prove authorship:
  there is no signature, so anyone who rewrites the receipt can recompute the
  hash.  Publish the receipt digest over an authenticated channel if
  authorship matters.
* ``--artifact-dir`` re-hashing proves the copied bytes match.  It does not
  prove the checker is correct, the statement is the intended theorem, or the
  proof is true.
* Running this on a different host from the one recorded in
  ``host_fingerprint`` (reported as "different host") makes the result
  *second-host* evidence, but only for the bytes that matched.  Nothing here
  executes the checker; run the checker yourself and compare its exit code
  and verdict with the recorded ones (``--checker-result``).
* VCS metadata and compiled object files are excluded from the artifact hash;
  symlinks are not followed and not hashed, matching the receipt builder.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shlex
import sys
from typing import Any, Dict, List, Mapping, Optional, Tuple

SCHEMA = "adverge.assurance.receipt/1"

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
REQUIRED_FIELDS = HASHED_FIELDS + ("created_at", "receipt_sha256")

WALK_EXCLUDED_DIRS = frozenset({
    ".git", ".hg", ".svn", ".lake", "_build", "target", "node_modules",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".tox", ".venv", "venv",
})
OBJECT_SUFFIXES = (
    ".olean", ".ilean", ".o", ".a", ".so", ".dylib", ".dll",
    ".vo", ".vok", ".vos", ".vio", ".glob", ".aux", ".pyc", ".pyo",
)
DEFAULT_RECEIPT_NAME = "assurance_receipt.json"
MAX_BYTES = 4_000_000

VERDICT_RANK = {
    "unverified": 0,
    "tampered": 0,
    "fail": 0,
    "unavailable": 1,
    "unknown": 1,
    "partial": 2,
    "pass": 3,
}
_PASS_WORDS = frozenset({
    "pass", "passed", "ok", "verified", "clean", "success", "succeeded",
    "valid", "validated", "proved", "agreed_pass", "accepted",
})
_FAIL_WORDS = frozenset({
    "fail", "failed", "failure", "error", "rejected", "invalid", "refuted",
    "disagreement", "agreed_fail", "mismatch",
})
_UNAVAILABLE_WORDS = frozenset({"unavailable", "missing", "not_installed", "absent"})
_UNVERIFIED_WORDS = frozenset({"unverified", "unknown", "", "none", "inconclusive"})

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


# ---------------------------------------------------------------------------
# Canonical hashing / manifests (byte-identical to the builder's helpers)
# ---------------------------------------------------------------------------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str)


def canonical_payload(receipt: Mapping[str, Any]) -> Dict[str, Any]:
    return {key: receipt[key] for key in HASHED_FIELDS if key in receipt}


def compute_receipt_sha256(receipt: Mapping[str, Any]) -> str:
    return sha256_text(canonical_json(canonical_payload(receipt)))


def digest_file_set(entries: List[Tuple[str, str]]) -> str:
    lines = sorted("%s\0%s" % (path.replace(os.sep, "/"), digest)
                   for path, digest in entries)
    return sha256_text("\n".join(lines))


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_manifest(root: str) -> Dict[str, str]:
    """Hash every regular, non-symlinked file under ``root`` (sorted keys)."""
    root_real = os.path.realpath(root)
    manifest: Dict[str, str] = {}
    if not os.path.isdir(root_real):
        return manifest
    for current, dirnames, filenames in os.walk(root_real, followlinks=False):
        dirnames[:] = sorted(
            name for name in dirnames
            if name not in WALK_EXCLUDED_DIRS
            and not os.path.islink(os.path.join(current, name)))
        for name in sorted(filenames):
            if name.endswith(OBJECT_SUFFIXES):
                continue
            full = os.path.join(current, name)
            if os.path.islink(full):
                continue
            real = os.path.realpath(full)
            if os.path.commonpath([root_real, real]) != root_real:
                continue
            relative = os.path.relpath(real, root_real).replace(os.sep, "/")
            try:
                manifest[relative] = sha256_file(real)
            except OSError:
                manifest[relative] = "unreadable"
    return dict(sorted(manifest.items()))


def manifest_digest(manifest: Mapping[str, str]) -> str:
    return digest_file_set(list(manifest.items()))


def is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256_RE.match(value))


def normalize_verdict(value: Any) -> str:
    if not isinstance(value, str):
        return "unknown"
    token = value.strip().lower().replace("-", "_").replace(" ", "_")
    if token in _PASS_WORDS:
        return "pass"
    if token in _FAIL_WORDS:
        return "fail"
    if token in _UNAVAILABLE_WORDS:
        return "unavailable"
    if token in _UNVERIFIED_WORDS:
        return "unverified"
    if token in VERDICT_RANK:
        return token
    return "unknown"


def verdict_rank(value: Any) -> int:
    return VERDICT_RANK.get(normalize_verdict(value), 0)


def weaker(current: Any, candidate: Any) -> str:
    current_word = normalize_verdict(current)
    candidate_word = normalize_verdict(candidate)
    if verdict_rank(candidate_word) < verdict_rank(current_word):
        return candidate_word
    return current_word


# ---------------------------------------------------------------------------
# Host fingerprint (hashes only, no secrets)
# ---------------------------------------------------------------------------

def _machine_id() -> Tuple[Optional[str], Optional[str]]:
    for path in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                value = handle.read().strip()
        except OSError:
            continue
        if value:
            return sha256_text(value), path
    return None, None


def host_fingerprint() -> Dict[str, Any]:
    uname = os.uname()
    machine_id_sha256, machine_id_source = _machine_id()
    return {
        "hostname_sha256": sha256_text(uname.nodename or ""),
        "kernel": uname.release,
        "machine": uname.machine,
        "machine_id_sha256": machine_id_sha256,
        "machine_id_source": machine_id_source,
    }


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def _mismatch(kind: str, detail: str, path: Optional[str] = None) -> Dict[str, Any]:
    entry: Dict[str, Any] = {"kind": kind, "detail": detail}
    if path is not None:
        entry["path"] = path
    return entry


def schema_mismatches(receipt: Mapping[str, Any]) -> List[Dict[str, Any]]:
    mismatches: List[Dict[str, Any]] = []
    schema = receipt.get("schema")
    if schema is None:
        mismatches.append(_mismatch("schema-missing", "receipt has no 'schema' field"))
    elif schema != SCHEMA:
        mismatches.append(_mismatch(
            "schema-unsupported",
            "receipt schema %r is not %r" % (schema, SCHEMA)))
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
                mismatches.append(_mismatch("timestamp-invalid",
                                            "'created_at' is not ISO-8601"))
    artifact = receipt.get("artifact")
    if not isinstance(artifact, Mapping):
        mismatches.append(_mismatch("malformed-field", "'artifact' is not an object"))
    else:
        if not isinstance(artifact.get("files"), list):
            mismatches.append(_mismatch("malformed-field",
                                        "'artifact.files' is not a list"))
        if not isinstance(artifact.get("sha256"), Mapping):
            mismatches.append(_mismatch("malformed-field",
                                        "'artifact.sha256' is not an object"))
        if not is_sha256(artifact.get("tree_sha256")):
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
    fidelity = receipt.get("statement_fidelity")
    if fidelity is not None and not isinstance(fidelity, Mapping):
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
    if recorded_sha is not None and not is_sha256(recorded_sha):
        mismatches.append(_mismatch("invalid-hash",
                                    "'receipt_sha256' is not a sha256"))
    return mismatches


def artifact_mismatches(receipt: Mapping[str, Any], artifact_dir: str,
                        result: Dict[str, Any]) -> List[Dict[str, Any]]:
    mismatches: List[Dict[str, Any]] = []
    root = os.path.abspath(artifact_dir)
    result["artifact_checked"] = True
    result["artifact_root_name"] = os.path.basename(root.rstrip(os.sep)) or "."
    if not os.path.isdir(root):
        mismatches.append(_mismatch("artifact-dir-missing",
                                    "artifact directory does not exist"))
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
        if digest is not None and not is_sha256(digest):
            mismatches.append(_mismatch("invalid-hash",
                                        "recorded hash is not a sha256", path))
        expected[path] = digest if isinstance(digest, str) else None
    observed_manifest = tree_manifest(root)
    observed_tree = manifest_digest(observed_manifest)
    missing: List[str] = []
    modified: List[str] = []
    added: List[str] = []
    for relative in sorted(expected):
        if relative not in observed_manifest:
            missing.append(relative)
            mismatches.append(_mismatch("missing", "artifact file is missing", relative))
        elif expected[relative] is None or observed_manifest[relative] != expected[relative]:
            modified.append(relative)
            mismatches.append(_mismatch("modified", "artifact file content changed", relative))
    for relative in sorted(observed_manifest):
        if relative not in expected:
            added.append(relative)
            mismatches.append(_mismatch(
                "added", "artifact has a file the receipt does not list", relative))
    recorded_tree = artifact.get("tree_sha256")
    if is_sha256(recorded_tree) and observed_tree != recorded_tree:
        mismatches.append(_mismatch(
            "tree-digest-mismatch",
            "artifact tree sha256 does not match the recorded value"))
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


def checker_normalize(checker: Any) -> Dict[str, Any]:
    record: Dict[str, Any] = {
        "identity": "unspecified", "command": None, "argv_sha256": None,
        "exit": None, "verdict": None, "reported_verdict": None,
        "isolation": None,
    }
    if checker is None:
        return record
    if not isinstance(checker, Mapping):
        return record
    evidence: Dict[str, Any] = dict(checker)
    runs = evidence.get("runs")
    if isinstance(runs, list) and runs and isinstance(runs[-1], Mapping):
        last = runs[-1]
        for key in ("exit", "command"):
            if key in last and key not in evidence:
                evidence[key] = last[key]
    identity = (evidence.get("identity") or evidence.get("checker")
                or evidence.get("name") or evidence.get("command"))
    if isinstance(identity, (list, tuple)):
        identity = " ".join(str(part) for part in identity)
    if identity is not None:
        record["identity"] = str(identity)
    command = evidence.get("command", evidence.get("argv"))
    if isinstance(command, str):
        try:
            argv: Optional[List[str]] = shlex.split(command)
        except ValueError:
            argv = command.split()
    elif isinstance(command, (list, tuple)):
        argv = [str(part) for part in command]
    else:
        argv = None
    if argv:
        record["command"] = argv
        record["argv_sha256"] = sha256_text(canonical_json(argv))
        if record["identity"] == "unspecified":
            record["identity"] = " ".join(argv)
    exit_value = evidence.get("exit")
    if isinstance(exit_value, bool):
        exit_value = None
    if isinstance(exit_value, int):
        record["exit"] = exit_value
    elif isinstance(exit_value, str):
        try:
            record["exit"] = int(exit_value.strip())
        except ValueError:
            pass
    reported = evidence.get("verdict", evidence.get("status"))
    if isinstance(reported, str):
        record["reported_verdict"] = reported
        record["verdict"] = normalize_verdict(reported)
    if isinstance(evidence.get("isolation"), Mapping):
        record["isolation"] = evidence["isolation"]
    return record


def evidence_mismatches(receipt: Mapping[str, Any],
                        result: Dict[str, Any]) -> List[Dict[str, Any]]:
    mismatches: List[Dict[str, Any]] = []
    recorded = normalize_verdict(receipt.get("verdict"))
    checker = receipt.get("checker") if isinstance(receipt.get("checker"), Mapping) else {}
    checker_verdict = checker.get("verdict")
    checker_word = normalize_verdict(checker_verdict) if checker_verdict is not None else None
    exit_code = checker.get("exit")
    result["evidence"] = {
        "recorded_verdict": recorded,
        "checker_verdict": checker_word,
        "checker_exit": exit_code if isinstance(exit_code, int) else None,
        "consistent": True,
        "reasons": [],
    }
    effective = recorded
    if checker_word is not None:
        if verdict_rank(recorded) > verdict_rank(checker_word):
            mismatches.append(_mismatch(
                "verdict-contradicts-checker",
                "receipt verdict %r is stronger than the recorded checker "
                "verdict %r" % (recorded, checker_word)))
            effective = weaker(effective, checker_word)
        elif verdict_rank(recorded) < verdict_rank(checker_word):
            result["evidence"]["reasons"].append(
                "receipt verdict is weaker than the checker verdict (conservative)")
    if isinstance(exit_code, int) and not isinstance(exit_code, bool):
        if exit_code != 0 and verdict_rank(recorded) >= verdict_rank("pass"):
            mismatches.append(_mismatch(
                "verdict-contradicts-exit",
                "receipt verdict %r contradicts checker exit %d"
                % (recorded, exit_code)))
            effective = weaker(effective, "fail")
    recorded_hash = checker.get("argv_sha256")
    argv = checker.get("argv")
    if isinstance(recorded_hash, str) and isinstance(argv, list):
        if sha256_text(canonical_json(argv)) != recorded_hash:
            mismatches.append(_mismatch(
                "checker-argv-hash-mismatch",
                "recorded checker argv hash does not match the recorded argv"))
    result["evidence"]["consistent"] = not mismatches
    result["_effective_verdict"] = effective
    return mismatches


def supplied_checker_mismatches(receipt: Mapping[str, Any], checker: Any,
                                result: Dict[str, Any]) -> List[Dict[str, Any]]:
    mismatches: List[Dict[str, Any]] = []
    recorded = normalize_verdict(receipt.get("verdict"))
    supplied = checker_normalize(checker)
    result["checker_checked"] = True
    result["supplied_checker"] = {
        "identity": supplied.get("identity"),
        "argv_sha256": supplied.get("argv_sha256"),
        "exit": supplied.get("exit"),
        "verdict": supplied.get("verdict"),
    }
    if supplied.get("verdict") is not None:
        if verdict_rank(supplied["verdict"]) < verdict_rank(recorded):
            mismatches.append(_mismatch(
                "supplied-checker-weaker",
                "supplied checker verdict %r is weaker than the receipt verdict "
                "%r; the effective verdict is downgraded"
                % (supplied["verdict"], recorded)))
            result["_effective_verdict"] = weaker(
                result.get("_effective_verdict") or recorded, supplied["verdict"])
        elif verdict_rank(supplied["verdict"]) > verdict_rank(recorded):
            result["warnings"].append(
                "supplied checker verdict is stronger than the receipt verdict; "
                "the receipt verdict is retained (no upgrade)")
    recorded_checker = receipt.get("checker") if isinstance(receipt.get("checker"), Mapping) else {}
    recorded_exit = recorded_checker.get("exit")
    supplied_exit = supplied.get("exit")
    if (isinstance(recorded_exit, int) and not isinstance(recorded_exit, bool)
            and isinstance(supplied_exit, int) and not isinstance(supplied_exit, bool)
            and recorded_exit != supplied_exit):
        mismatches.append(_mismatch(
            "checker-exit-mismatch",
            "supplied checker exit %d does not match the recorded exit %d"
            % (supplied_exit, recorded_exit)))
    recorded_hash = recorded_checker.get("argv_sha256")
    supplied_hash = supplied.get("argv_sha256")
    if (isinstance(recorded_hash, str) and isinstance(supplied_hash, str)
            and recorded_hash != supplied_hash):
        mismatches.append(_mismatch(
            "checker-command-mismatch",
            "supplied checker command does not match the receipt's argv hash"))
    return mismatches


def verify(receipt: Mapping[str, Any], artifact_dir: Optional[str] = None, *,
           checker: Any = None, claimed_verdict: Any = None) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "ok": False,
        "mismatches": [],
        "warnings": [],
        "schema": receipt.get("schema"),
        "receipt_sha256": receipt.get("receipt_sha256"),
        "observed_receipt_sha256": compute_receipt_sha256(receipt),
        "self_hash_ok": None,
        "schema_ok": None,
        "artifact_checked": False,
        "checker_checked": False,
        "recorded_verdict": normalize_verdict(receipt.get("verdict")),
        "verdict": normalize_verdict(receipt.get("verdict")),
        "downgraded": False,
        "upgrade_attempt": False,
        "host": None,
        "artifact": None,
        "evidence": None,
        "_effective_verdict": normalize_verdict(receipt.get("verdict")),
    }
    schema_issues = schema_mismatches(receipt)
    result["mismatches"].extend(schema_issues)
    result["schema_ok"] = not schema_issues
    recorded_sha = receipt.get("receipt_sha256")
    if recorded_sha is None:
        result["self_hash_ok"] = False
        result["mismatches"].append(_mismatch(
            "self-hash-missing", "receipt has no 'receipt_sha256' field"))
    elif recorded_sha != result["observed_receipt_sha256"]:
        result["self_hash_ok"] = False
        result["mismatches"].append(_mismatch(
            "self-hash-mismatch",
            "receipt_sha256 does not match the canonical payload"))
    else:
        result["self_hash_ok"] = True
    if artifact_dir is not None:
        try:
            result["mismatches"].extend(
                artifact_mismatches(receipt, artifact_dir, result))
        except OSError as exc:
            result["mismatches"].append(_mismatch(
                "artifact-unreadable", "cannot read artifact directory: %s" % exc))
            result["artifact_checked"] = True
    else:
        result["warnings"].append(
            "artifact was not supplied; only receipt self-integrity was checked")
    result["mismatches"].extend(evidence_mismatches(receipt, result))
    if checker is not None:
        result["mismatches"].extend(
            supplied_checker_mismatches(receipt, checker, result))
    if claimed_verdict is not None:
        claimed = normalize_verdict(claimed_verdict)
        if verdict_rank(claimed) > verdict_rank(result["recorded_verdict"]):
            result["upgrade_attempt"] = True
            result["mismatches"].append(_mismatch(
                "refused-verdict-upgrade",
                "refusing to verify a claimed verdict %r stronger than the "
                "recorded %r" % (claimed, result["recorded_verdict"])))
        elif verdict_rank(claimed) < verdict_rank(result["recorded_verdict"]):
            result["downgraded"] = True
            result["_effective_verdict"] = weaker(
                result.get("_effective_verdict") or result["recorded_verdict"], claimed)
    result["host"] = host_comparison(receipt)
    result["verdict"] = result.pop("_effective_verdict")
    result["ok"] = not result["mismatches"]
    return result


def host_comparison(receipt: Mapping[str, Any]) -> Dict[str, Any]:
    recorded = receipt.get("host_fingerprint")
    recorded = recorded if isinstance(recorded, Mapping) else {}
    current = host_fingerprint()
    same_hostname = recorded.get("hostname_sha256") == current["hostname_sha256"]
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


# ---------------------------------------------------------------------------
# Printing / CLI
# ---------------------------------------------------------------------------

def _first_line(text: Any, limit: int = 120) -> str:
    if not isinstance(text, str) or not text.strip():
        return ""
    return text.strip().splitlines()[0][:limit]


def summary(receipt: Mapping[str, Any], result: Mapping[str, Any],
            receipt_name: str, artifact_arg: Optional[str]) -> str:
    lines: List[str] = ["receipt:       %s" % receipt_name]
    lines.append("schema:        %s" % (receipt.get("schema") or "<none>"))
    lines.append("generated_at:  %s" % (receipt.get("created_at") or "<none>"))
    if result.get("self_hash_ok"):
        lines.append("self-integrity: OK (%s)"
                     % str(result.get("observed_receipt_sha256"))[:16])
    elif result.get("self_hash_ok") is False:
        lines.append("self-integrity: FAILED")
    artifact = result.get("artifact")
    if result.get("artifact_checked") and isinstance(artifact, Mapping):
        recorded_tree = str(artifact.get("tree_sha256_recorded") or "<none>")
        observed_tree = str(artifact.get("tree_sha256_observed") or "<none>")
        lines.append("artifact:      %d file(s) recorded, %s observed"
                     % (artifact.get("checked") or 0,
                        artifact.get("observed", "?")))
        lines.append("tree sha256:   recorded %s" % recorded_tree[:32])
        lines.append("               observed %s" % observed_tree[:32])
        for label in ("missing", "modified", "added"):
            paths = artifact.get(label) or []
            if paths:
                lines.append("%s:      %s" % (label, ", ".join(paths[:20])))
        if recorded_tree != observed_tree:
            lines.append("tree match:    NO")
        else:
            lines.append("tree match:    YES")
    else:
        lines.append("artifact:      NOT checked (pass --artifact-dir to re-hash "
                     "the copied artifact)")
        if artifact_arg:
            lines.append("               (no usable artifact directory at that path)")
    evidence = result.get("evidence")
    if isinstance(evidence, Mapping):
        lines.append("verdict:       %s (recorded checker exit %r, checker verdict %r)"
                     % (result.get("verdict"), evidence.get("checker_exit"),
                        evidence.get("checker_verdict")))
    else:
        lines.append("verdict:       %s" % (result.get("verdict"),))
    checker = receipt.get("checker") if isinstance(receipt.get("checker"), Mapping) else {}
    isolation = checker.get("isolation") if isinstance(checker.get("isolation"), Mapping) else {}
    if isolation:
        lines.append("isolation:     %s (used=%s, network=%s)"
                     % (isolation.get("kind") or "<unknown>",
                        isolation.get("used"), isolation.get("network")))
    elif "isolation" in checker:
        lines.append("isolation:     not recorded")
    host = result.get("host")
    if isinstance(host, Mapping):
        recorded = host.get("recorded") or {}
        lines.append("host:          generated on %s host (kernel %s)"
                     % ("THIS" if host.get("same_host") else "a DIFFERENT",
                        recorded.get("kernel") or "<unrecorded>"))
    fidelity = receipt.get("statement_fidelity")
    if isinstance(fidelity, Mapping):
        lines.append("statement:     %s (sha256 %s)"
                     % (fidelity.get("main_theorem"),
                        str(fidelity.get("sha256") or "<none>")[:16]))
    toolchain = receipt.get("toolchain") if isinstance(receipt.get("toolchain"), Mapping) else {}
    pinned = toolchain.get("pinned") if isinstance(toolchain.get("pinned"), Mapping) else {}
    lines.append("toolchain:     %d pin(s) recorded" % len(pinned))
    receipts = receipt.get("axiom_receipts")
    lines.append("axioms:        %d receipt(s) recorded"
                 % (len(receipts) if isinstance(receipts, list) else 0))
    warnings = result.get("warnings") or []
    for warning in warnings:
        lines.append("note:          %s" % warning)
    if result.get("ok"):
        lines.append("result:        OK")
    else:
        lines.append("result:        MISMATCH (%d)" % len(result.get("mismatches") or []))
        for entry in result.get("mismatches") or []:
            path = " [%s]" % entry["path"] if entry.get("path") else ""
            lines.append("  - %s%s: %s" % (entry.get("kind"), path, entry.get("detail")))
    return "\n".join(lines)


def default_artifact_dir(receipt: Mapping[str, Any], receipt_path: str) -> Optional[str]:
    artifact = receipt.get("artifact")
    if not isinstance(artifact, Mapping):
        return None
    root_name = artifact.get("root_name")
    if not isinstance(root_name, str) or not root_name.strip():
        return None
    candidate = os.path.join(os.path.dirname(os.path.abspath(receipt_path)), root_name)
    return candidate if os.path.isdir(candidate) else None


def _read_json_object(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("JSON must be an object")
    return data


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="verify_assurance_receipt.py",
        description="Standalone (stdlib-only) verifier for a portable PeerForge "
                    "assurance receipt. Exit: 0 verified, 1 mismatch, 2 usage.")
    parser.add_argument("receipt", help="receipt JSON file to verify")
    parser.add_argument("--artifact-dir",
                        help="artifact directory to re-hash (recommended; the "
                             "second-host step requires it)")
    parser.add_argument("--checker-result",
                        help="JSON file with a fresh checker result to compare")
    parser.add_argument("--claimed-verdict",
                        help="a verdict to claim (may weaken, never strengthen)")
    parser.add_argument("--json", action="store_true",
                        help="print the verification result as JSON")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    if not os.path.isfile(args.receipt):
        print("usage error: receipt file does not exist: %s"
              % os.path.basename(args.receipt), file=sys.stderr)
        return 2
    try:
        receipt = _read_json_object(args.receipt)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        print("mismatch: receipt is not readable JSON: %s" % exc, file=sys.stderr)
        return 1
    except ValueError as exc:
        print("mismatch: %s" % exc, file=sys.stderr)
        return 1
    artifact_dir = args.artifact_dir
    if artifact_dir is not None and not os.path.isdir(artifact_dir):
        print("usage error: --artifact-dir is not a directory: %s"
              % os.path.basename(artifact_dir.rstrip(os.sep)), file=sys.stderr)
        return 2
    if artifact_dir is None:
        artifact_dir = default_artifact_dir(receipt, args.receipt)
    checker = None
    if args.checker_result:
        try:
            checker = _read_json_object(args.checker_result)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print("usage error: cannot read --checker-result: %s" % exc,
                  file=sys.stderr)
            return 2
    result = verify(receipt, artifact_dir, checker=checker,
                    claimed_verdict=args.claimed_verdict)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False,
                         default=str))
    else:
        print(summary(receipt, result, os.path.basename(args.receipt),
                      args.artifact_dir))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
