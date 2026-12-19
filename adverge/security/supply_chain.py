"""Supply-chain SBOM generator with fail-closed baseline verification.

Absolute path:
    /opt/peerforge

Walks a source root, hashes every regular file with chunked SHA-256,
and emits a CycloneDX-lite JSON document (``bomFormat``, ``specVersion``,
``components`` with ``name`` / ``version`` / ``hashes``). Files that are
missing or unreadable are never silently dropped: each one produces an
explicit skip record returned alongside the SBOM.

Verification against a baseline is fail-closed: a missing or corrupt
baseline, or any hash mismatch, yields ``ok: False`` with a full report.

Secrets-template support is explicit about its inputs: calling
:func:`apply_secrets_template` with a template file and an output path
renders it (delegating to
:mod:`adverge.security.secrets_template`), and calling it without those
inputs returns ``status: "unavailable"`` naming exactly what is missing
and the operator path. It never silently passes and never renders from
an invented file.

NVD note: this module performs no NVD lookups and verifies no NVD
checksums. Transport security is assumed to be provided by TLS at the
network layer. No signatures are fabricated; verification here means
byte-level SHA-256 equality against a locally stored baseline only.

Hardware envelope: hashing is streaming (64 KiB chunks) with O(1)
memory per file; directory traversal is iterative and deterministic
(lexicographic order).

This module never imports from ``adverge/core``.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import sys

BOM_FORMAT = "CycloneDX"
SPEC_VERSION = "1.4"
CHUNK_SIZE = 65536
HASH_ALG = "SHA-256"

SECRETS_TEMPLATE_OWNER = "security-owner:secrets-template"
SECRETS_TEMPLATE_DOC = "docs/USER-RUNBOOK.md#enabling-the-secrets-template"
SECRETS_TEMPLATE_OPERATOR_PATH = (
    "write a template file containing ${VAR} placeholders and choose an "
    "output path, then call apply_secrets_template(template_path, out_path, "
    "values={...}) or export the variables first; see docs/secrets_management.md. "
    "No template or secret material is bundled and none is fetched."
)

_SKIP_MISSING = "missing"
_SKIP_UNREADABLE = "unreadable"
_SKIP_SYMLINK = "symlink-skipped"
_SKIP_NON_FILE = "non-regular-file"


class DeferredError(Exception):
    """Historical name for out-of-scope work; carries an owner pointer.

    Retained so a caller that catches it keeps importing, but no shipped
    entry point raises it any more: the surfaces that used to defer
    (engine install, secrets template) now return structured
    ``unavailable`` results that name the missing input and the operator
    path.
    """

    def __init__(self, message: str, owner: str = "") -> None:
        super().__init__(message)
        self.owner = owner


def hash_file(path: str) -> tuple[str | None, dict | None]:
    """Hash one file with chunked SHA-256.

    Returns ``(digest, None)`` on success or ``(None, skip_record)`` when
    the file is missing, unreadable, a symlink, or not a regular file.
    ``digest`` is a lowercase hex string.
    """
    if not isinstance(path, str) or not path:
        raise ValueError("path must be a non-empty string")
    try:
        if os.path.islink(path):
            return None, {"path": path, "reason": _SKIP_SYMLINK, "error": "symlink entries are not hashed"}
        if not os.path.lexists(path):
            return None, {"path": path, "reason": _SKIP_MISSING, "error": "file does not exist"}
        if not os.path.isfile(path):
            return None, {"path": path, "reason": _SKIP_NON_FILE, "error": "not a regular file"}
    except OSError as exc:
        return None, {"path": path, "reason": _SKIP_UNREADABLE, "error": str(exc)}
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(CHUNK_SIZE)
                if not chunk:
                    break
                digest.update(chunk)
    except FileNotFoundError:
        return None, {"path": path, "reason": _SKIP_MISSING, "error": "file vanished during hashing"}
    except PermissionError as exc:
        return None, {"path": path, "reason": _SKIP_UNREADABLE, "error": "permission denied: %s" % exc}
    except OSError as exc:
        return None, {"path": path, "reason": _SKIP_UNREADABLE, "error": str(exc)}
    return digest.hexdigest(), None


def iter_files(root: str):
    """Yield absolute file paths under ``root`` in deterministic order.

    Symlinked directories are never descended into (``followlinks`` stays
    ``False``), which also rules out symlink cycles. Raises
    ``FileNotFoundError`` when ``root`` does not exist and
    ``NotADirectoryError`` when ``root`` is not a directory.
    """
    if not isinstance(root, str) or not root:
        raise ValueError("root must be a non-empty string")
    if not os.path.lexists(root):
        raise FileNotFoundError("root does not exist: %s" % root)
    if not os.path.isdir(root) or os.path.islink(root):
        raise NotADirectoryError("root is not a directory: %s" % root)
    for current, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        dirnames.sort()
        filenames.sort()
        for name in filenames:
            yield os.path.join(current, name)


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def generate_sbom(root: str, version: str = "0.0.0", versions: dict | None = None) -> tuple[dict, list[dict]]:
    """Build a CycloneDX-lite SBOM for ``root``.

    Returns ``(sbom, skipped)`` where ``sbom`` holds ``bomFormat``,
    ``specVersion``, ``version``, ``metadata`` and ``components``
    (each component has ``type``, ``name``, ``version`` and ``hashes``),
    and ``skipped`` holds one explicit record per unhashable path.
    An empty directory yields a valid SBOM with zero components.
    """
    if not isinstance(version, str) or not version:
        raise ValueError("version must be a non-empty string")
    if versions is not None and not isinstance(versions, dict):
        raise ValueError("versions must be a dict or None")
    version_map = dict(versions) if versions else {}
    components: list[dict] = []
    skipped: list[dict] = []
    for absolute in iter_files(root):
        relative = os.path.relpath(absolute, root)
        digest, skip = hash_file(absolute)
        if skip is not None:
            record = {"path": relative, "reason": skip["reason"], "error": skip["error"]}
            skipped.append(record)
            continue
        components.append(
            {
                "type": "file",
                "name": relative,
                "version": str(version_map.get(relative, version)),
                "hashes": [{"alg": HASH_ALG, "content": digest}],
            }
        )
    skipped.sort(key=lambda record: record["path"])
    sbom = {
        "bomFormat": BOM_FORMAT,
        "specVersion": SPEC_VERSION,
        "version": 1,
        "metadata": {
            "timestamp": _utc_now(),
            "component": {"type": "application", "name": os.path.basename(os.path.abspath(root)), "version": version},
        },
        "components": components,
    }
    return sbom, skipped


def write_sbom(sbom: dict, out_path: str) -> dict:
    """Atomically write ``sbom`` as JSON; returns a status dict."""
    if not isinstance(sbom, dict):
        raise ValueError("sbom must be a dict")
    if not isinstance(out_path, str) or not out_path:
        raise ValueError("out_path must be a non-empty string")
    for key in ("bomFormat", "specVersion", "components"):
        if key not in sbom:
            raise ValueError("sbom is missing required key: %s" % key)
    parent = os.path.dirname(os.path.abspath(out_path))
    try:
        os.makedirs(parent, exist_ok=True)
        tmp_path = out_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(sbom, sort_keys=True, indent=2) + "\n")
        os.replace(tmp_path, out_path)
    except OSError as exc:
        return {"written": False, "path": out_path, "error": str(exc)}
    return {"written": True, "path": out_path, "components": len(sbom["components"])}


def load_baseline(baseline_path: str) -> tuple[dict | None, str | None]:
    """Load a ``{relative_path: sha256}`` baseline mapping.

    Returns ``(mapping, None)`` or ``(None, error)``. Accepts either a
    bare mapping or an object holding the mapping under ``files``.
    Missing or corrupt files are reported as errors for fail-closed
    handling.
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
    if isinstance(data, dict) and isinstance(data.get("files"), dict):
        data = data["files"]
    if not isinstance(data, dict):
        return None, "baseline top-level JSON must be an object"
    mapping: dict[str, str] = {}
    for key, value in data.items():
        if not isinstance(key, str) or not isinstance(value, str):
            return None, "baseline entries must be string -> string"
        mapping[key] = value
    return mapping, None


