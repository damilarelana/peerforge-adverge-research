#!/usr/bin/env python3
"""Provision the pinned default-enabled SpecDeck runtime for the local service.

The package bundles this provisioner, not the runtime.  It downloads only the
pinned upstream archive and official pinned Node archive, verifies their
SHA-256 digests, and delegates the pinned scientific Python environment to
SpecDeck's own ``runtime setup`` (which verifies ``uv`` and uses its locked
``uv.lock``).  Everything is installed under ``/opt/specdeck`` as root-owned
read-only content; user reports stay outside that tree.

    --plan      print the exact download/install actions, touch nothing
    --check     verify an existing install (no network)
    --check --deep  also run SpecDeck's scientific runtime doctor
    --install   download, verify, configure and seal an install
    --replace   allow --install to replace an existing destination

The provisioner is intentionally idempotent and fail-closed.  A failed
download/verification leaves no sealed manifest, so the service condition and
`--check` never claim a partial install is ready.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Iterable, List, Optional, Tuple

SCHEMA = "peerforge-specdeck-runtime/1"
PINS_SCHEMA = "peerforge-specdeck-pins/1"
# The system-installer manifest schema is accepted verbatim so an existing
# /opt/specdeck install from the repository installer is kept, not rewritten.
MANIFEST_SCHEMAS = (SCHEMA, "specdeck-system-install/1")
DEFAULT_PINS = Path(__file__).resolve().parent.parent / "config" / "specdeck_runtime.json"
DEFAULT_DEST = Path("/opt/specdeck")
DEFAULT_SKILLS = Path("/usr/local/share/agents/skills")
MANIFEST = "manifest.json"
MAX_ARCHIVE_BYTES = 768 * 1024 * 1024
NODE_REQUIRED_MAJOR = 22


class ProvisionError(RuntimeError):
    """A measured provisioning failure with a user-readable message."""


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_pins(path: Path) -> Dict[str, Any]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProvisionError("cannot read pins %s: %s" % (path, exc)) from exc
    if not isinstance(payload, dict) or payload.get("schema") != PINS_SCHEMA:
        raise ProvisionError("%s is not a %s file" % (path, PINS_SCHEMA))
    for field in ("commit", "archive_url", "archive_sha256", "plugin_subdir", "dest"):
        if not str(payload.get(field) or "").strip():
            raise ProvisionError("pins %s is missing %s" % (path, field))
    return payload


def _platform_token() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    mapping = {
        ("linux", "x86_64"): "linux-x64",
        ("linux", "amd64"): "linux-x64",
        ("linux", "aarch64"): "linux-arm64",
        ("linux", "arm64"): "linux-arm64",
        ("darwin", "x86_64"): "darwin-x64",
        ("darwin", "arm64"): "darwin-arm64",
    }
    token = mapping.get((system, machine))
    if not token:
        raise ProvisionError("unsupported platform for the optional SpecDeck runtime: %s/%s"
                             % (system, machine))
    return token


def _node_pin(plugin: Path, platform_token: str) -> Tuple[str, str]:
    table = plugin / "runtime" / "node-releases.txt"
    try:
        lines = table.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ProvisionError("cannot read SpecDeck Node pin table %s: %s" % (table, exc)) from exc
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = line.split()
        if len(fields) >= 4 and fields[1] == platform_token and fields[3] == "tar.gz":
            return fields[0], fields[2]
    raise ProvisionError("SpecDeck Node pin table has no %s release" % platform_token)


def _download(url: str, destination: Path, expected_sha256: str,
              *, timeout: float = 300.0) -> Path:
    """Download one URL with a bounded size and SHA-256 verification."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "peerforge-specdeck-provision/1",
                 "Accept": "application/octet-stream"})
    digest = hashlib.sha256()
    total = 0
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, \
                destination.open("wb") as stream:
            while True:
                chunk = response.read(1 << 20)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_ARCHIVE_BYTES:
                    raise ProvisionError("download exceeds %d bytes: %s"
                                         % (MAX_ARCHIVE_BYTES, url))
                digest.update(chunk)
                stream.write(chunk)
    except (OSError, urllib.error.URLError, ValueError) as exc:
        try:
            destination.unlink()
        except OSError:
            pass
        raise ProvisionError("download failed (%s): %s" % (url, exc)) from exc
    actual = digest.hexdigest()
    if expected_sha256 and actual != expected_sha256:
        destination.unlink(missing_ok=True)
        raise ProvisionError("SHA-256 mismatch for %s: expected %s, got %s"
                             % (url, expected_sha256, actual))
    return destination


