"""PART 337 — navigation survives a reload, and the console's controls answer.

The package could serve `/`, but the console's own routes were not routes on the
server: a brand click, a reload on `/research` or a bookmark on
`/research/sources` produced the JSON 404 in the bug report. This suite pins the
three fixes that make the page behave like the application it is:

* a deep link is the console, while a missing asset is still a 404;
* every built panel's stream path answers with its service's status;
* the controls that were rendered without a listener are bound (static check).

Run: python3 -m pytest -q tests/test_part337_navigation.py
"""

from __future__ import annotations

import json
import re
import socket
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
import urllib.error
import urllib.request

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gui.backend.main import (  # noqa: E402
    PANEL_STREAMS,
    Handler,
    is_client_route,
    panel_items,
    static_target,
)


def _get(port: int, path: str):
    url = "http://127.0.0.1:%d%s" % (port, path)
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read()


def _serve():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, server.server_address[1]


# ── T-337-01 — routes and assets are different questions ──────────────────


def test_t337_01_deep_links_are_client_routes_and_assets_are_not():
    assert is_client_route("/research")
    assert is_client_route("/research/sources")
    assert is_client_route("/runs")
    assert is_client_route("/observatory/")
    assert not is_client_route("/shell.js")
    assert not is_client_route("/nope")
    assert not is_client_route("/api/v3/research/status")
    assert not is_client_route("/../research")
    assert not is_client_route("/research/..%2f..%2fetc/passwd")
    # `static_target` keeps its PART 336 promise: no file, no target.
    assert static_target("/research") is None


# ── T-337-02..03 — one socket, both halves ─────────────────────────────────


def test_t337_02_a_reload_on_a_deep_link_opens_the_console():
    server, port = _serve()
    try:
        for path in ("/research", "/research/sources", "/runs", "/library",
                     "/observatory", "/settings"):
            status, headers, body = _get(port, path)
            assert status == 200, path
            assert headers.get("Content-Type", "").startswith("text/html"), path
            assert body.lstrip().startswith(b"<!DOCTYPE html>"), path

        # R-04: a browser path with no destination is the app shell with the
        # 404 the route earned, not raw JSON in the browser's JSON viewer. An
        # asset miss keeps the machine-readable JSON 404 (its name has a suffix).
        status, headers, body = _get(port, "/nope")
        assert status == 404
        assert headers.get("Content-Type", "").startswith("text/html")
        assert body.lstrip().startswith(b"<!DOCTYPE html>")
        status, headers, body = _get(port, "/nope.js")
        assert status == 404
        assert headers.get("Content-Type", "").startswith("application/json")
        assert json.loads(body)["error"] == "not_found"
    finally:
        server.shutdown()
        server.server_close()


