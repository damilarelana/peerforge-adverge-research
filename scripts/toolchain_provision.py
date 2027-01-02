#!/usr/bin/env python3
"""Auto-provision the pinned default-enabled workflow toolchains locally.

The package never bundles these large runtimes.  A root systemd oneshot runs
this script asynchronously after installation (and on a later boot/retry) and
installs only the requested tools into the shared, root-owned, read-only
``/opt/peerforge-tools`` tree.  Every download is pinned by URL and SHA-256;
wrappers and a Python path hook make the tools visible to both the system
service and the user's normal commands.

Supported tools:
  playwright  Playwright 1.65.2 + Chromium 159 / revision 1255
  manim       Manim Community 0.22.1 (isolated venv)
  lean        Lean 4.36.0 + Lake
  z3          Z3 4.15.4
  cvc5        cvc5 1.1.2 static binary

The script is idempotent, serialized with a lock, and records what it verified
in ``/opt/peerforge-tools/manifest.json``.  A failed/offline download leaves
the manifest entry absent and the workflow reports a typed ``unavailable``
rather than failing the package installation.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, Iterable, List

SCHEMA = "peerforge-toolchain/1"
DEFAULT_ROOT = Path("/opt/peerforge-tools")
MANIFEST = "manifest.json"
TOOLS = ("playwright", "manim", "lean", "z3", "cvc5")

# Pins mirror the verified local runtime and the upstream release links.
PINS: Dict[str, Dict[str, Any]] = {
    "playwright": {
        "package": "playwright==1.65.2",
        "dependencies": [
            "playwright==1.65.2",
            "greenlet==3.5.6",
            "pyee==14.0.0",
            "typing-extensions==4.16.0",
        ],
        "version": "1.65.2",
        "browser_version": "159.0.8154.6",
        "browser_revision": "1255",
        "browser_url": "https://cdn.playwright.dev/builds/cft/159.0.8154.6/linux64/chrome-linux64.zip",
        "headless_url": "https://cdn.playwright.dev/builds/cft/159.0.8154.6/linux64/chrome-headless-shell-linux64.zip",
        "source": "https://pypi.org/project/playwright/1.65.2/",
    },
    "manim": {
        "package": "manim==0.22.1",
        "version": "0.22.1",
        "source": "https://pypi.org/project/manim/0.22.1/",
        "requirements": [
            "av==19.0.2",
            "beautifulsoup4==4.15.0",
            "click==8.5.1",
            "cloup==4.0.0",
            "decorator==5.3.2",
            "glcontext==3.1.0",
            "isosurfaces==0.1.2",
            "manim==0.22.1",
            "ManimPango==0.7.1",
            "mapbox_earcut==2.1.0",
            "markdown-it-py==4.3.0",
            "mdurl==0.1.2",
            "moderngl==5.13.0",
            "moderngl-window==3.1.1",
            "networkx==3.7",
            "numpy==2.5.5",
            "pillow==13.0.0",
            "pycairo==1.29.2",
            "pydub==0.25.1",
            "pyglet==2.1.19",
            "pyglm==2.8.4",
            "Pygments==2.21.0",
            "rich==15.0.0",
            "scipy==1.18.1",
            "screeninfo==0.8.1",
            "skia-pathops==0.9.2",
            "soupsieve==4.1.3",
            "srt==5.3.3",
            "svgelements==1.9.6",
            "tqdm==4.70.1",
            "typing_extensions==4.16.0",
            "watchdog==7.1.1",
        ],
    },
    "lean": {
        "version": "4.36.0",
        "url": "https://github.com/leanprover/lean4/releases/download/v4.36.0/lean-4.36.0-linux.tar.zst",
        "sha256": "2b7ab1ed8b92d2e6abfaf41344823b510064dbc9c0260cac73eb496ab2dea6eb",
        "size": 607649028,
        "source": "https://github.com/leanprover/lean4/releases/tag/v4.36.0",
    },
    "z3": {
        "version": "4.15.4.0",
        "binary_version": "4.15.4",
        "url": "https://github.com/Z3Prover/z3/releases/download/z3-4.15.4/z3_solver-4.15.4.0-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
        "sha256": "7e103a6f203f505b8b8b8e5c931cc407c95b61556512d4921c1ddc0b3f41b08e",
        "zip_member": "z3_solver-4.15.4.0.data/data/bin/z3",
        "source": "https://github.com/Z3Prover/z3/releases/tag/z3-4.15.4",
    },
    "cvc5": {
        "version": "1.1.2",
        "url": "https://github.com/cvc5/cvc5/releases/download/cvc5-1.1.2/cvc5-Linux-static.zip",
        "sha256": "cf291aef67da8eaa8d425a51f67f3f72f36db8b1040655dc799b64e3d69e6086",
        "source": "https://github.com/cvc5/cvc5/releases/tag/cvc5-1.1.2",
    },
}

# Operator-installed legacy paths from earlier deployments are adopted when
# they already carry the exact pinned valid runtime; fresh installs download.
LEGACY = {
    "playwright-browsers": Path("/opt/peerforge-research-playwright"),
    "manim": Path("/opt/peerforge-research-manim"),
    "lean": Path("/opt/peerforge-research-lean"),
}


class ProvisionError(RuntimeError):
    pass


def _log(message: str) -> None:
    print("[toolchain] %s" % message, flush=True)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _download(url: str, dest: Path, expected_sha256: str) -> None:
    parsed = urllib.parse.urlparse(url)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    digest = hashlib.sha256()
    try:
        if parsed.scheme == "file":
            source = Path(urllib.parse.unquote(parsed.path))
            with source.open("rb") as src, tmp.open("wb") as out:
                for block in iter(lambda: src.read(1024 * 1024), b""):
                    digest.update(block)
                    out.write(block)
        else:
            request = urllib.request.Request(url, headers={"User-Agent": "peerforge-toolchain/1"})
            with urllib.request.urlopen(request, timeout=180) as response, tmp.open("wb") as out:
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    digest.update(block)
                    out.write(block)
        actual = digest.hexdigest()
        if actual != expected_sha256:
            raise ProvisionError("SHA-256 mismatch for %s: got %s expected %s" % (url, actual, expected_sha256))
        tmp.replace(dest)
    finally:
        if tmp.exists():
            tmp.unlink()


def _run(argv: List[str], *, env: Dict[str, str] | None = None,
         timeout: int | None = None, cwd: Path | None = None) -> str:
    try:
        proc = subprocess.run(
            argv, capture_output=True, text=True, env=env, timeout=timeout,
            cwd=str(cwd) if cwd else None, check=False,
        )
    except FileNotFoundError as exc:
        raise ProvisionError("required executable not found: %s" % exc.filename) from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[-500:]
        raise ProvisionError("%s failed (%s): %s" % (" ".join(argv[:2]), proc.returncode, detail))
    return (proc.stdout or proc.stderr or "").strip()


def _write_wrapper(name: str, target: Path) -> None:
    bindir = Path("/usr/local/bin")
    bindir.mkdir(parents=True, exist_ok=True)
    wrapper = bindir / name
    body = "#!/bin/sh\nexec %s \"$@\"\n" % target
    tmp = wrapper.with_name(wrapper.name + ".tmp")
    tmp.write_text(body, encoding="utf-8")
    tmp.chmod(0o755)
    os.replace(tmp, wrapper)


def _venv_python(venv: Path) -> Path:
    return venv / "bin" / "python"


def _ensure_venv(venv: Path) -> Path:
    python = _venv_python(venv)
    if not python.is_file():
        _log("creating virtualenv %s" % venv)
        _run(["/usr/bin/python3", "-m", "venv", str(venv)])
    if not python.is_file():
        raise ProvisionError("virtualenv creation produced no python at %s" % python)
    return python


def _pip_install(venv: Path, packages: Iterable[str]) -> None:
    python = _ensure_venv(venv)
    argv = [str(python), "-m", "pip", "install", "--disable-pip-version-check",
            "--no-cache-dir", *list(packages)]
    _log("pip install: %s" % " ".join(list(packages)[:3]))
    _run(argv, timeout=1800)


def _installed_package_version(venv: Path, package: str) -> str:
    python = _venv_python(venv)
    if not python.is_file():
        return ""
    try:
        return _run([str(python), "-c",
                     "import importlib.metadata as m; print(m.version(%r))" % package],
                    timeout=20).strip()
    except ProvisionError:
        return ""


def _adopt_legacy(path: Path, legacy: Path, check: Any) -> bool:
    if path.exists() or not legacy.exists():
        return False
    if not check(legacy):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(legacy)
    _log("adopted verified legacy runtime %s -> %s" % (path, legacy))
    return True


def _check_lean(directory: Path) -> bool:
    lean = directory / "bin" / "lean"
    if not lean.is_file():
        return False
    try:
        text = _run([str(lean), "--version"], timeout=20)
    except ProvisionError:
        return False
    return PINS["lean"]["version"] in text


def _install_playwright(root: Path) -> Dict[str, Any]:
    pin = PINS["playwright"]
    venv = root / "playwright"
    browsers = root / "playwright-browsers"
    _adopt_legacy(
        browsers, LEGACY["playwright-browsers"],
        lambda p: (p / ("chromium-%s" % pin["browser_revision"])
                   / "chrome-linux64" / "chrome").is_file(),
    )
    if _installed_package_version(venv, "playwright") != pin["version"]:
        _pip_install(venv, pin["dependencies"])
    version = _installed_package_version(venv, "playwright")
    if version != pin["version"]:
        raise ProvisionError("Playwright %s is not installed (found %r)" % (pin["version"], version))
    browsers.mkdir(parents=True, exist_ok=True)
    executable = browsers / ("chromium-%s" % pin["browser_revision"]) / "chrome-linux64" / "chrome"
    if not executable.is_file():
        env = dict(os.environ)
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers)
        _log("installing Playwright Chromium %s (revision %s)" % (pin["browser_version"], pin["browser_revision"]))
        _run([str(venv / "bin" / "playwright"), "install", "chromium"], env=env, timeout=1800)
    if not executable.is_file():
        raise ProvisionError("Playwright Chromium did not install at %s" % executable)

    # Make the isolated venv importable by the system Python services and
    # user commands without altering the system pip state.
    site_packages = next((venv / "lib").glob("python*/site-packages"), None)
    if site_packages is None:
        raise ProvisionError("Playwright virtualenv has no site-packages")
    purelibs = [Path(sysconfig.get_path("purelib"))]
    try:
        system_purelib = _run(
            ["/usr/bin/python3", "-c",
             "import sysconfig; print(sysconfig.get_path('purelib'))"],
            timeout=20,
        ).strip()
        if system_purelib:
            purelibs.append(Path(system_purelib))
    except ProvisionError:
        pass
    for purelib in purelibs:
        purelib.mkdir(parents=True, exist_ok=True)
        (purelib / "peerforge_playwright.pth").write_text(
            str(site_packages) + "\n", encoding="utf-8")
    _write_wrapper("playwright", venv / "bin" / "playwright")
    return {"version": version, "browser_version": pin["browser_version"],
            "browser_revision": pin["browser_revision"], "browser_url": pin["browser_url"],
            "browsers_path": str(browsers), "python_path": str(site_packages),
            "wrapper": "/usr/local/bin/playwright"}


def _install_manim(root: Path) -> Dict[str, Any]:
    pin = PINS["manim"]
    venv = root / "manim"
    _adopt_legacy(venv, LEGACY["manim"],
                  lambda p: (p / "bin" / "manim").is_file())
    if _installed_package_version(venv, "manim") != pin["version"]:
        _pip_install(venv, pin["requirements"])
    version = _installed_package_version(venv, "manim")
    if version != pin["version"]:
        raise ProvisionError("Manim %s is not installed (found %r)" % (pin["version"], version))
    exe = venv / "bin" / "manim"
    if not exe.is_file():
        raise ProvisionError("Manim executable missing at %s" % exe)
    _write_wrapper("manim", exe)
    return {"version": version, "venv": str(venv), "wrapper": "/usr/local/bin/manim"}


def _install_lean(root: Path) -> Dict[str, Any]:
    pin = PINS["lean"]
    dest = root / "lean"
    _adopt_legacy(dest, LEGACY["lean"], _check_lean)
    if not _check_lean(dest):
        archive = root / ".cache" / ("lean-%s.tar.zst" % pin["version"])
        _download(pin["url"], archive, pin["sha256"])
        with tempfile.TemporaryDirectory(prefix="lean-extract-", dir=str(root)) as tmp:
            _run(["tar", "--zstd", "-xf", str(archive), "-C", tmp], timeout=600)
            extracted = next((Path(tmp) / name for name in os.listdir(tmp)
                              if (Path(tmp) / name / "bin" / "lean").is_file()), None)
            if extracted is None:
                raise ProvisionError("Lean archive contained no bin/lean")
            if dest.exists():
                shutil.rmtree(dest)
            shutil.move(str(extracted), str(dest))
        archive.unlink(missing_ok=True)
    if not _check_lean(dest):
        raise ProvisionError("Lean %s verification failed at %s" % (pin["version"], dest))
    _write_wrapper("lean", dest / "bin" / "lean")
    if (dest / "bin" / "lake").is_file():
        _write_wrapper("lake", dest / "bin" / "lake")
    version = _run([str(dest / "bin" / "lean"), "--version"], timeout=20).splitlines()[0]
    return {"version": pin["version"], "lean_version": version, "dest": str(dest),
            "url": pin["url"], "wrapper": "/usr/local/bin/lean"}


def _install_z3(root: Path) -> Dict[str, Any]:
    pin = PINS["z3"]
    dest = root / "z3" / "bin" / "z3"
    if not dest.is_file():
        archive = root / ".cache" / ("z3-%s.whl" % pin["version"])
        _download(pin["url"], archive, pin["sha256"])
        with tempfile.TemporaryDirectory(prefix="z3-extract-", dir=str(root)) as tmp:
            with zipfile.ZipFile(archive) as bundle:
                member = pin["zip_member"]
                data = bundle.read(member)
            target = Path(tmp) / "z3"
            target.write_bytes(data)
            target.chmod(0o755)
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(target, dest)
        archive.unlink(missing_ok=True)
    version = _run([str(dest), "--version"], timeout=20).strip()
    if pin.get("binary_version", pin["version"]) not in version:
        raise ProvisionError("Z3 %s verification failed: %r" % (pin["version"], version))
    _write_wrapper("z3", dest)
    return {"version": pin["version"], "binary": str(dest), "url": pin["url"],
            "wrapper": "/usr/local/bin/z3"}


def _install_cvc5(root: Path) -> Dict[str, Any]:
    pin = PINS["cvc5"]
    dest = root / "cvc5" / "bin" / "cvc5"
    if not dest.is_file():
        archive = root / ".cache" / ("cvc5-%s.zip" % pin["version"])
        _download(pin["url"], archive, pin["sha256"])
        with tempfile.TemporaryDirectory(prefix="cvc5-extract-", dir=str(root)) as tmp:
            with zipfile.ZipFile(archive) as bundle:
                members = [name for name in bundle.namelist() if name.endswith("/bin/cvc5")]
                if not members:
                    raise ProvisionError("cvc5 archive contained no bin/cvc5")
                target = Path(tmp) / "cvc5"
                target.write_bytes(bundle.read(members[0]))
                target.chmod(0o755)
                dest.parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, dest)
        archive.unlink(missing_ok=True)
    version = _run([str(dest), "--version"], timeout=20).splitlines()[0]
    if pin["version"] not in version:
        raise ProvisionError("cvc5 %s verification failed: %r" % (pin["version"], version))
    _write_wrapper("cvc5", dest)
    return {"version": pin["version"], "binary": str(dest), "url": pin["url"],
            "wrapper": "/usr/local/bin/cvc5"}


INSTALLERS = {
    "playwright": _install_playwright,
    "manim": _install_manim,
    "lean": _install_lean,
    "z3": _install_z3,
    "cvc5": _install_cvc5,
}


def _load_manifest(root: Path) -> Dict[str, Any]:
    path = root / MANIFEST
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"schema": SCHEMA, "root": str(root), "tools": {}}
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        return {"schema": SCHEMA, "root": str(root), "tools": {}}
    data.setdefault("tools", {})
    data["root"] = str(root)
    return data


def _save_manifest(root: Path, manifest: Dict[str, Any]) -> None:
    tmp = root / (MANIFEST + ".tmp")
    tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, root / MANIFEST)


def _lock(root: Path):
    lock_dir = root.parent / ".peerforge-tools-lock" if root != DEFAULT_ROOT else Path("/var/lib/peerforge-tools")
    lock_dir.mkdir(parents=True, exist_ok=True)
    handle = (lock_dir / "provision.lock").open("a+")
    fcntl.flock(handle, fcntl.LOCK_EX)
    return handle


def _check_tool(root: Path, tool: str) -> bool:
    if tool == "playwright":
        venv = root / "playwright"
        browsers = root / "playwright-browsers"
        pin = PINS["playwright"]
        pth_paths = [Path(sysconfig.get_path("purelib"))]
        pth_paths += sorted(Path("/usr/local/lib").glob("python*/dist-packages"))
        pth_paths += sorted(Path("/usr/lib").glob("python*/dist-packages"))
        return (_installed_package_version(venv, "playwright") == pin["version"] and
                (browsers / ("chromium-%s" % pin["browser_revision"]) / "chrome-linux64" / "chrome").is_file() and
                any((path / "peerforge_playwright.pth").is_file() for path in pth_paths))
    if tool == "manim":
        venv = root / "manim"
        return (_installed_package_version(venv, "manim") == PINS["manim"]["version"] and
                (venv / "bin" / "manim").is_file())
    if tool == "lean":
        return _check_lean(root / "lean")
    if tool == "z3":
        exe = root / "z3" / "bin" / "z3"
        if not exe.is_file():
            return False
        try:
            return PINS["z3"].get("binary_version", PINS["z3"]["version"]) in _run([str(exe), "--version"], timeout=20)
        except ProvisionError:
            return False
    if tool == "cvc5":
        exe = root / "cvc5" / "bin" / "cvc5"
        if not exe.is_file():
            return False
        try:
            return PINS["cvc5"]["version"] in _run([str(exe), "--version"], timeout=20)
        except ProvisionError:
            return False
    return False


def install(root: Path, tools: Iterable[str], *, replace: bool = False) -> int:
    selected = [tool for tool in TOOLS if tool in set(tools)]
    unknown = set(tools) - set(TOOLS)
    if unknown:
        raise ProvisionError("unknown tool(s): %s" % ", ".join(sorted(unknown)))
    root.mkdir(parents=True, exist_ok=True)
    lock = _lock(root)
    try:
        manifest = _load_manifest(root)
        for tool in selected:
            if not replace and _check_tool(root, tool):
                _log("%s already provisioned; keeping" % tool)
            else:
                detail = INSTALLERS[tool](root)
                manifest["tools"][tool] = detail
                _save_manifest(root, manifest)
                _log("%s provisioned (%s)" % (tool, detail.get("version")))
        # Seal runtime trees read-only for shared service users.
        for path in root.iterdir():
            if path.name == MANIFEST:
                continue
            if path.is_dir() and not path.is_symlink():
                os.chmod(path, 0o755)
        return 0
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


def check(root: Path, tools: Iterable[str]) -> int:
    selected = [tool for tool in TOOLS if tool in set(tools)]
    missing = [tool for tool in selected if not _check_tool(root, tool)]
    manifest = _load_manifest(root)
    payload = {"root": str(root), "schema": SCHEMA, "ready": not missing,
               "requested": selected, "missing": missing,
               "tools": manifest.get("tools", {})}
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if not missing else 1


def plan(tools: Iterable[str]) -> int:
    selected = [tool for tool in TOOLS if tool in set(tools)]
    rows = {}
    for tool in selected:
        pin = PINS[tool]
        rows[tool] = {"version": pin.get("version"), "url": pin.get("url") or pin.get("browser_url"),
                      "source": pin.get("source")}
    print(json.dumps({"root": str(DEFAULT_ROOT), "tools": rows}, indent=2, sort_keys=True))
    return 0


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tools", default=",".join(TOOLS),
                        help="comma-separated subset of: %s" % ", ".join(TOOLS))
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="install root")
    parser.add_argument("--install", action="store_true", help="provision missing tools")
    parser.add_argument("--check", action="store_true", help="verify requested tools")
    parser.add_argument("--plan", action="store_true", help="print pins/URLs")
    parser.add_argument("--replace", action="store_true", help="reinstall even if valid")
    args = parser.parse_args(argv)
    tools = [item.strip() for item in args.tools.split(",") if item.strip()]
    if not tools:
        parser.error("--tools must name at least one tool")
    try:
        if args.plan:
            return plan(tools)
        if args.install:
            return install(Path(args.root), tools, replace=args.replace)
        if args.check:
            return check(Path(args.root), tools)
        parser.print_help()
        return 2
    except ProvisionError as exc:
        print("toolchain provision error: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
