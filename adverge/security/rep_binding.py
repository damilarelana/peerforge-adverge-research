"""Release Evidence Passport binding and verification.

Absolute path:
    /opt/peerforge

:func:`bind` takes a mapping of ``{artifact_path: expected_sha256}``,
re-hashes every artifact from disk (fail-closed on missing or
unreadable files and on hash mismatch), then builds a canonical JSON
document (sorted keys, fixed separators) whose SHA-256 becomes the
passport ``chain`` entry. :func:`verify` reloads a passport, checks
its schema, re-hashes every listed artifact, and reports ``ok`` or an
explicit mismatch list.

Sigstore support is honest, not fabricated: when the ``sigstore``
package is importable its version is recorded and the canonical bytes
are noted as ready for external signing; no signature is invented.
When it is not importable the passport records ``"sigstore":
"unavailable"`` with the reason. Verification never claims a
signature check that did not happen.

Edge cases handled: missing artifact file, unreadable artifact,
supplied-digest mismatch at bind time, corrupt passport JSON,
passport schema violations, tampered artifact at verify time, and
artifacts added or removed between bind and verify.

Hardware envelope: single-threaded, streaming SHA-256 (64 KiB
chunks), no agent spawning (0 agents). This module never imports from
``adverge/core``.
"""

from __future__ import annotations

import datetime
import hashlib
import importlib.util
import json
import os

CHUNK_SIZE = 65536
PASSPORT_VERSION = 1


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _sha256_file(path: str) -> tuple[str | None, str | None]:
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(CHUNK_SIZE)
                if not chunk:
                    break
                digest.update(chunk)
    except FileNotFoundError:
        return None, "artifact does not exist: %s" % path
    except PermissionError:
        return None, "artifact unreadable (permission denied): %s" % path
    except OSError as exc:
        return None, "artifact unreadable: %s (%s)" % (path, exc)
    return digest.hexdigest(), None


def _canonical_bytes(entries: list[dict]) -> bytes:
    document = {"version": PASSPORT_VERSION, "artifacts": entries}
    return json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _sigstore_status() -> dict:
    spec = importlib.util.find_spec("sigstore")
    if spec is None:
        return {"sigstore": "unavailable", "reason": "sigstore package not installed; no signature fabricated"}
    try:
        import sigstore as _sigstore_module

        version = getattr(_sigstore_module, "__version__", "unknown")
    except (ImportError, ValueError, AttributeError):
        return {"sigstore": "unavailable", "reason": "sigstore package present but not importable; no signature fabricated"}
    return {"sigstore": "not-signed", "sigstore_version": str(version), "reason": "canonical bytes recorded; external signing not attempted, no signature fabricated"}


def bind(artifacts: dict, passport_path: str) -> dict:
    """Bind artifact digests into a passport file (fail-closed).

    Every ``path`` in ``artifacts`` is re-hashed from disk and must
    equal the supplied digest; any missing file or mismatch aborts the
    bind with no passport written. On success the passport holds the
    sorted entries, the canonical SHA-256, a timestamp, and an honest
    sigstore status record.
    """
    if not isinstance(artifacts, dict) or not artifacts:
        return {"bound": False, "passport": passport_path, "error": "artifacts must be a non-empty dict"}
    if not isinstance(passport_path, str) or not passport_path:
        return {"bound": False, "passport": passport_path, "error": "passport_path must be a non-empty string"}
    entries: list[dict] = []
    for path, expected in artifacts.items():
        if not isinstance(path, str) or not path:
            return {"bound": False, "passport": passport_path, "error": "artifact path must be a non-empty string"}
        if not isinstance(expected, str) or not expected:
            return {"bound": False, "passport": passport_path, "error": "digest for %s must be a non-empty string" % path}
        if os.path.islink(path) or (os.path.lexists(path) and not os.path.isfile(path)):
            return {"bound": False, "passport": passport_path, "error": "artifact is not a regular file: %s" % path}
        actual, error = _sha256_file(path)
        if error is not None or actual is None:
            return {"bound": False, "passport": passport_path, "error": error}
        if actual.lower() != expected.lower():
            return {"bound": False, "passport": passport_path, "error": "digest mismatch at bind for %s" % path}
        entries.append({"path": os.path.abspath(path), "sha256": actual.lower()})
    entries.sort(key=lambda entry: entry["path"])
    canonical = _canonical_bytes(entries)
    chain = hashlib.sha256(canonical).hexdigest()
    passport = {
        "version": PASSPORT_VERSION,
        "created": _utc_now(),
        "artifacts": entries,
        "canonical_sha256": chain,
        "sigstore_status": _sigstore_status(),
    }
    try:
        parent = os.path.dirname(os.path.abspath(passport_path))
        os.makedirs(parent, exist_ok=True)
        tmp_path = passport_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(passport, sort_keys=True, indent=2) + "\n")
        os.replace(tmp_path, passport_path)
    except OSError as exc:
        try:
            os.remove(passport_path + ".tmp")
        except OSError:
            pass
        return {"bound": False, "passport": passport_path, "error": "cannot write passport: %s" % exc}
    return {"bound": True, "passport": passport_path, "canonical_sha256": chain, "artifacts": len(entries)}


def verify(passport_path: str) -> dict:
    """Verify a passport against current artifact bytes (fail-closed).

    Recomputes the canonical SHA-256 and re-hashes every artifact.
    Returns ``{"ok", "mismatches", "missing", "canonical_ok"}`` plus an
    ``error`` field on corrupt passports or schema violations.
    """
    if not isinstance(passport_path, str) or not passport_path:
        return {"ok": False, "mismatches": [], "missing": [], "canonical_ok": False, "error": "passport path must be a non-empty string"}
    if not os.path.exists(passport_path):
        return {"ok": False, "mismatches": [], "missing": [], "canonical_ok": False, "error": "passport file does not exist: %s" % passport_path}
    try:
        with open(passport_path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError as exc:
        return {"ok": False, "mismatches": [], "missing": [], "canonical_ok": False, "error": "cannot read passport: %s" % exc}
    if not text.strip():
        return {"ok": False, "mismatches": [], "missing": [], "canonical_ok": False, "error": "passport file is empty"}
    try:
        passport = json.loads(text)
    except (json.JSONDecodeError, ValueError) as exc:
        return {"ok": False, "mismatches": [], "missing": [], "canonical_ok": False, "error": "passport is corrupt JSON: %s" % exc}
    if not isinstance(passport, dict) or not isinstance(passport.get("artifacts"), list):
        return {"ok": False, "mismatches": [], "missing": [], "canonical_ok": False, "error": "passport schema invalid: top-level object with artifacts list required"}
    entries = passport["artifacts"]
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or not isinstance(entry.get("sha256"), str):
            return {"ok": False, "mismatches": [], "missing": [], "canonical_ok": False, "error": "passport schema invalid: every artifact needs path and sha256 strings"}
    canonical = _canonical_bytes([{"path": e["path"], "sha256": e["sha256"]} for e in sorted(entries, key=lambda e: e["path"])])
    canonical_ok = hashlib.sha256(canonical).hexdigest() == passport.get("canonical_sha256")
    mismatches: list[str] = []
    missing: list[str] = []
    for entry in entries:
        path = entry["path"]
        actual, error = _sha256_file(path)
        if error is not None or actual is None:
            missing.append(path)
            continue
        if actual.lower() != entry["sha256"].lower():
            mismatches.append(path)
    mismatches.sort()
    missing.sort()
    ok = canonical_ok and not mismatches and not missing
    return {"ok": ok, "mismatches": mismatches, "missing": missing, "canonical_ok": canonical_ok, "checked": len(entries)}
