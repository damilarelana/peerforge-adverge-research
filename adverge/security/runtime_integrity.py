"""Runtime file-integrity baseline and verifier.

Absolute path:
    /opt/peerforge

:func:`build_baseline` hashes an explicit list of paths with chunked
SHA-256 and writes ``{path: sha256}`` JSON. :func:`verify` re-hashes and
returns ``{"ok", "mismatches", "missing", "extra"}``; it is fail-closed
(a corrupt baseline or any difference yields ``ok: False``).

``_check_binary_integrity`` reports what it can actually prove. It returns
``ok`` when a supplied baseline/allowlist holds the binary's SHA-256 and the
file matches, ``mismatch`` when the bytes differ, and ``unavailable`` — with
the missing input named — when no baseline is supplied. It never reports a
permanent ``deferred`` and never fabricates ``ok``: no allowlist is bundled
and none is fetched over the network. Base INV-2862's rule ("no integrity
surface reports ok while it cannot check") is kept; the honest status for
"nothing to check against" is ``unavailable``.

This module never imports from ``adverge/core``.
"""

from __future__ import annotations

import hashlib
import json
import os

CHUNK_SIZE = 65536
BINARY_INTEGRITY_REF = "INV-2862"
BINARY_BASELINE_ENV = "PEERFORGE_BINARY_BASELINE"
BINARY_OWNER = "security-owner:binary-integrity"
BINARY_DOC = "docs/USER-RUNBOOK.md#enabling-binary-integrity"
BINARY_INTEGRITY_REASON = (
    "no binary allowlist/baseline is available: none is published in this "
    "tree and none was supplied"
)
BINARY_OPERATOR_PATH = (
    "publish a JSON {path: sha256} baseline with "
    "build_baseline([...], path) and pass baseline_path=<file> (or set "
    "PEERFORGE_BINARY_BASELINE=<file>); no allowlist is bundled and nothing "
    "is fetched over the network"
)