def _safe_rel_path(member_name: str) -> PurePosixPath:
    path = PurePosixPath(member_name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ProvisionError("unsafe archive member path: %r" % member_name)
    return path


def _extract_plugin(archive: Path, destination: Path, subdir: str) -> Path:
    """Extract only ``<top>/<subdir>/`` from the pinned source archive."""
    wanted = PurePosixPath(subdir).parts
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    found = False
    with tarfile.open(archive, "r:gz") as bundle:
        for member in bundle.getmembers():
            rel = _safe_rel_path(member.name)
            parts = rel.parts
            if len(parts) < 1 + len(wanted):
                continue
            if len(parts) > 1 and tuple(parts[1:1 + len(wanted)]) != wanted:
                continue
            inside = PurePosixPath(*parts[1 + len(wanted):])
            if not inside.parts:
                if not member.isdir():
                    raise ProvisionError("plugin root is not a directory: %s" % member.name)
                found = True
                continue
            target = destination / inside
            try:
                target.relative_to(destination)
            except ValueError as exc:
                raise ProvisionError("archive member escapes plugin root: %s" % member.name) from exc
            if member.issym() or member.islnk() or member.isdev():
                raise ProvisionError("linked/device archive members are refused: %s" % member.name)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                found = True
                continue
            if not member.isfile():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            source = bundle.extractfile(member)
            if source is None:
                continue
            with source, target.open("wb") as stream:
                shutil.copyfileobj(source, stream, 1 << 20)
            mode = stat.S_IMODE(member.mode)
            os.chmod(target, 0o755 if mode & 0o111 else 0o644)
            found = True
    if not found:
        raise ProvisionError("source archive has no %s tree" % subdir)
    for required in ("plugin.json", "src/mcp-launch.mjs", "runtime/node-releases.txt"):
        if not (destination / required).is_file():
            raise ProvisionError("plugin archive is missing %s" % required)
    return destination


def _extract_node(archive: Path, node_home: Path, version: str, platform_token: str) -> Path:
    archive_dir = "node-v%s-%s" % (version, platform_token)
    node_home = Path(node_home)
    target_dir = node_home / archive_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    wanted = {
        "%s/bin/node" % archive_dir: target_dir / "node",
        "%s/LICENSE" % archive_dir: target_dir / "LICENSE",
    }
    seen: set[str] = set()
    with tarfile.open(archive, "r:gz") as bundle:
        for member in bundle.getmembers():
            rel = _safe_rel_path(member.name)
            if rel.as_posix() not in wanted:
                continue
            if not member.isfile() or member.issym() or member.islnk():
                raise ProvisionError("Node archive member is not a regular file: %s" % member.name)
            target = wanted[rel.as_posix()]
            source = bundle.extractfile(member)
            if source is None:
                continue
            with source, target.open("wb") as stream:
                shutil.copyfileobj(source, stream, 1 << 20)
            os.chmod(target, 0o755 if target.name == "node" else 0o644)
            seen.add(rel.as_posix())
    if len(seen) != len(wanted):
        raise ProvisionError("Node archive is incomplete for %s" % archive_dir)
    selected = target_dir / "node"
    result = subprocess.run([str(selected), "--version"], capture_output=True, text=True,
                            timeout=10, check=False)
    if result.returncode != 0:
        raise ProvisionError("downloaded Node does not run: %s" % (result.stderr or result.stdout))
    version_text = (result.stdout or "").strip()
    try:
        major = int(version_text.lstrip("v").split(".")[0])
    except (ValueError, IndexError) as exc:
        raise ProvisionError("downloaded Node returned invalid version: %r" % version_text) from exc
    if major < NODE_REQUIRED_MAJOR:
        raise ProvisionError("downloaded Node is too old (%s); need %d+"
                             % (version_text, NODE_REQUIRED_MAJOR))
    (node_home / "selected-node").write_text(str(selected) + "\n", encoding="utf-8")
    os.chmod(node_home / "selected-node", 0o644)
    os.chmod(node_home, 0o755)
    return selected


def _science_env(dest: Path, scratch: Path) -> Dict[str, str]:
    env = {key: value for key, value in os.environ.items()
           if not re.match(r"^(UV_|PYTHON|PIP_|VIRTUAL_ENV$|CONDA_PREFIX$)", key)}
    env.update({
        "SPECDECK_SYSTEM_ROOT": str(dest),
        "SPECDECK_NODE_HOME": str(dest / "node"),
        "SPECDECK_SCIENCE_HOME": str(dest / "science"),
        "SPECDECK_LIBRARY_HOME": str(scratch / "library"),
        "SPECDECK_STATE_HOME": str(scratch / "reports"),
        "SPECDECK_MCP_HOME": str(scratch / "mcp"),
        "SPECDECK_HOST": "generic",
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
        "HOME": str(scratch / "home"),
        "XDG_DATA_HOME": str(scratch / "xdg"),
    })
    return env


def _run_science(dest: Path, command: str = "setup", timeout: float = 1800.0) -> Dict[str, Any]:
    node = dest / "node" / "selected-node"
    try:
        node_path = Path(node.read_text(encoding="utf-8").strip())
    except OSError as exc:
        raise ProvisionError("SpecDeck Node is not selected: %s" % exc) from exc
    script = dest / "plugin" / "scripts" / "science.mjs"
    with tempfile.TemporaryDirectory(prefix="specdeck-science-env-") as temporary:
        scratch = Path(temporary)
        for path in (scratch / "home", scratch / "xdg", scratch / "library",
                     scratch / "reports", scratch / "mcp"):
            path.mkdir(parents=True, exist_ok=True)
        env = _science_env(dest, scratch)
        if command == "doctor":
            runner = [str(node_path), str(script), "runtime", "doctor"]
            # No redirection to /dev/null: the doctor output is machine-readable JSON.
            result = subprocess.run(runner, env=env, capture_output=True, text=True,
                                    timeout=min(timeout, 300.0), check=False)
        else:
            runner = [str(node_path), str(script), "runtime", command]
            result = subprocess.run(runner, env=env, capture_output=True, text=True,
                                    timeout=timeout, check=False)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise ProvisionError("SpecDeck science runtime %s failed: %s"
                             % (command, detail[-1200:]))
    output = (result.stdout or "").strip()
    try:
        payload = json.loads(output) if output else {}
    except ValueError:
        payload = {"raw": output[-1200:]}
    return payload if isinstance(payload, dict) else {"raw": output[-1200:]}


def _set_read_only_tree(root: Path) -> None:
    root = Path(root)
    for path in sorted(root.rglob("*"), key=lambda item: len(item.parts), reverse=False):
        if path.is_symlink():
            continue
        mode = stat.S_IMODE(path.stat().st_mode)
        if path.is_dir():
            os.chmod(path, 0o755)
        else:
            os.chmod(path, 0o755 if mode & 0o111 else 0o644)
    os.chmod(root, 0o755)


def _write_manifest(dest: Path, manifest: Dict[str, Any]) -> None:
    target = dest / MANIFEST
    temporary = dest / (MANIFEST + ".tmp-" + secrets.token_hex(4))
    temporary.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(temporary, 0o644)
    os.replace(temporary, target)


def _link_skills(plugin: Path, skills_dir: Path) -> List[str]:
    source = plugin / "skills"
    if not source.is_dir():
        return []
    skills_dir = Path(skills_dir)
    skills_dir.mkdir(parents=True, exist_ok=True)
    linked: List[str] = []
    for skill in sorted(source.iterdir()):
        if not skill.is_dir() or not (skill / "SKILL.md").is_file():
            continue
        target = skills_dir / skill.name
        try:
            if target.is_symlink() or target.is_file():
                target.unlink()
            elif target.exists():
                continue  # never overwrite a real directory owned by another tool
            target.symlink_to(skill)
            linked.append(skill.name)
        except OSError:
            continue
    # Keep the historical name used by the research notes as an alias.
    setup = skills_dir / "setup"
    alias = skills_dir / "specdeck-setup"
    if setup.is_symlink() and not alias.exists():
        try:
            alias.symlink_to(setup.resolve())
            linked.append("specdeck-setup")
        except OSError:
            pass
    return linked


def _write_bin_wrappers(dest: Path) -> None:
    dest_bin = dest / "bin"
    dest_bin.mkdir(parents=True, exist_ok=True)
    mcp = dest_bin / "specdeck-mcp"
    mcp.write_text(
        "#!/bin/sh\n"
        "set -eu\n"
        "ROOT=\"${SPECDECK_SYSTEM_ROOT:-%s}\"\n"
        "export SPECDECK_NODE_HOME=\"${SPECDECK_NODE_HOME:-$ROOT/node}\"\n"
        "export SPECDECK_SCIENCE_HOME=\"${SPECDECK_SCIENCE_HOME:-$ROOT/science}\"\n"
        "exec /bin/sh \"$ROOT/plugin/scripts/launch-node\" \"$ROOT/plugin/src/mcp-launch.mjs\" \"$@\"\n"
        % dest,
        encoding="utf-8")
    mcp.chmod(0o755)


def plan(dest: Path, pins: Dict[str, Any], skills_dir: Path) -> int:
    token = _platform_token()
    print("# SpecDeck optional runtime provisioning plan")
    print("# source: %s commit %s" % (pins.get("source"), pins.get("commit")))
    print("# archive: %s" % pins.get("archive_url"))
    print("# archive sha256: %s" % pins.get("archive_sha256"))
    print("# destination: %s (root-owned, read-only after install)" % dest)
    print("# Node archive: resolved from the pinned runtime/node-releases.txt for %s" % token)
    print("# Science runtime: upstream scripts/science.mjs runtime setup (pinned uv + uv.lock)")
    print("# skills: %s" % skills_dir)
    print("# system units: %s -> %s" % (pins.get("provision_service"), pins.get("service")))
    print("# No network access is performed by --plan.")
    print("python3 scripts/specdeck_provision.py --install --dest %s" % dest)
    return 0


def check(dest: Path, pins: Dict[str, Any], *, deep: bool = False) -> int:
    failures: List[str] = []
    if not dest.is_dir():
        print("specdeck_provision: NOT READY: no install at %s" % dest)
        return 1
    try:
        manifest = json.loads((dest / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("specdeck_provision: NOT READY: no readable %s (%s)" % (dest / MANIFEST, exc))
        return 1
    if manifest.get("schema") not in MANIFEST_SCHEMAS:
        failures.append("manifest schema is not %s" % SCHEMA)
    if str(manifest.get("commit") or "") != str(pins.get("commit") or ""):
        failures.append("manifest commit does not match the pinned commit")
    plugin = dest / "plugin"
    if not (plugin / "plugin.json").is_file() or not (plugin / "src" / "mcp-launch.mjs").is_file():
        failures.append("plugin payload is incomplete")
    token = _platform_token()
    try:
        version, checksum = _node_pin(plugin, token)
    except ProvisionError as exc:
        version, checksum = "", ""
        failures.append(str(exc))
    if version:
        try:
            selected = Path((dest / "node" / "selected-node").read_text(encoding="utf-8").strip())
            if not selected.is_file() or not os.access(selected, os.X_OK):
                failures.append("selected Node is missing")
            else:
                result = subprocess.run([str(selected), "--version"], capture_output=True,
                                        text=True, timeout=10, check=False)
                if result.returncode != 0 or not (result.stdout or "").strip().startswith("v%d." % NODE_REQUIRED_MAJOR):
                    failures.append("selected Node is not v%d+: %s" % (NODE_REQUIRED_MAJOR, result.stdout or result.stderr))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            failures.append("Node check failed: %s" % exc)
    science = dest / "science" / "environments"
    active_python: Optional[Path] = None
    try:
        for slot in sorted(science.iterdir()):
            record = json.loads((slot / "active.json").read_text(encoding="utf-8"))
            candidate = slot / str(record.get("directory") or "") / "environment" / "bin" / "python"
            if candidate.is_file() and os.access(candidate, os.X_OK):
                active_python = candidate
                break
    except (OSError, ValueError):
        pass
    if active_python is None:
        failures.append("scientific Python runtime is not active")
    elif deep:
        try:
            result = subprocess.run([str(active_python), "-c", "import numpy, scipy, nmrglue, nmrespy, rdkit, typst; print('ok')"],
                                    capture_output=True, text=True, timeout=120, check=False)
            if result.returncode != 0:
                failures.append("scientific runtime imports failed: %s" % (result.stderr or result.stdout)[-400:])
        except (OSError, subprocess.SubprocessError) as exc:
            failures.append("scientific runtime check failed: %s" % exc)
    if failures:
        print("specdeck_provision: NOT READY at %s" % dest)
        for failure in failures:
            print("  FAIL %s" % failure)
        return 1
    print("specdeck_provision: READY at %s (commit %s, Node %s, Python active)"
          % (dest, pins.get("commit"), version))
    return 0


def _validate_pin_archive(archive: Path, expected: str) -> None:
    if not archive.is_file():
        raise ProvisionError("source archive does not exist: %s" % archive)
    actual = _sha256_file(archive)
    if actual != expected:
        raise ProvisionError("source archive SHA-256 mismatch: expected %s, got %s" % (expected, actual))


def install(dest: Path, pins: Dict[str, Any], *, source: Optional[Path] = None,
            node_archive: Optional[Path] = None, skills_dir: Optional[Path] = None,
            replace: bool = False) -> int:
    dest = Path(dest).expanduser().resolve()
    if dest == DEFAULT_DEST.resolve() and os.geteuid() != 0:
        raise ProvisionError("installing %s needs root; run with sudo or pass --dest" % dest)
    manifest_path = dest / MANIFEST
    if dest.exists() and any(dest.iterdir()) and not replace:
        if manifest_path.is_file():
            try:
                existing = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                existing = {}
            if existing.get("schema") in MANIFEST_SCHEMAS and existing.get("commit") == pins.get("commit"):
                return check(dest, pins)
            if existing.get("schema") in MANIFEST_SCHEMAS:
                print("specdeck_provision: pinned commit changed (%s -> %s); replacing"
                      % (existing.get("commit"), pins.get("commit")))
                replace = True
        if not replace:
            raise ProvisionError("%s is not empty; pass --replace to rewrite it" % dest)

    skills_dir = Path(skills_dir or pins.get("skills_dir") or DEFAULT_SKILLS)
    token = _platform_token()
    with tempfile.TemporaryDirectory(prefix="specdeck-provision-") as temporary:
        tmp = Path(temporary)
        archive = Path(source).expanduser() if source else tmp / "specdeck.tar.gz"
        if source:
            _validate_pin_archive(archive, str(pins.get("archive_sha256") or ""))
        else:
            _download(str(pins["archive_url"]), archive, str(pins.get("archive_sha256") or ""))
        plugin_stage = tmp / "plugin"
        _extract_plugin(archive, plugin_stage, str(pins["plugin_subdir"]))
        try:
            identity = json.loads((plugin_stage / "plugin.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ProvisionError("plugin.json is unreadable: %s" % exc) from exc
        if identity.get("name") != "specdeck":
            raise ProvisionError("downloaded archive is not the SpecDeck plugin")
        if pins.get("plugin_version") and identity.get("version") != pins.get("plugin_version"):
            raise ProvisionError("plugin version %r does not match pin %r"
                                 % (identity.get("version"), pins.get("plugin_version")))
        node_version, node_sha = _node_pin(plugin_stage, token)
        node_archive_path = Path(node_archive).expanduser() if node_archive else tmp / "node.tar.gz"
        if node_archive:
            if not node_archive_path.is_file():
                raise ProvisionError("Node archive does not exist: %s" % node_archive_path)
            if _sha256_file(node_archive_path) != node_sha:
                raise ProvisionError("Node archive SHA-256 mismatch")
        else:
            node_url = "https://nodejs.org/dist/v%s/node-v%s-%s.tar.gz" % (
                node_version, node_version, token)
            _download(node_url, node_archive_path, node_sha)

        backup: Optional[Path] = None
        if dest.exists() and any(dest.iterdir()):
            backup = dest.with_name(dest.name + ".backup-" + secrets.token_hex(4))
            dest.rename(backup)
        dest.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copytree(plugin_stage, dest / "plugin", symlinks=False)
            _extract_node(node_archive_path, dest / "node", node_version, token)
            (dest / "science").mkdir(parents=True, exist_ok=True)
            science_doctor = _run_science(dest, "setup")
            # Remove the uv build cache; the active environment and Python remain usable.
            shutil.rmtree(dest / "science" / "downloads", ignore_errors=True)
            shutil.rmtree(dest / "science" / "matplotlib", ignore_errors=True)
            doctor = _run_science(dest, "doctor")
            if doctor.get("status") != "ready" or doctor.get("checks") != "scientific":
                raise ProvisionError("SpecDeck science runtime doctor did not confirm readiness")
            _write_bin_wrappers(dest)
            linked_skills = _link_skills(dest / "plugin", skills_dir)
            manifest = {
                "schema": SCHEMA,
                "source": pins.get("source"),
                "commit": pins.get("commit"),
                "plugin_version": identity.get("version"),
                "license": identity.get("license") or pins.get("license"),
                "archive_sha256": pins.get("archive_sha256"),
                "installed_at": _now(),
                "root": str(dest),
                "layout": {
                    "plugin": str(dest / "plugin"),
                    "node": str(dest / "node"),
                    "science": str(dest / "science"),
                    "bin": str(dest / "bin"),
                    "commands": ["/usr/bin/specdeck", "/usr/bin/specdeck-mcp"],
                    "skills": str(dest / "plugin" / "skills"),
                    "shared_skills": str(skills_dir),
                },
                "node_pin": node_version,
                "node": {"version": "v%s" % node_version, "platform": token},
                "science_runtime": doctor,
                "science_setup": science_doctor,
                "skills": linked_skills,
                "harness_agnostic": True,
                "host_configuration": "generic stdio MCP; no third-party plugin manager required",
                "state": {
                    "library": "$SPECDECK_LIBRARY_HOME or $XDG_DATA_HOME/SpecDeck2/library",
                    "reports": "$SPECDECK_STATE_HOME or $XDG_DATA_HOME/SpecDeck2/reports",
                    "mcp_snapshots": "$SPECDECK_MCP_HOME or $XDG_DATA_HOME/SpecDeck2/mcp-runtimes",
                    "system_service": pins.get("state"),
                },
            }
            _set_read_only_tree(dest)
            _write_manifest(dest, manifest)
        except Exception:
            shutil.rmtree(dest, ignore_errors=True)
            if backup is not None and backup.exists():
                backup.rename(dest)
            raise
        else:
            if backup is not None:
                shutil.rmtree(backup, ignore_errors=True)
    print("specdeck_provision: installed %s (commit %s, Node v%s, science ready)"
          % (dest, pins.get("commit"), node_version))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pins", default=str(DEFAULT_PINS))
    parser.add_argument("--dest", default=None)
    parser.add_argument("--skills-dir", default=None)
    parser.add_argument("--source", default=None, help="local pinned SpecDeck archive (testing/air-gapped)")
    parser.add_argument("--node-archive", default=None, help="local pinned Node archive (testing/air-gapped)")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--deep", action="store_true")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args(argv)
    try:
        pins = load_pins(Path(args.pins))
        dest = Path(args.dest or pins.get("dest") or DEFAULT_DEST)
        chosen = [flag for flag, on in (("check", args.check), ("plan", args.plan),
                                        ("install", args.install)) if on]
        if len(chosen) != 1:
            parser.error("choose exactly one of --check, --plan, --install")
        if args.plan:
            return plan(dest, pins, Path(args.skills_dir or pins.get("skills_dir") or DEFAULT_SKILLS))
        if args.check:
            return check(dest, pins, deep=args.deep)
        return install(dest, pins, source=Path(args.source) if args.source else None,
                       node_archive=Path(args.node_archive) if args.node_archive else None,
                       skills_dir=Path(args.skills_dir) if args.skills_dir else None,
                       replace=args.replace)
    except ProvisionError as exc:
        print("specdeck_provision: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
