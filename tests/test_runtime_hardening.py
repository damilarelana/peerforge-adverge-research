"""Runtime/HTTP hardening from the environment-exposure triage.

Three verified findings, each pinned so it cannot silently come back:

1. A 500 raised while reading a static asset serialised the asset's absolute
   filesystem path (and the exception text, which repeats it) to the client.
   The response now carries only a stable code, a generic sentence and a
   request id; the path and the exception stay in the server-side log.
2. ``serve`` bound whatever ``--host`` it was given. The console has no network
   authentication in front of it, so a public bind publishes every write route.
   A non-loopback host is refused unless ``--allow-remote-bind`` or
   ``ADVERGE_ALLOW_REMOTE_BIND=1`` is set, and the refusal names the risk.
3. The shipped units carry narrow hardening that cannot break the documented
   file access: every unit with ``ProtectSystem=strict`` also provisions the
   writable state path it needs.

Run: python3 -m pytest -q tests/test_runtime_hardening.py
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gui.backend import main as backend  # noqa: E402

DEB_UNIT = ROOT / "packaging/deb/peerforge-adverge-research.service"
HEADLESS_UNIT = ROOT / "packaging/systemd/peerforge-adverge-research-headless.service"


# ---------------------------------------------------------------- helpers
@pytest.fixture()
def server(monkeypatch):
    """A real threaded server on loopback; the caller patches what it needs."""
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), backend.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield httpd.server_address[1]
    finally:
        httpd.shutdown()
        httpd.server_close()


def _get(port, path):
    url = "http://127.0.0.1:%d%s" % (port, path)
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read()


class _FakeServer:
    """Stands in for ThreadingHTTPServer: records the bind and never serves."""

    last_bind = None

    def __init__(self, address, handler):
        _FakeServer.last_bind = address
        self.address = address

    def serve_forever(self):
        return None

    def server_close(self):
        return None


# ------------------------------------------------------- 1. the 500 answer
def test_t500_01_a_forced_static_read_failure_never_serialises_the_path(
        server, monkeypatch, tmp_path, caplog):
    """The exact triage case: an unreadable asset produced a 500 with its path."""
    unreadable = tmp_path / "unreadable-assets" / "secret-ui.js"
    monkeypatch.setattr(backend, "static_target", lambda url_path: unreadable)
    monkeypatch.setattr(backend, "is_client_route", lambda url_path: False)

    with caplog.at_level(logging.ERROR, logger="peerforge.gui"):
        status, headers, raw = _get(server, "/secret-ui.js")

    payload = json.loads(raw.decode("utf-8"))
    text = raw.decode("utf-8")

    assert status == 500
    assert payload["error"] == "internal_error"
    assert payload["message"], "a generic sentence must be present"
    assert payload["request_id"], "the response must carry the log's request id"
    # No absolute path, no exception text, no old fields: nothing the triage saw.
    assert str(unreadable) not in text
    assert str(tmp_path) not in text
    assert "Errno" not in text
    assert "path" not in payload and "fields" not in payload
    # The response header and the body name the same request, and the log — the
    # operator's side of the boundary — keeps the path and the reason.
    assert headers.get(backend.REQUEST_ID_HEADER) == payload["request_id"]
    assert payload["request_id"] in caplog.text
    assert str(unreadable) in caplog.text


def test_t500_02_a_readable_asset_is_still_served(server, monkeypatch, tmp_path):
    """The generic error must not turn the normal static path into a failure."""
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "app.js").write_text("window.PF = {};\n", encoding="utf-8")
    monkeypatch.setattr(backend, "FRONTEND_DIR", frontend)

    status, headers, raw = _get(server, "/app.js")

    assert status == 200
    assert raw == b"window.PF = {};\n"
    assert headers.get("Content-Type", "").startswith("text/javascript")


# ------------------------------------------------------- 2. bind refusal
def test_bind_01_loopback_is_allowed_and_public_is_not(monkeypatch):
    monkeypatch.delenv(backend.ALLOW_REMOTE_BIND_ENV, raising=False)
    for host in ("127.0.0.1", "localhost", "::1"):
        assert backend.remote_bind_allowed(host) is True
    assert backend.remote_bind_allowed("0.0.0.0") is False
    assert backend.remote_bind_allowed("192.168.1.9") is False


def test_bind_02_both_explicit_opt_ins_are_required_and_accepted(monkeypatch):
    monkeypatch.delenv(backend.ALLOW_REMOTE_BIND_ENV, raising=False)
    assert backend.remote_bind_allowed("0.0.0.0", allow_remote_bind=True) is True
    monkeypatch.setenv(backend.ALLOW_REMOTE_BIND_ENV, "1")
    assert backend.remote_bind_allowed("0.0.0.0") is True
    monkeypatch.setenv(backend.ALLOW_REMOTE_BIND_ENV, "no")
    assert backend.remote_bind_allowed("0.0.0.0") is False


def test_bind_03_the_refusal_names_the_risk_and_the_opt_in(monkeypatch):
    monkeypatch.delenv(backend.ALLOW_REMOTE_BIND_ENV, raising=False)
    message = backend.bind_refusal("0.0.0.0")
    assert "risk" in message
    assert "--allow-remote-bind" in message
    assert backend.ALLOW_REMOTE_BIND_ENV in message
    assert "127.0.0.1" in message


def test_bind_04_serve_refuses_before_a_socket_is_opened(monkeypatch, capsys):
    monkeypatch.delenv(backend.ALLOW_REMOTE_BIND_ENV, raising=False)
    monkeypatch.setattr(backend, "ThreadingHTTPServer", _FakeServer)
    with pytest.raises(SystemExit) as excinfo:
        backend.serve(host="0.0.0.0", port=0)
    assert excinfo.value.code == 2
    assert _FakeServer.last_bind is None
    assert "risk" in capsys.readouterr().err


def test_bind_05_serve_starts_when_the_opt_in_is_given(monkeypatch):
    monkeypatch.delenv(backend.ALLOW_REMOTE_BIND_ENV, raising=False)
    monkeypatch.setattr(backend, "ThreadingHTTPServer", _FakeServer)
    _FakeServer.last_bind = None
    backend.serve(host="0.0.0.0", port=0, allow_remote_bind=True)
    assert _FakeServer.last_bind == ("0.0.0.0", 0)


def test_bind_06_the_cli_refuses_public_and_forwards_the_opt_in(
        monkeypatch, capsys, tmp_path):
    from peerforge.cli import build_parser, cmd_serve

    calls = []

    def fake_serve(host, port, allow_remote_bind=False):
        calls.append((host, port, allow_remote_bind))

    monkeypatch.delenv("ADVERGE_ALLOW_REMOTE_BIND", raising=False)
    monkeypatch.setattr(backend, "serve", fake_serve)

    public = build_parser().parse_args(["serve", "--host", "0.0.0.0"])
    assert cmd_serve(public) == 2
    assert calls == []
    assert "risk" in capsys.readouterr().err

    allowed = build_parser().parse_args(
        ["serve", "--host", "0.0.0.0", "--allow-remote-bind"])
    assert cmd_serve(allowed) == 0
    assert calls == [("0.0.0.0", 8593, True)]

    # The shipped unit names no --host, so it keeps the loopback default and is
    # never refused.
    default = build_parser().parse_args(["serve", "--headless"])
    assert cmd_serve(default) == 0
    assert calls[-1] == ("127.0.0.1", 8593, False)


# ------------------------------------------------------- 3. the units
HARDENING_DIRECTIVES = (
    "NoNewPrivileges=true",
    "PrivateTmp=true",
    "ProtectHome=read-only",
    "ProtectKernelTunables=true",
    "ProtectKernelModules=true",
    "ProtectControlGroups=true",
    "ProtectClock=true",
    "ProtectHostname=true",
    "RestrictNamespaces=true",
    "RestrictRealtime=true",
    "RestrictSUIDSGID=true",
    "LockPersonality=true",
    "SystemCallArchitectures=native",
    "UMask=0077",
)


@pytest.mark.parametrize("unit_path", [DEB_UNIT, HEADLESS_UNIT])
def test_unit_01_the_narrow_hardening_is_present(unit_path):
    text = unit_path.read_text(encoding="utf-8")
    missing = [directive for directive in HARDENING_DIRECTIVES
               if directive not in text]
    assert missing == []


@pytest.mark.parametrize("unit_path", [DEB_UNIT, HEADLESS_UNIT])
def test_unit_02_strict_filesystem_protection_has_a_writable_path(unit_path):
    """`ProtectSystem=strict` is only safe when the state path is provisioned."""
    text = unit_path.read_text(encoding="utf-8")
    if "ProtectSystem=strict" not in text:
        return
    assert "StateDirectory=peerforge" in text, (
        "%s: ProtectSystem=strict without a provisioned writable state "
        "directory would break every state write" % unit_path.name)
    assert "ADVERGE_STATE_DIR=/var/lib/peerforge" in text


def test_unit_03_the_packaged_unit_still_names_the_command_the_launcher_uses():
    """Hardening must not rewrite ExecStart: the package and CLI agree on it."""
    text = DEB_UNIT.read_text(encoding="utf-8")
    starts = [line for line in text.splitlines() if line.startswith("ExecStart=")]
    assert starts == ["ExecStart=/usr/bin/peerforge serve --headless"]


def test_unit_05_the_packaged_unit_gates_a_read_only_trust_plane():
    """PART 425 §7: the mount is the deployment act, and the unit runs the probe.

    The unit states ProtectSystem=strict; the preflight makes the requirement
    executable: if a declared trust file is writable, systemd does not start the
    console. A commented line would be a suggestion, not a gate.
    """
    text = DEB_UNIT.read_text(encoding="utf-8")
    assert "ProtectSystem=strict" in text
    assert ("ExecStartPre=/usr/lib/peerforge/scripts/verify_trust_plane.py "
            "--require-read-only") in text
    # The preflight runs before the console, not after it.
    assert text.index("ExecStartPre=") < text.index("ExecStart=/usr/bin/peerforge")
    # The deploy example carries the same gate for a hand-installed tree.
    example = (ROOT / "deploy/peerforge-adverge-research.service").read_text(
        encoding="utf-8")
    assert "ExecStartPre=" in example and "--require-read-only" in example


def test_unit_04_systemd_can_parse_the_units(tmp_path):
    """`systemd-analyze verify` where the tool exists.

    A unit that names an executable absent on this host is verified from a copy
    whose ExecStart is /bin/true, so the check stays about unit syntax and
    directives rather than about what is installed.
    """
    analyzer = subprocess.run(["sh", "-c", "command -v systemd-analyze"],
                              capture_output=True, text=True)
    if analyzer.returncode != 0:
        pytest.skip("systemd-analyze is not installed")
    for unit_path in (DEB_UNIT, HEADLESS_UNIT):
        text = unit_path.read_text(encoding="utf-8")
        exec_path = _exec_path(text)
        target = unit_path
        if not Path(exec_path).exists():
            target = tmp_path / unit_path.name
            lines = []
            for line in text.splitlines():
                if line.startswith(("ExecStart=", "ExecStartPre=")):
                    command = line.split("=", 1)[1].split()[0]
                    if not Path(command).exists():
                        line = line.split("=", 1)[0] + "=/bin/true"
                lines.append(line)
            target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        result = subprocess.run(["systemd-analyze", "verify", str(target)],
                                capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, (unit_path.name, result.stderr)


def _exec_path(text):
    for line in text.splitlines():
        if line.startswith("ExecStart="):
            return line.split("=", 1)[1].split()[0]
    raise AssertionError("no ExecStart in unit")
