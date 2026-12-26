"""Artifact-bound provenance receipts: a verdict names bytes, not a summary.

``bind`` snapshots the artifact files the caller claims were checked and
records the checker identity + reported verdict alongside SHA-256 hashes of
each file and of the whole source-tree set.  ``validate`` re-hashes the files
later and reports every change; a changed artifact downgrades the verdict to
``unverified`` and can never be reported stronger than the receipt.

Guarantees
----------
* Every file in the receipt is hashed with SHA-256 at bind time and again at
  validation time; a missing, modified or added-to tree is reported in
  ``changed_paths`` (validation is over the declared file list plus the
  source-tree digest, so removal of a listed file is caught).
* Verdicts move only downward.  ``normalize_verdict`` maps a checker's own
  words to a small ladder; ``validate(receipt, current_verdict=...)`` refuses
  to let a caller claim a rank above the receipt's, and ``downgrade`` is the
  only path that changes a verdict.
* Timestamps are UTC ISO-8601; checker prose fields are ignored except for
  identity and verdict.  A generator's summary cannot upgrade a receipt.

Limits
------
* A receipt proves that *these bytes* were the ones bound to that checker
  result at that moment.  It does not prove the checker was correct, that
  the statement was the intended theorem, or that the same files exist
  elsewhere.  A malicious actor can delete and re-bind a receipt.
* Hashes are of files the caller listed (plus their closure digest).  Files
  the caller never listed are not covered.
* ``task_dir`` is recorded as an absolute path so re-hashing is possible;
  move the tree and validation fails closed rather than guessing.
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import json
import os
from typing import Any, Dict, List, Mapping, Sequence

from . import _util

RECEIPT_SCHEMA = "adverge.assurance.provenance/1"

#: Verdicts a receipt may carry, weakest first.  ``unknown``/``unavailable``
#: are not passes: they are never upgraded into one.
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


def normalize_verdict(value: Any) -> str:
    """Map free-form checker wording onto the receipt verdict ladder.

    Unknown wording becomes ``unknown`` — never ``pass``.  This is the
    "don't trust the generator's summary" conversion: only a word the module
    explicitly recognises can reach ``pass``.
    """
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


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")


def _inside(root_real: str, path: str) -> bool:
    try:
        return os.path.commonpath([root_real, os.path.realpath(path)]) == root_real
    except (ValueError, OSError):
        return False


def _checker_identity(checker_result: Any) -> Dict[str, Any]:
    if not isinstance(checker_result, Mapping):
        return {"identity": "unknown", "verdict": "unknown",
                "reported_verdict": checker_result if isinstance(checker_result, str) else None}
    identity = (checker_result.get("identity")
                or checker_result.get("checker")
                or checker_result.get("name")
                or checker_result.get("command")
                or "unknown")
    if isinstance(identity, (list, tuple)):
        identity = " ".join(str(part) for part in identity)
    reported = checker_result.get("verdict", checker_result.get("status"))
    return {
        "identity": str(identity),
        "verdict": normalize_verdict(reported),
        "reported_verdict": reported,
    }


def bind(
    task_dir: "os.PathLike[str] | str",
    artifact_paths: Sequence["os.PathLike[str] | str"],
    checker_result: Any,
) -> Dict[str, Any]:
    """Bind artifact files and a checker result into a provenance receipt.

    ``artifact_paths`` may be absolute or relative to ``task_dir``; every
    path must resolve inside ``task_dir`` (a receipt may not silently cover a
    file outside the task it claims to describe) and must exist.  The result
    is a JSON-able dict; no file is written.
    """
    root = os.path.abspath(os.fspath(task_dir))
    root_real = os.path.realpath(root)
    if not os.path.isdir(root_real):
        raise FileNotFoundError("task_dir does not exist: %s" % root)
    if not artifact_paths:
        raise ValueError("bind requires at least one artifact path; "
                         "an empty receipt would bind a verdict to nothing")
    files: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for raw in artifact_paths:
        candidate = os.fspath(raw)
        absolute = candidate if os.path.isabs(candidate) else os.path.join(root, candidate)
        if not _inside(root_real, absolute):
            raise ValueError("artifact path escapes task_dir: %s" % candidate)
        if os.path.islink(absolute):
            raise ValueError("artifact path is a symlink (not followed): %s" % candidate)
        if not os.path.isfile(absolute):
            raise FileNotFoundError("artifact file does not exist: %s" % candidate)
        relative = os.path.relpath(os.path.realpath(absolute), root_real).replace(os.sep, "/")
        if relative in seen:
            continue
        seen.add(relative)
        files.append({
            "path": relative,
            "sha256": _util.sha256_file(absolute),
            "size": os.path.getsize(absolute),
        })
    files.sort(key=lambda entry: entry["path"])
    checker = _checker_identity(checker_result)
    task_manifest = _util.tree_manifest(root_real)
    receipt: Dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "root": root,
        "bound_at": _utc_now(),
        "files": files,
        "source_tree_sha256": _util.digest_file_set(
            (entry["path"], entry["sha256"]) for entry in files),
        "artifact_sha256": _util.digest_file_set(
            (entry["path"], entry["sha256"]) for entry in files),
        "task_dir_manifest": task_manifest,
        "task_dir_sha256": _util.manifest_digest(task_manifest),
        "checker": checker,
        "verdict": checker["verdict"],
        "verdict_rank": VERDICT_RANK.get(checker["verdict"], 0),
        "downgrade_history": [],
    }
    return receipt


def receipt_digest(receipt: Mapping[str, Any]) -> str:
    """SHA-256 over the canonical JSON of a receipt.

    Computed from a copy with the ``receipt_sha256`` key removed, so a stored
    receipt can carry its own digest without a fixed-point problem.
    """
    payload = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def validate(
    receipt: Mapping[str, Any],
    *,
    current_verdict: Any = None,
) -> Dict[str, Any]:
    """Re-hash a receipt's files and report any change or verdict downgrade.

    ``ok`` is true only when every listed file still matches and no caller
    claims a stronger verdict than the receipt carries.  A change downgrades
    the reported verdict to ``unverified``; a stronger claim is ignored and
    reported as ``downgraded``.  The function never upgrades.
    """
    reasons: List[str] = []
    changed: List[Dict[str, str]] = []
    stored_verdict = normalize_verdict(receipt.get("verdict"))
    root = receipt.get("root")
    files = receipt.get("files") or []
    pairs: List[tuple] = []
    if not isinstance(root, str) or not root:
        reasons.append("receipt has no root to re-hash")
    else:
        root_real = os.path.realpath(root)
        for entry in files:
            relative = entry.get("path")
            expected = entry.get("sha256")
            if not isinstance(relative, str) or not isinstance(expected, str):
                changed.append({"path": str(relative), "change": "malformed-receipt"})
                continue
            absolute = os.path.join(root_real, relative)
            if os.path.islink(absolute):
                changed.append({"path": relative, "change": "symlink"})
                continue
            if not os.path.isfile(absolute):
                changed.append({"path": relative, "change": "missing"})
                continue
            observed = _util.sha256_file(absolute)
            pairs.append((relative, observed))
            if observed != expected:
                changed.append({"path": relative, "change": "modified"})
        if files:
            observed_digest = _util.digest_file_set(pairs) if len(pairs) == len(files) else None
            if observed_digest != receipt.get("source_tree_sha256"):
                reasons.append("source-tree digest changed")
        recorded_manifest = receipt.get("task_dir_manifest")
        if isinstance(recorded_manifest, Mapping):
            observed_manifest = _util.tree_manifest(root_real)
            for entry in _util.diff_tree_manifest(recorded_manifest, observed_manifest):
                if not any(existing["path"] == entry["path"] for existing in changed):
                    changed.append(entry)
            if _util.manifest_digest(observed_manifest) != receipt.get("task_dir_sha256"):
                reasons.append("task-directory manifest changed")
    downgraded = False
    verdict = stored_verdict
    upgrade_attempt = False
    if current_verdict is not None:
        claimed = normalize_verdict(current_verdict)
        if VERDICT_RANK.get(claimed, 0) > VERDICT_RANK.get(stored_verdict, 0):
            upgrade_attempt = True
            reasons.append("refused verdict upgrade from %r to %r"
                           % (stored_verdict, claimed))
        else:
            if VERDICT_RANK.get(claimed, 0) < VERDICT_RANK.get(stored_verdict, 0):
                downgraded = True
                reasons.append("verdict downgraded from %r to %r"
                               % (stored_verdict, claimed))
            verdict = claimed
    if changed:
        verdict = "unverified"
        reasons.extend("%s: %s" % (entry["change"], entry["path"]) for entry in changed)
    ok = not changed and not upgrade_attempt and not any(
        reason == "receipt has no root to re-hash" for reason in reasons)
    changes = sorted(changed, key=lambda entry: entry["path"])
    return {
        "ok": ok,
        "changed_paths": sorted({entry["path"] for entry in changes}),
        "changes": changes,
        "verdict": verdict,
        "stored_verdict": stored_verdict,
        "downgraded": downgraded or bool(changed),
        "upgrade_attempt": upgrade_attempt,
        "artifact_sha256": receipt.get("artifact_sha256"),
        "source_tree_sha256": receipt.get("source_tree_sha256"),
        "reasons": reasons,
    }


def downgrade(receipt: Mapping[str, Any], reason: str) -> Dict[str, Any]:
    """Return a copy of ``receipt`` with its verdict moved to ``unverified``.

    The original verdict and the reason are preserved in
    ``downgrade_history`` so the downgrade itself is auditable.  This is the
    only supported way to weaken a receipt; there is deliberately no
    ``upgrade`` function.
    """
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("downgrade requires a non-empty reason")
    new_receipt = copy.deepcopy(dict(receipt))
    old_verdict = normalize_verdict(new_receipt.get("verdict"))
    new_receipt["verdict"] = "unverified"
    new_receipt["verdict_rank"] = VERDICT_RANK["unverified"]
    history = list(new_receipt.get("downgrade_history") or [])
    history.append({
        "at": _utc_now(),
        "from": old_verdict,
        "to": "unverified",
        "reason": reason.strip(),
    })
    new_receipt["downgrade_history"] = history
    return new_receipt
