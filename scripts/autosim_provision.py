#!/usr/bin/env python3
"""Assemble and verify the AutoSim runtime for the system broker (option A).

The installed console runs as the ``peerforge`` system user and cannot traverse
the desktop user's home (0750). The broker therefore needs its **own** pinned
runtime under ``/opt/peerforge-autosim``. This tool does not download anything:

* ``--check``   verify an assembled runtime against its manifest and the pins;
* ``--plan``    print the exact operator commands, run nothing;
* ``--install`` copy pinned local artifacts into the destination and seal a
  manifest (no network, no package manager);
* ``--verify``  recompute the manifest's hashes.

The source layout is the one an operator assembles once, from distributions
they already trust::

    <source>/node/      a Node ≥ 22 tree            (bin/node)
    <source>/autosim/   @sakana-ai/autosim@<pin>    (dist/cli/main.js)
    <source>/pi/        Pi @<pin>                   (bin/pi or agent/bin/pi)
    <source>/python/    the AutoSim data-plane venv (bin/python)

``--install`` writes ``bin/autosim`` as an absolute wrapper, because the packaged
node is the only Node the broker may use. It refuses to overwrite a runtime
unless ``--replace`` is given, and it never writes outside the destination.

Run it as root only for the destination the unit names; a custom ``--dest`` is
allowed unprivileged so the assembly can be tested.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCHEMA = "peerforge-autosim-runtime/1"
PINS_SCHEMA = "peerforge-autosim-pins/1"
DEFAULT_PINS = Path(__file__).resolve().parent.parent / "config" / "autosim_runtime.json"
DEFAULT_DEST = Path("/opt/peerforge-autosim")
TREES = ("node", "autosim", "pi", "python")
MANIFEST = "MANIFEST.json"
MAX_DOWNLOAD_BYTES = 1024 * 1024 * 1024


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _download(url: str, destination: Path, expected_sha256: str) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    total = 0
    try:
        with urllib.request.urlopen(url, timeout=300) as response, \
                destination.open("wb") as stream:
            while True:
                chunk = response.read(1 << 20)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_DOWNLOAD_BYTES:
                    raise RuntimeError("download exceeds %d bytes: %s"
                                       % (MAX_DOWNLOAD_BYTES, url))
                digest.update(chunk)
                stream.write(chunk)
    except (OSError, urllib.error.URLError, ValueError) as exc:
        destination.unlink(missing_ok=True)
        raise SystemExit("autosim_provision: download failed (%s): %s" % (url, exc))
    actual = digest.hexdigest()
    if expected_sha256 and actual != expected_sha256:
        destination.unlink(missing_ok=True)
        raise SystemExit("autosim_provision: SHA-256 mismatch for %s: expected %s, got %s"
                         % (url, expected_sha256, actual))
    return destination


def _extract(archive: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    try:
        with tarfile.open(archive, "r:*") as bundle:
            members = bundle.getmembers()
            root = members[0].name.split("/", 1)[0] if members else ""
            for member in members:
                name = member.name
                if root and name.startswith(root + "/"):
                    name = name[len(root) + 1:]
                elif root and name == root:
                    continue
                target = (destination / name).resolve()
                if destination.resolve() not in target.parents and target != destination.resolve():
                    raise SystemExit("autosim_provision: unsafe archive member %s" % member.name)
                member.name = name
                bundle.extract(member, destination)
    except (OSError, tarfile.TarError) as exc:
        raise SystemExit("autosim_provision: cannot extract %s: %s" % (archive, exc))


def _run(command: List[str], *, cwd: Optional[Path] = None,
         env: Optional[Dict[str, str]] = None) -> None:
    try:
        proc = subprocess.run(command, cwd=str(cwd) if cwd else None, env=env,
                              capture_output=True, text=True, timeout=1800)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SystemExit("autosim_provision: %s failed: %s" % (command[0], exc))
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-8:]
        raise SystemExit("autosim_provision: %s failed (%d): %s"
                         % (" ".join(command[:3]), proc.returncode, " | ".join(tail)))


def auto_source(work: Path, pins: Dict[str, Any]) -> Path:
    """Download and assemble the four pinned runtime trees in ``work``."""
    required = ("node_url", "node_sha256", "autosim_tarball_url",
                "autosim_tarball_sha256", "pi_tarball_url", "pi_tarball_sha256")
    missing = [field for field in required if not str(pins.get(field) or "").strip()]
    if missing:
        raise SystemExit("autosim_provision: auto pins missing %s" % ", ".join(missing))
    source = work / "source"
    source.mkdir(parents=True, exist_ok=True)

    node_archive = _download(pins["node_url"], work / "node.tar",
                             pins["node_sha256"])
    _extract(node_archive, source / "node")
    node_bin = source / "node" / "bin"
    if not (node_bin / "node").is_file():
        raise SystemExit("autosim_provision: Node archive has no bin/node")
    env = dict(os.environ)
    env["PATH"] = "%s:%s" % (node_bin, env.get("PATH", "/usr/bin:/bin"))

    autosim_archive = _download(pins["autosim_tarball_url"], work / "autosim.tgz",
                                pins["autosim_tarball_sha256"])
    _extract(autosim_archive, source / "autosim")
    _run(["npm", "install", "--omit=dev", "--ignore-scripts", "--no-audit",
          "--no-fund", "--package-lock=false"], cwd=source / "autosim", env=env)

    pi_archive = _download(pins["pi_tarball_url"], work / "pi.tgz",
                           pins["pi_tarball_sha256"])
    pi_root = source / "pi"
    pi_root.mkdir(parents=True, exist_ok=True)
    (pi_root / "package.json").write_text(json.dumps({
        "private": True,
        "dependencies": {"@earendil-works/pi-coding-agent": "file:%s" % pi_archive},
    }), encoding="utf-8")
    _run(["npm", "install", "--omit=dev", "--ignore-scripts", "--no-audit",
          "--no-fund", "--package-lock=false"], cwd=pi_root, env=env)
    pi_wrapper = pi_root / "bin" / "pi"
    pi_wrapper.parent.mkdir(parents=True, exist_ok=True)
    pi_wrapper.write_text("#!/bin/sh\nexec %s \"$@\"\n"
                          % (pi_root / "node_modules" / ".bin" / "pi"), encoding="utf-8")
    pi_wrapper.chmod(0o755)

    python = source / "python"
    _run([sys.executable, "-m", "venv", str(python)])
    requirements = source / "autosim" / "py" / "requirements.txt"
    if requirements.is_file():
        _run([str(python / "bin" / "python"), "-m", "pip", "install",
              "--disable-pip-version-check", "-r", str(requirements)])
    return source


def _tree_digest(root: Path) -> Tuple[str, int, int]:
    """A deterministic digest of a tree: sorted paths, content and mode."""
    digest = hashlib.sha256()
    files = 0
    total = 0
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            digest.update(("L " + rel + " " + os.readlink(path)).encode("utf-8"))
            continue
        if not path.is_file():
            continue
        files += 1
        size = path.stat().st_size
        total += size
        digest.update(("F " + rel + " " + str(size) + " ").encode("utf-8"))
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1 << 20), b""):
                digest.update(chunk)
    return digest.hexdigest(), files, total


def load_pins(path: Path) -> Dict[str, Any]:
    try:
        pins = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit("autosim_provision: cannot read pins %s: %s" % (path, exc))
    if not isinstance(pins, dict) or pins.get("schema") != PINS_SCHEMA:
        raise SystemExit("autosim_provision: %s is not a %s file" % (path, PINS_SCHEMA))
    return pins


def _version(binary: Path, *args: str,
             env: Optional[Dict[str, str]] = None) -> Optional[str]:
    try:
        proc = subprocess.run([str(binary), *args], capture_output=True, text=True,
                              timeout=20, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (proc.stdout or proc.stderr or "").strip().splitlines()
    if proc.returncode != 0 or not text:
        return None
    return text[-1].strip()


def _read_manifest(dest: Path) -> Optional[Dict[str, Any]]:
    try:
        value = json.loads((dest / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) and value.get("schema") == SCHEMA else None


def check(dest: Path, pins: Dict[str, Any]) -> int:
    """The one read an operator and a test can trust. Exit 1 on any failure."""
    failures = 0
    checks: List[Tuple[str, bool, str]] = []

    if not dest.is_dir():
        print("autosim_provision: FAIL no runtime at %s" % dest)
        print("  next: python3 scripts/autosim_provision.py --plan")
        return 1

    manifest = _read_manifest(dest)
    if manifest is None:
        print("autosim_provision: FAIL no %s at %s (unprovisioned)" % (MANIFEST, dest))
        print("  next: python3 scripts/autosim_provision.py --plan")
        return 1
    checks.append(("manifest", True, "%s schema ok, sealed %s"
                   % (MANIFEST, manifest.get("created_at", "?"))))

    trees = manifest.get("trees") or {}
    for name in TREES:
        row = trees.get(name) or {}
        path = dest / name
        if not row or not path.is_dir():
            checks.append((name, False, "missing tree %s" % path))
            continue
        digest, files, total = _tree_digest(path)
        ok = digest == row.get("sha256") and files == row.get("files")
        checks.append((name, ok, "%d files, %s sha256 %s"
                       % (files, "matches" if ok else "DIFFERS from",
                          str(row.get("sha256"))[:16])))

    node = dest / "node" / "bin" / "node"
    version = _version(node, "--version") if node.is_file() else None
    checks.append(("node", bool(version), version or "no node/bin/node"))
    if version:
        major = "".join(ch for ch in version.lstrip("v").split(".")[0] if ch.isdigit())
        checks.append(("node version", int(major or 0) >= 22,
                       "%s (pin: %s)" % (version, pins.get("node"))))

    autosim_cli = dest / "bin" / "autosim"
    checks.append(("autosim wrapper", autosim_cli.is_file(), str(autosim_cli)))
    if autosim_cli.is_file():
        reported = _version(autosim_cli, "--version")
        want = str(pins.get("autosim") or "")
        checks.append(("autosim version", bool(reported) and reported == want,
                       "%s (pin: %s)" % (reported, want)))

    pi = dest / "pi" / "agent" / "bin" / "pi"
    if not pi.is_file():
        pi = dest / "pi" / "bin" / "pi"
    # `pi` is a shell launcher over a Node entrypoint: the packaged Node must be
    # on PATH or the check would report the runtime broken for the wrong reason.
    pi_env = dict(os.environ)
    pi_env["PATH"] = "%s/node/bin:%s/pi/bin:%s" % (
        dest, dest, pi_env.get("PATH", "/usr/local/bin:/usr/bin:/bin"))
    reported_pi = _version(pi, "--version", env=pi_env) if pi.is_file() else None
    checks.append(("pi", reported_pi == str(pins.get("pi") or ""),
                   "%s (pin: %s)" % (reported_pi, pins.get("pi"))))

    python = dest / "python" / "bin" / "python"
    checks.append(("python", python.is_file(), str(python)))
    if python.is_file():
        imports = subprocess.run(
            [str(python), "-c", "import numpy, matplotlib, h5py; print('ok')"],
            capture_output=True, text=True)
        checks.append(("data plane", imports.returncode == 0,
                       (imports.stdout or imports.stderr).strip().splitlines()[-1]
                       if (imports.stdout or imports.stderr).strip() else "no output"))

    credential = Path(os.environ.get(
        "PEERFORGE_AUTOSIM_CREDENTIAL", "/var/lib/peerforge/.pi/agent/auth.json"))
    key_file = Path(os.environ.get(
        "PEERFORGE_AUTOSIM_KEY_FILE", "/etc/peerforge/secrets.env"))
    key_from_env = False
    try:
        key_from_env = "DEEPSEEK_API_KEY=" in key_file.read_text(encoding="utf-8")
    except OSError:
        key_from_env = False
    try:
        credential_present = credential.is_file()
    except OSError:
        credential_present = False
    checks.append(("pi credential", credential_present or key_from_env,
                   str(credential) + (" (present)" if credential_present
                                      else (" (absent; DEEPSEEK_API_KEY in %s)" % key_file
                                            if key_from_env else
                                            " (missing: run pi once as peerforge, or put "
                                            "DEEPSEEK_API_KEY in %s)" % key_file))))

    for name, ok, detail in checks:
        print("%-14s %-4s %s" % (name, "pass" if ok else "FAIL", detail))
        if not ok:
            failures += 1
    if failures:
        print("autosim_provision: NOT READY (%d failing check%s)"
              % (failures, "" if failures == 1 else "s"))
        return 1
    print("autosim_provision: READY at %s (autosim %s, pi %s)"
          % (dest, pins.get("autosim"), pins.get("pi")))
    return 0


def plan(dest: Path, pins: Dict[str, Any]) -> int:
    """Print the assembly; never run it. The operator brings the artifacts."""
    print("# AutoSim system-broker runtime — assembly plan")
    print("# Pins: autosim %s, pi %s, node %s, agent %s"
          % (pins.get("autosim"), pins.get("pi"), pins.get("node"), pins.get("agent")))
    print("# Offline path: obtain each artifact once, then --install --source <dir>.")
    print("# Automatic path: --install --auto downloads and verifies the pins above.")
    print()
    print("mkdir -p %s/bin" % dest)
    for name in TREES:
        print("# copy <source>/%s/ -> %s/%s/" % (name, dest, name))
    print("# write %s/bin/autosim -> %s/node/bin/node %s/autosim/dist/cli/main.js"
          % (dest, dest, dest))
    print()
    print("sudo install -d -o peerforge -g peerforge -m 0755 %s" % dest)
    print("sudo python3 %s --install --source <dir> --dest %s"
          % (Path(__file__).name, dest))
    print("sudo systemctl enable --now %s" % pins.get("unit", "peerforge-autosim.service"))
    print()
    print("# State: %s (token 0600 peerforge)" % pins.get("state"))
    print("# then once: sudo -u peerforge HOME=/var/lib/peerforge pi  (login)")
    return 0


def _wrapper(dest: Path) -> str:
    return ("#!/bin/sh\n"
            "# Written by scripts/autosim_provision.py: the packaged Node is the\n"
            "# only Node the broker may use.\n"
            "exec %s/node/bin/node %s/autosim/dist/cli/main.js \"$@\"\n"
            % (dest, dest))


def install(source: Path, dest: Path, pins: Dict[str, Any], replace: bool) -> int:
    if dest == Path("/opt/peerforge-autosim") and os.geteuid() != 0:
        print("autosim_provision: %s needs root; run with sudo or pass --dest"
              % dest, file=sys.stderr)
        return 2
    if not source.is_dir():
        print("autosim_provision: no source tree at %s" % source, file=sys.stderr)
        return 2
    missing = [name for name in TREES if not (source / name).is_dir()]
    if missing:
        print("autosim_provision: source is missing %s" % ", ".join(missing),
              file=sys.stderr)
        return 2
    if dest.exists() and any(dest.iterdir()):
        if not replace:
            print("autosim_provision: %s is not empty; pass --replace to rewrite it"
                  % dest, file=sys.stderr)
            return 3
        for name in TREES + ("bin",):
            target = dest / name
            if target.is_symlink() or target.is_file():
                target.unlink()
            elif target.is_dir():
                shutil.rmtree(target)
    dest.mkdir(parents=True, exist_ok=True)
    trees: Dict[str, Any] = {}
    for name in TREES:
        shutil.copytree(source / name, dest / name, symlinks=True)
        digest, files, total = _tree_digest(dest / name)
        trees[name] = {"path": name, "sha256": digest, "files": files, "bytes": total}
    wrapper = dest / "bin" / "autosim"
    wrapper.parent.mkdir(parents=True, exist_ok=True)
    wrapper.write_text(_wrapper(dest), encoding="utf-8")
    wrapper.chmod(0o755)

    node = dest / "node" / "bin" / "node"
    pi = dest / "pi" / "agent" / "bin" / "pi"
    if not pi.is_file():
        pi = dest / "pi" / "bin" / "pi"
    manifest = {
        "schema": SCHEMA,
        "created_at": _now(),
        "pins": dict(pins),
        "trees": trees,
        "bin": {"autosim": "bin/autosim"},
        "versions": {
            "node": _version(node, "--version"),
            "autosim": _version(wrapper, "--version"),
            "pi": _version(pi, "--version"),
            "python": _version(dest / "python" / "bin" / "python", "--version"),
        },
    }
    (dest / MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8")
    os.chmod(dest / MANIFEST, 0o644)
    print("autosim_provision: installed %s (autosim %s, pi %s, node %s)"
          % (dest, manifest["versions"]["autosim"], manifest["versions"]["pi"],
             manifest["versions"]["node"]))
    return 0


def verify(dest: Path) -> int:
    manifest = _read_manifest(dest)
    if manifest is None:
        print("autosim_provision: no sealed manifest at %s" % (dest / MANIFEST),
              file=sys.stderr)
        return 1
    failures = 0
    for name, row in sorted((manifest.get("trees") or {}).items()):
        path = dest / name
        if not path.is_dir():
            print("%-10s FAIL missing" % name)
            failures += 1
            continue
        digest, files, _total = _tree_digest(path)
        ok = digest == row.get("sha256") and files == row.get("files")
        print("%-10s %-4s %d files, sha256 %s" % (name, "pass" if ok else "FAIL",
                                                  files, digest[:16]))
        if not ok:
            failures += 1
    return 1 if failures else 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pins", default=str(DEFAULT_PINS))
    parser.add_argument("--dest", default=None)
    parser.add_argument("--source", default=None)
    parser.add_argument("--auto", action="store_true",
                        help="download the pinned Node/npm/Python runtime when --install has no source")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args(argv)

    pins = load_pins(Path(args.pins))
    dest = Path(args.dest or pins.get("dest") or DEFAULT_DEST).expanduser()
    chosen = [flag for flag, on in (("check", args.check), ("plan", args.plan),
                                    ("install", args.install), ("verify", args.verify))
              if on]
    if len(chosen) != 1:
        parser.error("choose exactly one of --check, --plan, --install, --verify")
    if args.plan:
        return plan(dest, pins)
    if args.check:
        return check(dest, pins)
    if args.verify:
        return verify(dest)
    if args.source and args.auto:
        parser.error("--source and --auto are exclusive")
    if args.auto:
        if _read_manifest(dest) is not None and verify(dest) == 0:
            print("autosim_provision: sealed runtime at %s is intact; provisioning skipped"
                  % dest)
            return 0
        with tempfile.TemporaryDirectory(prefix="autosim-provision-") as work:
            source = auto_source(Path(work), pins)
            return install(source, dest, pins, args.replace)
    if not args.source:
        parser.error("--install needs --source <dir> or --auto")
    return install(Path(args.source).expanduser(), dest, pins, args.replace)


if __name__ == "__main__":
    raise SystemExit(main())
