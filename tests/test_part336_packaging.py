"""CHK-1112..CHK-1119 — PART 336: one package.

The console could not be opened from a package before this Part: `GET /` was a
404, `peerforge serve` did not exist although the unit named it, and the window
loaded either a dev server or its own embedded assets. These nine tests check
the three fixes and the package that carries them, without root and without a
display: every filesystem assertion is a pure function, and the one socket test
starts a real server on an ephemeral port.

Run: python3 -m pytest -q tests/test_part336_packaging.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gui.backend.main import (  # noqa: E402  (path setup above is deliberate)
    FRONTEND_DIR,
    Handler,
    content_type_for,
    is_api_path,
    static_target,
)


def _build_metadata() -> dict:
    """Ask the build script for the fields it would put in the package."""
    out = subprocess.run(
        ["bash", str(CHECKOUT / "development" / "code" / "scripts" / "build_deb.sh"), "--metadata"],
        check=True, capture_output=True, text=True, timeout=60,
    ).stdout
    fields = {}
    for line in out.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            fields[key.strip()] = value.strip()
    return fields


def _get(port: int, path: str):
    """One GET against the local server; returns (status, headers, body)."""
    url = "http://127.0.0.1:%d%s" % (port, path)
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read()


# ── T-336-01..02 — CHK-1112: the path becomes a file ────────────────────────


def test_t336_01_root_maps_to_the_index():
    """CHK-1112. `/` and `/?q` are the console's index, not a directory."""
    index = (FRONTEND_DIR / "index.html").resolve()
    assert static_target("/") == index
    assert static_target("/?q=1") == index
    assert static_target("/index.html") == index


def test_t336_02_real_asset_resolves_and_missing_is_none():
    """CHK-1112. A real asset is a path; a missing one is None, never the index."""
    assert static_target("/shell.js") == (FRONTEND_DIR / "shell.js").resolve()
    assert static_target("/style.css") == (FRONTEND_DIR / "style.css").resolve()
    assert static_target("/nope.js") is None
    assert static_target("/missing/deep/file.js") is None


# ── T-336-03..04 — CHK-1113: traversal and typing ───────────────────────────


def test_t336_03_traversal_is_refused_before_the_filesystem(tmp_path):
    """CHK-1113. Three traversal paths are refused, raw and percent-encoded."""
    assert static_target("/../etc/passwd") is None
    assert static_target("/..%2f..%2fetc%2fpasswd") is None
    assert static_target("/sub/../../../etc/passwd") is None

    # A symlink that points out of the tree is refused after it is resolved:
    # the string check cannot see it, the containment check can (INV-5682).
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    root = tmp_path / "frontend"
    root.mkdir()
    (root / "real.js").write_text("// ok", encoding="utf-8")
    (root / "escape.js").symlink_to(outside)
    assert static_target("/escape.js", root=root) is None
    assert static_target("/real.js", root=root) == (root / "real.js").resolve()


def test_t336_04_five_suffixes_are_typed():
    """CHK-1113. html, js, css, json and svg carry their own content type."""
    expected = {
        "index.html": "text/html",
        "shell.js": "text/javascript",
        "style.css": "text/css",
        "nav_contract.json": "application/json",
        "logo.svg": "image/svg+xml",
    }
    for name, prefix in expected.items():
        assert content_type_for(name).startswith(prefix), name
    assert content_type_for("blob.bin") == "application/octet-stream"
    assert content_type_for("UPPER.HTML").startswith("text/html")

    # The API is still the router's: a path under /api/ never becomes a file.
    assert is_api_path("/api/v3/observability/status")
    assert is_api_path("/api/v3/unknown")
    assert not is_api_path("/")
    assert not is_api_path("/shell.js")


# ── T-336-05 — CHK-1114: a real socket ────────────────────────────────────


def test_t336_05_the_console_serves_itself_over_a_socket():
    """CHK-1114. `/` and `/shell.js` are 200, the API is 200, a typo is 404."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, headers, body = _get(port, "/")
        assert status == 200
        assert headers.get("Content-Type", "").startswith("text/html")
        assert headers.get("Cache-Control") == "no-cache"
        assert body.lstrip().startswith(b"<!DOCTYPE html>")

        status, headers, _ = _get(port, "/shell.js")
        assert status == 200
        assert "javascript" in headers.get("Content-Type", "")

        status, headers, body = _get(port, "/api/v3/observability/status")
        assert status == 200
        assert headers.get("Content-Type", "").startswith("application/json")
        assert json.loads(body)["payload"]["service"] == "observability"

        status, headers, body = _get(port, "/nope.js")
        assert status == 404
        assert headers.get("Content-Type", "").startswith("application/json")
        assert json.loads(body)["error"] == "not_found"

        # An unknown API path is the router's JSON 404, not an HTML page.
        status, headers, _ = _get(port, "/api/v3/unknown")
        assert status == 404
        assert headers.get("Content-Type", "").startswith("application/json")
    finally:
        server.shutdown()
        server.server_close()


# ── T-336-06 — CHK-1115: the command the unit names ────────────────────────


def test_t336_06_serve_parses_and_the_unit_names_it():
    """CHK-1115. `peerforge serve --headless` is cmd_serve; the unit runs it."""
    from peerforge.cli import build_parser, cmd_serve

    args = build_parser().parse_args(["serve", "--headless"])
    assert args.func is cmd_serve
    assert (args.host, args.port) == ("127.0.0.1", 8593)

    unit = (ROOT / "packaging/deb/peerforge-adverge-research.service").read_text(encoding="utf-8")
    starts = [line for line in unit.splitlines() if line.startswith("ExecStart=")]
    assert starts == ["ExecStart=/usr/bin/peerforge serve --headless"]
    argv = starts[0].split("=", 1)[1].split()
    assert build_parser().parse_args(argv[1:]).func is cmd_serve

    # The unit that shipped before this Part names the same command, which is
    # why it had been unable to start: the CLI now has it.
    legacy = (ROOT / "packaging/systemd/peerforge-adverge-research-headless.service").read_text(encoding="utf-8")
    legacy_start = [line for line in legacy.splitlines() if line.startswith("ExecStart=")][0]
    assert build_parser().parse_args(legacy_start.split("=", 1)[1].split()[1:]).func is cmd_serve


# ── T-336-07..08 — CHK-1116: one source, one set of paths ──────────────────


def test_t336_07_package_name_and_version_come_from_one_source():
    """CHK-1116. The package name is defined once; the version is the window's."""
    meta = _build_metadata()
    conf = json.loads((ROOT / "native-gui/window/tauri.conf.json").read_text(encoding="utf-8"))
    script = (ROOT / "scripts/build_deb.sh").read_text(encoding="utf-8")

    assert meta["package"] == "peerforge-adverge"
    assert meta["version"] == conf["version"], "package and window must agree"
    assert meta["architecture"] == "amd64"
    assert meta["deb"].endswith(
        "%s_%s_%s.deb" % (meta["package"], meta["version"], meta["architecture"])
    )

    # One definition, and the version is never typed into the builder: if it
    # were, the package and the window could drift apart silently.
    assert script.count('PKG="') == 1
    assert conf["version"] not in script
    assert "tauri.conf.json" in script
    assert "Package: $PKG" in script
    assert "Version: $VERSION" in script