def _sha256_file(path: str) -> str:
    """Return the hex SHA-256 of a file, streaming in 64 KiB chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _normalise_paths(paths) -> list[str]:
    if paths is None:
        raise ValueError("paths must be a sequence, not None")
    try:
        items = list(paths)
    except TypeError as exc:
        raise ValueError("paths must be a sequence of strings") from exc
    cleaned: list[str] = []
    for item in items:
        if not isinstance(item, str) or not item:
            raise ValueError("every path must be a non-empty string")
        if item not in cleaned:
            cleaned.append(item)
    return cleaned


def build_baseline(paths, out_path: str) -> dict:
    """Hash ``paths`` and write ``{path: sha256}`` JSON to ``out_path``.

    Unreadable or missing inputs are recorded in the returned ``errors``
    mapping and in a ``<out_path>.errors.json`` sidecar (written only
    when non-empty). An empty ``paths`` list writes ``{}`` and reports
    zero files. Returns ``{"baseline", "errors", "written"}``.
    """
    cleaned = _normalise_paths(paths)
    if not isinstance(out_path, str) or not out_path:
        raise ValueError("out_path must be a non-empty string")
    baseline: dict[str, str] = {}
    errors: dict[str, str] = {}
    for path in cleaned:
        if not os.path.lexists(path):
            errors[path] = "missing: file does not exist"
            continue
        if os.path.islink(path) or not os.path.isfile(path):
            errors[path] = "unhashable: not a regular file"
            continue
        try:
            baseline[path] = _sha256_file(path)
        except PermissionError:
            errors[path] = "unreadable: permission denied"
        except OSError as exc:
            errors[path] = "unreadable: %s" % exc
    parent = os.path.dirname(os.path.abspath(out_path))
    try:
        os.makedirs(parent, exist_ok=True)
        tmp_path = out_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(baseline, sort_keys=True, indent=2) + "\n")
        os.replace(tmp_path, out_path)
    except OSError as exc:
        return {"baseline": baseline, "errors": errors, "written": False, "error": str(exc)}
    if errors:
        try:
            with open(out_path + ".errors.json", "w", encoding="utf-8") as handle:
                handle.write(json.dumps(errors, sort_keys=True, indent=2) + "\n")
        except OSError as exc:
            return {"baseline": baseline, "errors": errors, "written": True, "error": "sidecar failed: %s" % exc}
    return {"baseline": baseline, "errors": errors, "written": True}


def load_baseline(baseline_path: str) -> tuple[dict | None, str | None]:
    """Load a baseline file; ``(None, error)`` on any problem.

    Handles missing files, empty files, corrupt JSON, and schema
    violations (top-level must be an object of string -> string).
    """
    if not isinstance(baseline_path, str) or not baseline_path:
        return None, "baseline path must be a non-empty string"
    if not os.path.exists(baseline_path):
        return None, "baseline file does not exist: %s" % baseline_path
    try:
        with open(baseline_path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError as exc:
        return None, "cannot read baseline: %s" % exc
    if not text.strip():
        return None, "baseline file is empty"
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError) as exc:
        return None, "baseline is corrupt JSON: %s" % exc
    if not isinstance(data, dict):
        return None, "baseline top-level JSON must be an object"
    for key, value in data.items():
        if not isinstance(key, str) or not isinstance(value, str):
            return None, "baseline entries must be string -> string"
    return dict(data), None


def verify(baseline_path: str, paths=None) -> dict:
    """Verify current files against a baseline (fail-closed).

    ``paths`` defaults to the baseline keys. Returns ``{"ok",
    "mismatches", "missing", "extra", "unreadable", "checked"}`` plus
    ``"error"`` when the baseline cannot be loaded. Corrupt baselines,
    hash mismatches, missing files, extra paths, and unreadable files
    all yield ``ok: False``.
    """
    baseline, error = load_baseline(baseline_path)
    if error is not None or baseline is None:
        return {
            "ok": False,
            "mismatches": [],
            "missing": [],
            "extra": [],
            "unreadable": [],
            "checked": 0,
            "error": error,
        }
    targets = _normalise_paths(paths) if paths is not None else sorted(baseline.keys())
    mismatches: list[str] = []
    missing: list[str] = []
    unreadable: list[str] = []
    seen: set[str] = set()
    checked = 0
    for path in targets:
        seen.add(path)
        if not os.path.lexists(path):
            missing.append(path)
            continue
        if os.path.islink(path) or not os.path.isfile(path):
            unreadable.append(path)
            continue
        try:
            digest = _sha256_file(path)
        except OSError:
            unreadable.append(path)
            continue
        checked += 1
        expected = baseline.get(path)
        if expected is None or expected != digest:
            mismatches.append(path)
    extra = sorted([path for path in baseline if path not in seen])
    mismatches.sort()
    missing.sort()
    unreadable.sort()
    ok = not mismatches and not missing and not extra and not unreadable
    return {
        "ok": ok,
        "mismatches": mismatches,
        "missing": missing,
        "extra": extra,
        "unreadable": unreadable,
        "checked": checked,
    }


def _status_record(status: str, **fields) -> dict:
    """One binary-integrity record with the common provenance fields."""
    record = {
        "status": status,
        "ref": BINARY_INTEGRITY_REF,
        "owner": BINARY_OWNER,
        "doc": BINARY_DOC,
    }
    record.update(fields)
    return record


def _unavailable(reason: str, missing=None, **fields) -> dict:
    """The honest verdict when there is nothing to compare against."""
    return _status_record(
        "unavailable",
        available=False,
        reason=reason,
        missing=list(missing or []),
        operator_path=BINARY_OPERATOR_PATH,
        **fields,
    )


def _check_binary_integrity(binary_path=None, baseline_path=None, allowlist=None) -> dict:
    """Report binary-integrity status against a supplied baseline.

    ``ok`` when ``binary_path`` hashes to the expected SHA-256 from a
    supplied baseline, ``mismatch`` when it hashes to a different value, and
    ``unavailable`` — naming the missing input — when no baseline was
    supplied, the baseline is unreadable, or the binary/entry is absent.
    The baseline may be passed as ``baseline_path`` (JSON written by
    :func:`build_baseline`), as ``allowlist`` (a ``{path: sha256}`` mapping),
    or through the ``PEERFORGE_BINARY_BASELINE`` environment variable.
    Nothing is installed or downloaded; there is no bundled allowlist.
    """
    expected_map = None
    source = None
    if allowlist is not None:
        if baseline_path is not None:
            raise ValueError("pass baseline_path or allowlist, not both")
        if not isinstance(allowlist, dict):
            raise ValueError("allowlist must be a dict of {path: sha256} or None")
        expected_map = {}
        for key, value in allowlist.items():
            if not isinstance(key, str) or not key:
                raise ValueError("allowlist keys must be non-empty strings")
            if not isinstance(value, str) or not value:
                raise ValueError("allowlist values must be non-empty SHA-256 strings")
            expected_map[key] = value
        source = "allowlist"
    else:
        candidate = baseline_path if baseline_path is not None else os.environ.get(BINARY_BASELINE_ENV)
        if isinstance(candidate, str) and not candidate.strip():
            candidate = None
        if candidate is not None:
            if not isinstance(candidate, str):
                raise ValueError("baseline_path must be a non-empty string or None")
            loaded, error = load_baseline(candidate)
            if error is not None or loaded is None:
                return _unavailable(
                    "baseline is not usable: %s" % (error or "unknown error"),
                    missing=["a readable baseline file"],
                    baseline=candidate,
                    binary=binary_path,
                )
            expected_map = dict(loaded)
            source = candidate
    base = {"baseline": source, "binary": binary_path}
    if expected_map is None:
        return _unavailable(BINARY_INTEGRITY_REASON, missing=["binary baseline/allowlist"], **base)
    if binary_path is None:
        return _unavailable("binary_path was not supplied; nothing was hashed", missing=["binary_path"], **base)
    if not isinstance(binary_path, str) or not binary_path:
        return _unavailable("binary_path must be a non-empty string", missing=["binary_path"], **base)
    if not os.path.lexists(binary_path):
        return _unavailable(
            "binary does not exist: %s" % binary_path,
            missing=["the binary at %s" % binary_path],
            **base,
        )
    if os.path.islink(binary_path) or not os.path.isfile(binary_path):
        return _unavailable(
            "binary is not a regular file: %s" % binary_path,
            missing=["a regular binary file"],
            **base,
        )
    try:
        digest = _sha256_file(binary_path)
    except OSError as exc:
        return _unavailable(
            "binary is unreadable: %s" % exc,
            missing=["a readable binary file"],
            **base,
        )
    expected = expected_map.get(binary_path)
    if expected is None:
        expected = expected_map.get(os.path.basename(binary_path))
    if expected is None:
        return _unavailable(
            "the baseline has no entry for %s" % binary_path,
            missing=["a baseline entry for this binary"],
            actual=digest,
            **base,
        )
    if digest.lower() == expected.lower():
        return _status_record(
            "ok",
            available=True,
            checked=True,
            expected=expected,
            actual=digest,
            **base,
        )
    return _status_record(
        "mismatch",
        available=True,
        checked=True,
        reason="SHA-256 does not match the baseline",
        expected=expected,
        actual=digest,
        **base,
    )