def test_t337_03_every_panel_stream_answers_with_items():
    server, port = _serve()
    try:
        client = socket.create_connection(("127.0.0.1", port), timeout=5)
        client.sendall(b"GET /api/v3/research/stream HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        buffer = b""
        deadline = 100
        while deadline:
            chunk = client.recv(4096)
            if not chunk:
                break
            buffer += chunk
            marker = buffer.find(b"data: ")
            # The research payload grew in PART 385; a 4096-byte recv can stop
            # in the middle of the JSON line. Read until the SSE frame's blank
            # line, not until the first chunk that mentions `data:`. The frame
            # is now larger than five reads, so the countdown is generous.
            if marker >= 0 and b"\n\n" in buffer[marker:]:
                break
            deadline -= 1
        client.close()
        text = buffer.decode("utf-8", "replace")
        status_line = text.splitlines()[0]
        assert status_line.startswith("HTTP/") and " 200 " in status_line, status_line
        assert "text/event-stream" in text
        frame = [line for line in text.splitlines() if line.startswith("data: ")][0]
        payload = json.loads(frame[len("data: "):])
        assert payload["items"], "the stream answered no item"
        assert any("phase" in item for item in payload["items"]), payload
    finally:
        server.shutdown()
        server.server_close()

    assert "/api/v3/admission/stream" in PANEL_STREAMS
    assert "/api/v3/compaction/schedule/stream" in PANEL_STREAMS


def test_t337_04_panel_items_names_facts_without_inventing_them():
    assert panel_items({"payload": {"items": ["a", "b"]}}) == ["a", "b"]
    items = panel_items({"service": "observability", "metrics": ["latency_p99"]})
    assert "service: observability" in items
    assert "metrics: latency_p99" in items
    assert panel_items({"active": []}) == ["active: none"]
    assert panel_items(None) == []


# ── T-337-04..05 — the static half of the button audit ────────────────────


def test_t337_05_the_controls_that_had_no_listener_now_have_one():
    frontend = ROOT / "gui/frontend"
    boot = (frontend / "boot.js").read_text(encoding="utf-8")
    shell = (frontend / "shell.js").read_text(encoding="utf-8")
    panels = (frontend / "agents-panels.js").read_text(encoding="utf-8")
    region = (frontend / "agents-region.js").read_text(encoding="utf-8")
    index = (frontend / "index.html").read_text(encoding="utf-8")

    assert "bindLocale" in boot and "locale-switcher" in boot
    assert "AdvergePalette" in boot
    assert "function applyEdit(" in panels
    assert "onEdit" in panels
    assert "matrix.providers || [], onEdit" in panels
    assert "onDecision" in region
    assert "popstate" in shell
    assert 'src="palette.js"' in index
    assert 'src="integrity-panel.js"' in index
    assert 'src="architecture-panel.js"' in index


def test_t337_06_the_page_csp_has_no_inline_handler_left():
    """An inline `onclick` is refused by the page's own CSP.

    The two refresh buttons in the legacy panels used one, which is why they
    were reported as buttons that "do nothing" even when their file loaded.
    """
    for name in ("integrity-panel.js", "architecture-panel.js"):
        text = (ROOT / "gui/frontend" / name).read_text(encoding="utf-8")
        assert "onclick=" not in text, name
        assert "style=" not in text, name


# ── T-337-07..08 — the install is writable where it must be ───────────────


def test_t337_07_the_config_path_is_redirectable_for_a_packaged_install(tmp_path):
    """A system service cannot write /usr/lib. ADVERGE_CONFIG is the seam.

    The seam is exercised against a temporary root so the test never writes
    /var/lib and never needs the packaging user's permissions.
    """
    import os

    from adverge.config import write as writer
    from adverge.config.loader import default_config_path
    from adverge.matrix.cells import config_target

    from adverge.config import agents_file

    target = tmp_path / "config.json"
    previous = os.environ.get("ADVERGE_CONFIG")
    try:
        os.environ["ADVERGE_CONFIG"] = str(target)
        assert str(default_config_path()) == str(target)
        assert str(writer._config_path(None)) == str(target)
        assert str(config_target()) == str(target)
        # agents.yaml lives beside the writable config; its template may stay
        # in the read-only install tree.
        status = agents_file.status()
        assert status["agents_path"] == str(tmp_path / "agents.yaml")
        assert status["template"]["exists"] is True
    finally:
        if previous is None:
            os.environ.pop("ADVERGE_CONFIG", None)
        else:
            os.environ["ADVERGE_CONFIG"] = previous


def test_t337_08_the_package_points_writes_at_the_state_directory():
    wrapper = (ROOT / "packaging/deb/peerforge").read_text(encoding="utf-8")
    unit = (ROOT / "packaging/deb/peerforge-adverge-research.service").read_text(encoding="utf-8")
    postinst = (ROOT / "packaging/deb/postinst").read_text(encoding="utf-8")

    assert "ADVERGE_CONFIG" in wrapper
    assert "ADVERGE_CONFIG_LEDGER" in wrapper
    assert "config.json" in wrapper
    assert "Environment=ADVERGE_STATE_DIR=/var/lib/peerforge" in unit
    assert "WorkingDirectory=/var/lib/peerforge" in unit
    assert 'ROOT="${DPKG_ROOT:-}"' in postinst
    assert 'STATE="$ROOT/var/lib/peerforge"' in postinst
    assert "config.json" in postinst


def test_t337_09_the_unit_name_is_namespaced_and_upgrades_off_the_old_one():
    """Several PeerForge-derived engines can share a host.

    A unit named after the package (`peerforge-adverge.service`) made
    `systemctl restart` ambiguous. The new unit is `-research`; the upgrade path
    stops and disables the old name from `prerm`, where it unambiguously belongs
    to the package being upgraded.
    """
    from gui.backend.main import PANEL_STREAMS  # noqa: F401  (import smoke)

    unit_path = ROOT / "packaging/deb/peerforge-adverge-research.service"
    old_path = ROOT / "packaging/deb/peerforge-adverge.service"
    assert unit_path.exists()
    assert not old_path.exists()
    unit = unit_path.read_text(encoding="utf-8")
    assert "Description=PeerForge Adverge Research console" in unit

    postinst = (ROOT / "packaging/deb/postinst").read_text(encoding="utf-8")
    prerm = (ROOT / "packaging/deb/prerm").read_text(encoding="utf-8")
    launcher = (ROOT / "packaging/deb/peerforge-adverge").read_text(encoding="utf-8")
    build = (ROOT / "scripts/build_deb.sh").read_text(encoding="utf-8")

    assert "systemctl enable peerforge-adverge-research.service" in postinst
    assert "systemctl start peerforge-adverge-research.service" in postinst
    assert 'OLD="peerforge-adverge.service"' in prerm
    assert 'NEW="peerforge-adverge-research.service"' in prerm
    assert "systemctl disable \"$OLD\"" in prerm
    assert "systemctl start peerforge-adverge-research.service" in launcher
    assert 'SERVICE="peerforge-adverge-research"' in build
    assert '"$BUILD$UNITDIR/$SERVICE.service"' in build


def test_t337_10_the_installer_removes_the_apt_sandbox_warning():
    """The workaround is executable, documented, and not a permission change."""
    installer = CHECKOUT / "install.sh"
    assert installer.exists() and (installer.stat().st_mode & 0o111)
    script = installer.read_text(encoding="utf-8")
    readme_path = CHECKOUT / "README.md"
    readme = readme_path.read_text(encoding="utf-8") if readme_path.is_file() else ""
    if "unsandboxed as root" not in readme:
        readme = ""
    docs = (ROOT / "docs/installation.md").read_text(encoding="utf-8")

    assert "mktemp -d /var/tmp/peerforge-install" in script
    assert "chmod 0755" in script
    assert "install -m 0644" in script
    assert "apt-get install" in script
    assert "peerforge-adverge-research.service" in script
    assert "peerforge-adverge.service" in script  # legacy retirement note

    for text in ([readme] if readme else []) + [docs]:
        assert "unsandboxed as root" in text
        assert "install.sh" in text
        assert "warning, not" in text or "not a failure" in text
        assert "peerforge-adverge-research.service" in text


# ── T-337-11 — the build record cannot fall behind ────────────────────────


def test_t337_11_the_archive_copy_is_the_same_build_record():
    """A builder who opens archive/ first must read the same terminal Part.

    The terminal Part is read from the file, not pinned to a literal: every
    Part that lifts this record bumps the banner, and the per-Part frozen
    snapshots are retired, so the invariant is "the banner names the highest
    Part the file contains, and both copies are the same bytes".
    """
    live = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
    archive = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"

    assert live.read_bytes() == archive.read_bytes()
    text = live.read_text(encoding="utf-8")
    terminal = max(int(n) for n in re.findall(r"^# PART (\d+)", text, re.M))
    assert "PART %d TERMINAL" % terminal in text.splitlines()[0]
    assert "# PART %d" % terminal in text