def test_t336_08_launcher_wrapper_and_desktop_agree_on_paths():
    """CHK-1116. Every artifact names the paths the builder installs to."""
    meta = _build_metadata()
    prefix, bindir, pkg = meta["prefix"], meta["bindir"], meta["package"]
    wrapper = (ROOT / "packaging/deb/peerforge").read_text(encoding="utf-8")
    launcher = (ROOT / "packaging/deb" / pkg).read_text(encoding="utf-8")
    desktop = (ROOT / "packaging/deb" / (pkg + ".desktop")).read_text(encoding="utf-8")
    script = (ROOT / "scripts/build_deb.sh").read_text(encoding="utf-8")

    assert prefix == "/usr/lib/peerforge"
    assert bindir == "/usr/bin"

    # the CLI wrapper: the install tree is on PYTHONPATH, the module is named once
    assert 'PYTHONPATH="%s' % prefix in wrapper
    assert "python3 -m peerforge.cli" in wrapper

    # the launcher: the two binaries it may run, and the port it trusts
    assert "%s/bin/peerforge-window" % prefix in launcher
    assert "%s/peerforge" % bindir in launcher
    assert "http://127.0.0.1:8593" in launcher

    # The desktop entries point at the canonical research launcher with the
    # GUI/TUI names, terminal flags, TryExec and icons the package installs.
    assert "Name=Research (GUI)" in desktop
    assert "Exec=research --gui" in desktop
    assert "Terminal=false" in desktop
    assert "Icon=%s" % meta["icon"] in desktop
    tui_desktop = (ROOT / "packaging/deb" / (pkg + "-tui.desktop")).read_text(encoding="utf-8")
    assert "Name=Research (TUI)" in tui_desktop
    assert "Exec=research --tui" in tui_desktop
    assert "TryExec=research" in tui_desktop
    assert "Terminal=true" in tui_desktop
    assert "Icon=utilities-terminal" in tui_desktop
    assert meta["icon"].endswith("/%s.png" % pkg)
    assert meta["tui_desktop"].endswith("/%s-tui.desktop" % pkg)
    assert meta["binaries"] == "peerforge,peerforge-adverge,research,pf-research,specdeck,specdeck-mcp"

    # the builder installs each artifact at the path the artifact assumes
    for destination in ('"$BUILD$BINDIR/peerforge"', '"$BUILD$BINDIR/$PKG"',
                        '"$BUILD$BINDIR/research"',
                        'ln -s research "$BUILD$BINDIR/pf-research"',
                        '"$BUILD$UNITDIR/$SERVICE.service"', '"$BUILD$APPDIR/$PKG.desktop"',
                        '"$BUILD$APPDIR/$PKG-tui.desktop"',
                        '"$BUILD$ICONDIR/$PKG.png"'):
        assert destination in script, destination


# ── T-336-09 — CHK-1117: the window and its CSP ───────────────────────────


def test_t336_09_window_loads_the_local_console_and_csp_needs_no_extra_host():
    """CHK-1117. The window loads the console; the API is 'self', not a host."""
    conf = json.loads((ROOT / "native-gui/window/tauri.conf.json").read_text(encoding="utf-8"))
    windows = conf["app"]["windows"]
    assert [window["url"] for window in windows] == ["http://127.0.0.1:8593"]

    csp = conf["app"]["security"]["csp"]
    connect = [part.strip() for part in csp.split(";") if part.strip().startswith("connect-src")]
    assert len(connect) == 1
    assert "'self'" in connect[0]
    # One origin for page and API means no host has to be granted to reach it.
    assert "127.0.0.1:8593" not in csp
    assert "devUrl" not in conf["build"]

    # The launcher opens the same origin the window loads.
    launcher = (ROOT / "packaging/deb/peerforge-adverge").read_text(encoding="utf-8")
    assert "http://127.0.0.1:8593" in launcher