def verify_against_baseline(sbom: dict, baseline_path: str) -> dict:
    """Compare SBOM component hashes against a baseline (fail-closed).

    Returns ``{"ok", "mismatches", "missing", "extra", "checked"}`` plus
    ``"error"`` when the baseline cannot be loaded. Any mismatch, any
    missing or extra file, or any baseline problem yields ``ok: False``.
    """
    if not isinstance(sbom, dict) or not isinstance(sbom.get("components"), list):
        return {
            "ok": False,
            "mismatches": [],
            "missing": [],
            "extra": [],
            "checked": 0,
            "error": "sbom must contain a components list",
        }
    baseline, error = load_baseline(baseline_path)
    if error is not None or baseline is None:
        return {
            "ok": False,
            "mismatches": [],
            "missing": [],
            "extra": [],
            "checked": 0,
            "error": error,
        }
    current: dict[str, str] = {}
    for component in sbom["components"]:
        if not isinstance(component, dict):
            continue
        name = component.get("name")
        hashes = component.get("hashes", [])
        digest = None
        if isinstance(hashes, list):
            for entry in hashes:
                if isinstance(entry, dict) and entry.get("alg") == HASH_ALG:
                    digest = entry.get("content")
                    break
        if isinstance(name, str) and isinstance(digest, str):
            current[name] = digest
    mismatches = sorted([name for name, digest in current.items() if name in baseline and baseline[name] != digest])
    missing = sorted([name for name in baseline if name not in current])
    extra = sorted([name for name in current if name not in baseline])
    ok = not mismatches and not missing and not extra
    return {
        "ok": ok,
        "mismatches": mismatches,
        "missing": missing,
        "extra": extra,
        "checked": len(current),
    }


