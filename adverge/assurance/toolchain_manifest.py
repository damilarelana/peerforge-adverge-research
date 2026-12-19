"""Pinned toolchain / library / checker receipt for a formal artifact.

The module records only facts it can read from the artifact or from a
checker command the caller supplied.  It never invents a version, a commit
or a hash: an absent toolchain file, an unparsable manifest or a missing
checker binary becomes an explicit ``unpinned`` entry plus an
``unavailable_reason``.

``reproducible`` is deliberately weaker than its name suggests: ``True``
means *the pinning facts needed to attempt a replay are on record*, not that
anyone reproduced the run.  A single-host receipt is still only "pinned",
never "cross-machine reproduced"; see ``docs`` and the residual-trust note in
:func:`record`.

Guarantees
----------
* Reads only fixed file names plus an optional ``checker --version``
  subprocess with a hard timeout; no network.
* Never writes to the artifact.
* A missing or empty toolchain fact is reported, not defaulted.

Limits
------
* Version output is free-form text; the first non-empty line is recorded
  verbatim and is not parsed into a semantic version.
* A pin is a claim about bytes, not about what the checker will do with
  them.  Repository substitution/rewrite attacks are out of scope.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from typing import Any, Dict, List, Mapping, Optional

from . import _util

LEAN_TOOLCHAIN_FILE = "lean-toolchain"
LAKE_MANIFEST_FILE = "lake-manifest.json"
LAKEFILE_LEAN = "lakefile.lean"
LAKEFILE_TOML = "lakefile.toml"
PINNED_DEPENDENCIES_FILES = ("pinned_dependencies.txt", "pinned_dependencies.json")

PINNING_DOC = (
    "a pinned manifest makes a replay attempt possible on another machine; "
    "it does not prove the run was reproduced, and it does not make the "
    "checker's verdict correct"
)


def _read_small_text(path: str, limit: int = 1_000_000) -> Dict[str, Any]:
    """Read a fixed-name metadata file; report the reason instead of guessing."""
    if not os.path.isfile(path) or os.path.islink(path):
        return {"present": False, "text": None, "sha256": None,
                "error": "file absent" if not os.path.isfile(path) else "symlink not followed"}
    try:
        size = os.path.getsize(path)
        if size > limit:
            return {"present": True, "text": None, "sha256": None,
                    "error": "size %d exceeds cap %d" % (size, limit)}
        with open(path, "rb") as handle:
            raw = handle.read()
    except OSError as exc:
        return {"present": True, "text": None, "sha256": None,
                "error": "cannot read: %s" % exc}
    return {"present": True, "text": raw.decode("utf-8", errors="replace"),
            "sha256": _util.sha256_bytes(raw), "error": None}


def read_lean_toolchain(artifact_dir: "os.PathLike[str] | str") -> Dict[str, Any]:
    """Return ``{present, value, sha256, error}`` for ``lean-toolchain``."""
    path = os.path.join(os.fspath(artifact_dir), LEAN_TOOLCHAIN_FILE)
    read = _read_small_text(path, limit=64 * 1024)
    value = (read["text"] or "").strip() or None
    return {"present": bool(read["present"]), "value": value,
            "sha256": read["sha256"], "error": read["error"]}


def _package_rev(package: Mapping[str, Any]) -> Optional[str]:
    for key in ("rev", "revision", "commit", "sha", "version"):
        value = package.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def read_lake_manifest(artifact_dir: "os.PathLike[str] | str") -> Dict[str, Any]:
    """Parse ``lake-manifest.json`` honestly.

    Returns ``{present, path, raw_sha256, packages, revs, error}``.  A
    package without a recognised revision is kept with ``rev: None`` so
    "present but unpinned" is distinguishable from "absent".
    """
    path = os.path.join(os.fspath(artifact_dir), LAKE_MANIFEST_FILE)
    read = _read_small_text(path, limit=16 * 1024 * 1024)
    result: Dict[str, Any] = {
        "present": bool(read["present"]),
        "path": LAKE_MANIFEST_FILE,
        "raw_sha256": read["sha256"],
        "packages": [],
        "revs": {},
        "error": read["error"],
    }
    if read["text"] is None:
        return result
    try:
        data = json.loads(read["text"])
    except (json.JSONDecodeError, ValueError) as exc:
        result["error"] = "unparsable JSON: %s" % exc
        return result
    packages = data.get("packages") if isinstance(data, dict) else data
    if not isinstance(packages, list):
        result["error"] = "manifest has no packages list"
        return result
    revs: Dict[str, Optional[str]] = {}
    parsed: List[Dict[str, Any]] = []
    for index, package in enumerate(packages):
        if not isinstance(package, dict):
            result["error"] = "package entry %d is not an object" % index
            continue
        name = package.get("name")
        if not isinstance(name, str) or not name.strip():
            result["error"] = "package entry %d has no name" % index
            continue
        rev = _package_rev(package)
        parsed.append({"name": name.strip(), "rev": rev,
                       "url": package.get("url") or package.get("git")})
        revs[name.strip()] = rev
    result["packages"] = sorted(parsed, key=lambda entry: entry["name"])
    result["revs"] = dict(sorted(revs.items()))
    return result


def read_pinned_dependency_names(artifact_dir: "os.PathLike[str] | str") -> Dict[str, str]:
    """Names of dependencies that are *declared pinned*, with their source.

    Sources: ``lake-manifest.json`` package names, ``require`` statements in
    ``lakefile.lean``/``lakefile.toml``, and an optional
    ``pinned_dependencies.txt`` (one name per line) or
    ``pinned_dependencies.json`` (list or object keys).  Nothing is inferred
    from a name being "standard" or "well known".
    """
    root = os.fspath(artifact_dir)
    pinned: Dict[str, str] = {}
    manifest = read_lake_manifest(root)
    for name in manifest.get("revs") or {}:
        pinned[name] = LAKE_MANIFEST_FILE
    lakefile_lean = _read_small_text(os.path.join(root, LAKEFILE_LEAN))
    if lakefile_lean["text"]:
        for match in re.finditer(r"(?m)^\s*require\s+([A-Za-z_][A-Za-z0-9_'.]*)",
                                 lakefile_lean["text"]):
            pinned.setdefault(match.group(1), LAKEFILE_LEAN)
    lakefile_toml = _read_small_text(os.path.join(root, LAKEFILE_TOML))
    if lakefile_toml["text"]:
        for match in re.finditer(r'(?m)^\s*name\s*=\s*"([^"]+)"', lakefile_toml["text"]):
            pinned.setdefault(match.group(1), LAKEFILE_TOML)
    text_pins = _read_small_text(os.path.join(root, "pinned_dependencies.txt"))
    if text_pins["text"]:
        for line in text_pins["text"].splitlines():
            name = line.strip()
            if name and not name.startswith("#"):
                pinned.setdefault(name, "pinned_dependencies.txt")
    json_pins = _read_small_text(os.path.join(root, "pinned_dependencies.json"))
    if json_pins["text"]:
        try:
            data = json.loads(json_pins["text"])
        except (json.JSONDecodeError, ValueError):
            data = None
        if isinstance(data, list):
            for name in data:
                if isinstance(name, str) and name.strip():
                    pinned.setdefault(name.strip(), "pinned_dependencies.json")
        elif isinstance(data, dict):
            for name in data:
                if isinstance(name, str) and name.strip():
                    pinned.setdefault(name.strip(), "pinned_dependencies.json")
    return dict(sorted(pinned.items()))


def _checker_receipt(checker: Any, timeout: float) -> Dict[str, Any]:
    """Run ``<checker> --version`` with a bound; never fabricate a version."""
    if checker is None:
        return {"command": None, "available": False, "version": None, "exit": None,
                "reason": "no checker command supplied"}
    try:
        argv = _util.normalize_command(checker)
    except ValueError as exc:
        return {"command": None, "available": False, "version": None, "exit": None,
                "reason": "invalid checker command: %s" % exc}
    # The version probe runs in a private temporary directory: its HOME and
    # TMPDIR must never be the caller's checkout, or a "read-only" probe would
    # write cache directories beside the toolchain file.
    with tempfile.TemporaryDirectory(prefix="adverge-toolchain-probe-") as base:
        run = _util.run_command(argv + ["--version"], cwd=base,
                                env=_util.clean_env(base), timeout=timeout)
    if not run["available"]:
        return {"command": argv, "available": False, "version": None,
                "exit": run["exit"], "reason": run["spawn_error"],
                "timed_out": run["timed_out"]}
    output = (run["stdout_tail"] or "").strip() or (run["stderr_tail"] or "").strip()
    first_line = output.splitlines()[0].strip() if output else ""
    return {
        "command": argv,
        "available": True,
        "version": first_line or None,
        "exit": run["exit"],
        "reason": None if (run["exit"] == 0 and first_line)
        else ("non-zero exit %s" % run["exit"] if run["exit"] != 0 else "no version output"),
        "timed_out": run["timed_out"],
    }


def record(
    artifact_dir: "os.PathLike[str] | str",
    checker: Any = None,
    extra: Optional[Mapping[str, Any]] = None,
    *,
    timeout: float = 15.0,
) -> Dict[str, Any]:
    """Record the pinned facts a replay would need, and say what is missing.

    ``checker`` is an optional command (string or argv list) invoked as
    ``<checker> --version``.  ``extra`` pins caller-known facts verbatim
    (for example ``{"judge_version": "nanoda 0.4.2"}``); the package does not
    interpret them.

    Returns ``{pinned, unpinned, checker, artifact_sha256, reproducible,
    unavailable_reason}``.  ``unpinned`` is a sorted list of human-readable
    reasons, and ``unavailable_reason`` explains a ``reproducible=False``
    result.
    """
    root = os.fspath(artifact_dir)
    pinned: Dict[str, Any] = {}
    unpinned: List[str] = []
    unavailable_reason: Optional[str] = None

    if not os.path.isdir(root):
        return {
            "pinned": {},
            "unpinned": ["artifact directory does not exist: %s" % os.path.abspath(root)],
            "checker": {"command": None, "available": False, "version": None,
                        "reason": "artifact directory does not exist"},
            "artifact_sha256": None,
            "reproducible": False,
            "unavailable_reason": "artifact directory does not exist",
            "pinning_doc": PINNING_DOC,
        }

    artifact_sha256 = _util.source_tree_digest(root)
    if artifact_sha256 is None:
        unpinned.append("no formal source files to hash")

    lean = read_lean_toolchain(root)
    if lean["value"]:
        pinned["lean_toolchain"] = lean["value"]
        pinned["lean_toolchain_sha256"] = lean["sha256"]
    else:
        unpinned.append("lean-toolchain absent or empty")

    manifest = read_lake_manifest(root)
    if manifest.get("error"):
        unpinned.append("lake-manifest.json: %s" % manifest["error"])
    elif manifest.get("present"):
        revs = manifest.get("revs") or {}
        pinned["lake_manifest_revs"] = revs
        pinned["lake_manifest_sha256"] = manifest.get("raw_sha256")
        for name, rev in revs.items():
            if rev is None:
                unpinned.append("lake package %r has no revision" % name)
    else:
        unpinned.append("lake-manifest.json absent")

    checker_receipt = _checker_receipt(checker, timeout)
    if checker_receipt.get("version") and checker_receipt.get("exit") == 0:
        pinned["checker"] = {
            "command": checker_receipt["command"],
            "version": checker_receipt["version"],
            "exit": checker_receipt["exit"],
        }
    elif checker is not None:
        unpinned.append("checker version unavailable: %s"
                        % (checker_receipt.get("reason") or "unknown reason"))

    if extra:
        for key in sorted(extra):
            pinned[str(key)] = extra[key]

    has_lean_pins = bool(pinned.get("lean_toolchain"))
    has_manifest_pin = bool(pinned.get("lake_manifest_revs"))
    has_checker_pin = bool(pinned.get("checker"))
    has_extra_pin = bool(extra)
    reproducible = bool(
        artifact_sha256 is not None
        and (has_checker_pin or has_lean_pins or has_manifest_pin or has_extra_pin)
    )
    if artifact_sha256 is None:
        unavailable_reason = "nothing was pinned: the artifact has no formal source files"
    elif not reproducible:
        unavailable_reason = ("nothing was pinned: no lean-toolchain, no lake-manifest "
                              "revision and no checker version were available")
    return {
        "pinned": dict(sorted(pinned.items())),
        "unpinned": sorted(unpinned),
        "checker": checker_receipt,
        "artifact_sha256": artifact_sha256,
        "reproducible": reproducible,
        "unavailable_reason": unavailable_reason,
        "pinning_doc": PINNING_DOC,
    }
