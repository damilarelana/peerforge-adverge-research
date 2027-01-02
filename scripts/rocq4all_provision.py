#!/usr/bin/env python3
"""Auto-provision the pinned Rocq4All native checker for the default service.

The .deb ships this provisioner, not the ~multi-hundred-MB opam switch and
Rocq4All build tree. ``--install --auto`` downloads the pinned opam packages
and Rocq4All commit, applies the compatibility patch, builds ``checker.exe``,
and seals it under ``/opt/rocq4all``. ``--check`` is offline and verifies the
sealed manifest and executable. ``--install --source`` seals a prebuilt tree
for offline hosts and tests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
PINS_SCHEMA = "peerforge-rocq4all-pins/1"
SCHEMA = "peerforge-rocq4all-runtime/1"
DEFAULT_PINS = ROOT / "config" / "rocq4all_runtime.json"
DEFAULT_DEST = Path("/opt/rocq4all")
MANIFEST = "MANIFEST.json"
CHECKER = "bin/rocq4all-checker"


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_pins(path: Path) -> Dict[str, Any]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit("rocq4all_provision: cannot read pins %s: %s" % (path, exc))
    if not isinstance(payload, dict) or payload.get("schema") != PINS_SCHEMA:
        raise SystemExit("rocq4all_provision: %s is not a %s file" % (path, PINS_SCHEMA))
    for field in ("dest", "state", "unit", "source_url", "source_commit", "patch",
                  "rocq_url", "rocq_commit", "stdlib_url", "stdlib_commit",
                  "micromega_url", "micromega_commit", "equations_url",
                  "equations_commit", "ocaml"):
        if not str(payload.get(field) or "").strip():
            raise SystemExit("rocq4all_provision: pins missing %s" % field)
    return payload


def _run(command: List[str], *, cwd: Optional[Path] = None,
         env: Optional[Dict[str, str]] = None, timeout: int = 5400) -> None:
    try:
        proc = subprocess.run(command, cwd=str(cwd) if cwd else None, env=env,
                              capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SystemExit("rocq4all_provision: %s failed: %s" % (command[0], exc))
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-12:]
        raise SystemExit("rocq4all_provision: %s failed (%d): %s"
                         % (" ".join(command[:4]), proc.returncode, " | ".join(tail)))


def _manifest(dest: Path) -> Optional[Dict[str, Any]]:
    try:
        payload = json.loads((dest / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) and payload.get("schema") == SCHEMA else None


def check(dest: Path) -> int:
    manifest = _manifest(dest)
    if manifest is None:
        print("rocq4all_provision: FAIL no sealed manifest at %s" % (dest / MANIFEST))
        return 1
    checker = dest / CHECKER
    if not checker.is_file() or not os.access(checker, os.X_OK):
        print("rocq4all_provision: FAIL missing executable %s" % checker)
        return 1
    actual = _sha256(checker)
    if actual != manifest.get("checker_sha256"):
        print("rocq4all_provision: FAIL checker checksum differs from manifest")
        return 1
    print("rocq4all_provision: READY at %s (checker sha256 %s)"
          % (dest, actual[:16]))
    return 0


def _build_auto(work: Path, pins: Dict[str, Any]) -> Path:
    for tool in ("opam", "git", "make", "python3"):
        if not shutil.which(tool):
            raise SystemExit("rocq4all_provision: missing host tool %s" % tool)
    opam_root = work / "opam"
    switch = "rocq4all"
    env = dict(os.environ)
    env["OPAMROOT"] = str(opam_root)
    env["OPAMSWITCH"] = switch
    env["OPAMYES"] = "1"
    _run(["opam", "init", "--bare", "--disable-sandboxing", "--no-setup", "--yes"],
         env=env)
    _run(["opam", "switch", "create", switch, pins["ocaml"], "--yes"], env=env)
    for name, url, commit in (
        ("rocq-core", pins["rocq_url"], pins["rocq_commit"]),
        ("rocq-runtime", pins["rocq_url"], pins["rocq_commit"]),
        ("rocq-stdlib", pins["stdlib_url"], pins["stdlib_commit"]),
        ("rocq-equations", pins["equations_url"], pins["equations_commit"]),
        ("rocq-micromega-plugin", pins["micromega_url"], pins["micromega_commit"]),
    ):
        _run(["opam", "pin", "add", "-n", name,
              "git+%s#%s" % (url, commit), "--yes"], env=env)
    _run(["opam", "install", "--yes", "rocq-core", "rocq-runtime", "rocq-stdlib",
          "rocq-equations", "rocq-micromega-plugin"], env=env)

    source = work / "Rocq4All"
    _run(["git", "clone", pins["source_url"], str(source)])
    _run(["git", "checkout", pins["source_commit"]], cwd=source)
    patch = Path(pins["patch"])
    if not patch.is_absolute():
        patch = ROOT / patch
    if not patch.is_file():
        raise SystemExit("rocq4all_provision: missing patch %s" % patch)
    _run(["git", "apply", str(patch)], cwd=source)
    _run(["opam", "exec", "--", "./configure.sh", "local"], cwd=source, env=env)
    jobs = max(1, min(8, os.cpu_count() or 4))
    _run(["opam", "exec", "--", "make", "-j%d" % jobs, "pipeline"], cwd=source, env=env)
    checker = source / "pipeline" / "checker.exe"
    if not checker.is_file():
        raise SystemExit("rocq4all_provision: build did not produce pipeline/checker.exe")
    return checker


def install(checker_source: Path, dest: Path, pins: Dict[str, Any],
            replace: bool) -> int:
    if dest == DEFAULT_DEST and os.geteuid() != 0:
        print("rocq4all_provision: %s needs root; run with sudo or pass --dest"
              % dest, file=sys.stderr)
        return 2
    if not checker_source.is_file():
        print("rocq4all_provision: no checker at %s" % checker_source, file=sys.stderr)
        return 2
    if check(dest) == 0 and not replace:
        return 0
    existing = dest / CHECKER
    if (existing.is_file() and _manifest(dest) is None and not replace
            and _sha256(existing) == _sha256(checker_source)):
        target = existing
    elif dest.exists() and any(dest.iterdir()) and not replace:
        print("rocq4all_provision: %s is not empty; pass --replace" % dest,
              file=sys.stderr)
        return 3
    else:
        if dest.exists():
            shutil.rmtree(dest)
        (dest / "bin").mkdir(parents=True, exist_ok=True)
        target = dest / CHECKER
        shutil.copy2(checker_source, target)
    target.chmod(0o755)
    manifest = {
        "schema": SCHEMA,
        "created_at": _now(),
        "pins": dict(pins),
        "checker": CHECKER,
        "checker_sha256": _sha256(target),
    }
    (dest / MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8")
    os.chmod(dest / MANIFEST, 0o644)
    print("rocq4all_provision: installed %s (checker sha256 %s)"
          % (dest, manifest["checker_sha256"][:16]))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pins", default=str(DEFAULT_PINS))
    parser.add_argument("--dest", default=None)
    parser.add_argument("--source", default=None)
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args(argv)
    pins = load_pins(Path(args.pins))
    dest = Path(args.dest or pins.get("dest") or DEFAULT_DEST).expanduser()
    if args.check:
        return check(dest)
    if not args.install:
        parser.error("choose --check or --install")
    if check(dest) == 0 and not args.replace:
        return 0
    if args.source and args.auto:
        parser.error("--source and --auto are exclusive")
    if args.source:
        source = Path(args.source).expanduser()
        if source.is_dir():
            candidate = source / "pipeline" / "checker.exe"
            if not candidate.is_file():
                candidate = source / "bin" / "rocq4all-checker"
            checker = candidate
        else:
            checker = source
        return install(checker, dest, pins, args.replace)
    if args.auto:
        with tempfile.TemporaryDirectory(prefix="rocq4all-provision-") as work:
            checker = _build_auto(Path(work), pins)
            return install(checker, dest, pins, args.replace)
    parser.error("--install needs --source <path> or --auto")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