def _secrets_unavailable(reason: str, missing=None, required_inputs=None) -> dict:
    """The honest verdict when the template inputs are not supplied."""
    return {
        "status": "unavailable",
        "available": False,
        "written": False,
        "reason": reason,
        "missing": list(missing or []),
        "required_inputs": list(required_inputs or []),
        "operator_path": SECRETS_TEMPLATE_OPERATOR_PATH,
        "owner": SECRETS_TEMPLATE_OWNER,
        "doc": SECRETS_TEMPLATE_DOC,
    }


def apply_secrets_template(template_path=None, out_path=None, values=None,
                           strict: bool = True, audit_path=None) -> dict:
    """Render a secrets template from supplied inputs, or say what is missing.

    This is the supply-chain-facing entry point for the renderer in
    :mod:`adverge.security.secrets_template`. It never raises
    :class:`DeferredError` and never invents a template: with
    ``template_path`` and ``out_path`` supplied it renders (``values`` is
    an optional ``{VAR: value}`` mapping applied to the environment for
    the duration of the render; without it the process environment is
    used, exactly as the renderer documents). A missing input, an absent
    template file, or a placeholder with no value returns
    ``status: "unavailable"`` naming what is missing and the operator
    path. A malformed template or an unwritable output is ``error``; a
    rendered result that contains secret-like material is ``refused``
    (the renderer's own fail-closed scan).
    """
    missing: list[str] = []
    if template_path is None:
        missing.append("template_path")
    if out_path is None:
        missing.append("out_path")
    if missing:
        return _secrets_unavailable(
            "no secrets template was supplied: %s is required"
            % " and ".join(missing),
            missing=missing,
            required_inputs=[
                "template_path (a file containing ${VAR} placeholders)",
                "out_path (where the rendered file is written)",
                "values={VAR: value} or the variables exported in the environment",
            ],
        )
    if not isinstance(template_path, str) or not template_path:
        raise ValueError("template_path must be a non-empty string")
    if not isinstance(out_path, str) or not out_path:
        raise ValueError("out_path must be a non-empty string")
    if not isinstance(strict, bool):
        raise ValueError("strict must be a bool")
    if values is not None and not isinstance(values, dict):
        raise ValueError("values must be a dict of {name: value} or None")
    if audit_path is not None and (not isinstance(audit_path, str) or not audit_path):
        raise ValueError("audit_path must be a non-empty string or None")
    if not os.path.lexists(template_path):
        return _secrets_unavailable(
            "template file does not exist: %s" % template_path,
            missing=["template file at %s" % template_path],
            required_inputs=["a template file containing ${VAR} placeholders"],
        )
    if values:
        for name in values:
            if not isinstance(name, str) or not name:
                raise ValueError("values keys must be non-empty strings")
    # Imported lazily: the renderer is the single implementation of the
    # secret-scanning and atomic-write rules; this module only chooses inputs.
    from adverge.security import secrets_template as _secrets

    resolved_audit = audit_path if audit_path is not None else _secrets.AUDIT_LOG_DEFAULT
    saved: dict[str, str | None] = {}
    try:
        if values:
            for name, value in values.items():
                saved[name] = os.environ.get(name)
                os.environ[name] = str(value)
        rendered = _secrets.render(template_path, out_path, strict=strict, audit_path=resolved_audit)
    finally:
        for name, previous in saved.items():
            if previous is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = previous
    error = rendered.get("error")
    if rendered.get("written"):
        status = "ok"
    elif error and error.startswith("missing environment variable:"):
        # A placeholder with no value is a missing input, not a crash.
        variable = error.split(":", 1)[1].strip()
        result = dict(rendered)
        result.update(_secrets_unavailable(
            error,
            missing=["environment variable or values entry: %s" % variable],
            required_inputs=["values={%r: ...} or %s exported in the environment" % (variable, variable)],
        ))
        return result
    elif error and "secret-like material" in error:
        status = "refused"
    else:
        status = "error"
    result = dict(rendered)
    result.update(
        {
            "status": status,
            "available": True,
            "owner": SECRETS_TEMPLATE_OWNER,
            "doc": SECRETS_TEMPLATE_DOC,
        }
    )
    if status != "ok":
        result["reason"] = error or "template was not rendered"
    return result


def main(argv: list[str] | None = None) -> int:
    """CLI: ``generate`` an SBOM or ``verify`` one against a baseline."""
    parser = argparse.ArgumentParser(description="CycloneDX-lite SBOM generator and verifier")
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="walk a root and write an SBOM")
    gen.add_argument("root", help="source root to walk")
    gen.add_argument("-o", "--output", required=True, help="output JSON path")
    gen.add_argument("--version", default="0.0.0", help="component version label")
    ver = sub.add_parser("verify", help="verify an SBOM against a baseline")
    ver.add_argument("sbom", help="SBOM JSON path")
    ver.add_argument("baseline", help="baseline JSON path")
    args = parser.parse_args(argv)
    if args.command == "generate":
        try:
            sbom, skipped = generate_sbom(args.root, version=args.version)
        except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 2
        status = write_sbom(sbom, args.output)
        if not status.get("written"):
            print("error: %s" % status.get("error"), file=sys.stderr)
            return 1
        print("wrote %d components, %d skipped -> %s" % (len(sbom["components"]), len(skipped), args.output))
        for record in skipped:
            print("skipped %s (%s)" % (record["path"], record["reason"]))
        return 0
    try:
        with open(args.sbom, "r", encoding="utf-8") as handle:
            sbom = json.load(handle)
    except (OSError, ValueError) as exc:
        print("error: cannot load SBOM: %s" % exc, file=sys.stderr)
        return 1
    report = verify_against_baseline(sbom, args.baseline)
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
