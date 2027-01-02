"""Deterministic tests for the TUI-first launcher, desktop icons and packaging.

Covers canonical ``research``/``pf-research`` entries, CLI mode dispatch,
pass-through TUI arguments, non-TTY/no-args usage, ``--serve`` delegation,
``--web``/``--gui`` browser/window behavior, service reuse/autostart/no-start,
idempotent lock/pid/log, bounded readiness, doctor output (no secrets), desktop
entry contracts, build script installation and legacy wrapper compatibility.
All process/network behavior is injected or fake; no test starts a real
service, builds a package or launches a browser/window.
"""
from __future__ import annotations

import fcntl
import json
import os
import stat
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from peerforge import launcher

ROOT = Path(__file__).resolve().parents[1]
PKG_DIR = ROOT / "packaging" / "deb"


def _probe(url="http://127.0.0.1:8593", reachable=False, status=0, payload=None,
           error="unreachable"):
    return launcher.ServiceProbe(url=url, reachable=reachable, status=status,
                                 payload=dict(payload or {}), error="" if reachable else error)


class _Proc:
    def __init__(self, pid=4321, exit_code=None):
        self.pid = pid
        self.exit_code = exit_code
        self.killed = False
        self.terminated = False

    def poll(self):
        return self.exit_code

    def kill(self):
        self.killed = True

    def terminate(self):
        self.terminated = True


def _patch_main(monkeypatch, *, tty=True, ensure_result=None, health=None):
    calls = {"tui": [], "serve": [], "ensure": [], "web": [], "gui": []}
    monkeypatch.setattr(launcher, "is_interactive_tty", lambda: bool(tty))
    monkeypatch.setattr(launcher, "run_tui",
                        lambda argv: (calls["tui"].append(list(argv)) or 0))
    monkeypatch.setattr(launcher, "run_serve",
                        lambda argv: (calls["serve"].append(list(argv)) or 0))
    monkeypatch.setattr(launcher, "launch_web",
                        lambda url: (calls["web"].append(url) or (True, "opened web")))
    monkeypatch.setattr(launcher, "launch_gui",
                        lambda url: (calls["gui"].append(url) or (True, "opened gui")))

    def fake_ensure(url, **kwargs):
        calls["ensure"].append((url, dict(kwargs)))
        if ensure_result is not None:
            result = ensure_result(url, kwargs)
        else:
            result = launcher.EnsureResult(True, "reused", url,
                                           detail="service already reachable")
        return result

    monkeypatch.setattr(launcher, "ensure_service", fake_ensure)
    monkeypatch.setattr(launcher, "check_health",
                        health or (lambda url, timeout=0.7: _probe(url, True, 200,
                                                                   {"healthy": True})))
    return calls


# ── CLI / launcher dispatch ─────────────────────────────────────────────────


def test_tty_no_args_autostarts_reuses_then_launches_tui(monkeypatch):
    calls = _patch_main(
        monkeypatch, tty=True,
        ensure_result=lambda url, kw: launcher.EnsureResult(
            True, "started", "http://127.0.0.1:8777", pid=123,
            detail="started"))
    rc = launcher.main([])
    assert rc == 0
    assert calls["ensure"] == [("http://127.0.0.1:8593",
                                {"can_start": True, "no_start": False})]
    assert calls["tui"] == [["--service", "http://127.0.0.1:8777"]]


def test_non_tty_no_args_prints_usage_error_and_never_curses_or_starts(monkeypatch, capsys):
    calls = _patch_main(monkeypatch, tty=False)
    rc = launcher.main([])
    out = capsys.readouterr()
    assert rc == 2
    assert "usage:" in out.err.lower() and "--once" in out.err
    assert "\x1b" not in out.err and "\x1b" not in out.out
    assert calls["tui"] == [] and calls["ensure"] == []


def test_tui_flag_passes_arguments_through_and_attach_only_never_starts(monkeypatch):
    calls = _patch_main(monkeypatch, tty=True)
    rc = launcher.main([
        "--tui", "--service", "http://127.0.0.1:9000", "--fixture", "sequential",
        "--width", "120", "--height", "40", "--destination", "runs",
        "--attach-run", "task-1", "--interval", "0.5", "--mock", "--no-color",
    ])
    assert rc == 0
    # Fixture replay needs no service and no ensure call; explicit --service is
    # forwarded to the TUI.
    assert calls["ensure"] == []
    argv = calls["tui"][0]
    for expected in (["--service", "http://127.0.0.1:9000"],
                     ["--fixture", "sequential"], ["--width", "120"],
                     ["--height", "40"], ["--destination", "runs"],
                     ["--attach-run", "task-1"], ["--interval", "0.5"],
                     ["--mock"], ["--no-color"]):
        assert expected == argv[argv.index(expected[0]):argv.index(expected[0]) + len(expected)]


def test_tui_attach_only_and_no_start_failure_paths(monkeypatch, capsys):
    # Explicit --service without fixture: attach only, never autostart.
    calls = _patch_main(monkeypatch, tty=True, ensure_result=lambda url, kw: (
        launcher.EnsureResult(False, "unavailable", url,
                              detail="service_unavailable: x; --service never "
                                     "auto-starts a service. Run `research --doctor` for details.")
    ))
    rc = launcher.main(["--tui", "--service", "http://127.0.0.1:9000"])
    assert rc == 1
    assert calls["ensure"] == [("http://127.0.0.1:9000",
                                {"can_start": False, "no_start": False})]
    assert calls["tui"] == []
    err = capsys.readouterr().err
    assert "service_unavailable" in err and "research --doctor" in err

    calls = _patch_main(monkeypatch, tty=True, ensure_result=lambda url, kw: (
        launcher.EnsureResult(False, "unavailable", url,
                              detail="service_unavailable: x; --no-start never "
                                     "auto-starts a service. Run `research --doctor` for details.")
    ))
    rc = launcher.main(["--tui", "--no-start"])
    assert rc == 1
    assert calls["ensure"] == [("http://127.0.0.1:8593",
                                {"can_start": True, "no_start": True})]
    assert "research --doctor" in capsys.readouterr().err


def test_tui_non_tty_explicit_does_not_autostart_and_lets_tui_refuse(monkeypatch):
    calls = _patch_main(monkeypatch, tty=False)
    rc = launcher.main(["--tui"])
    assert rc == 0  # fake TUI returned 0; real TUI prints its non-TTY refusal
    assert calls["ensure"] == []
    assert calls["tui"] == [[]]


def test_once_fixture_never_probes_or_starts_and_passes_snapshot_args(monkeypatch):
    calls = _patch_main(monkeypatch, tty=False)
    rc = launcher.main(["--once", "--fixture", "phased", "--width", "80",
                        "--height", "24", "--destination", "runs"])
    assert rc == 0
    assert calls["ensure"] == []
    assert calls["tui"] == [[
        "--once", "--fixture", "phased", "--width", "80", "--height", "24",
        "--destination", "runs"]]


def test_once_without_fixture_never_autostarts_and_uses_reachable_or_explicit(monkeypatch):
    # Reachable service: pass it; never ensure/spawn.
    calls = _patch_main(monkeypatch, tty=False,
                        health=lambda url, timeout=0.7: _probe(url, True, 200,
                                                               {"healthy": True}))
    rc = launcher.main(["--once", "--width", "80", "--height", "24"])
    assert rc == 0
    assert calls["ensure"] == []
    assert "--service" in calls["tui"][0]

    # Unreachable default: still no autostart and no --service claim.
    calls = _patch_main(monkeypatch, tty=False,
                        health=lambda url, timeout=0.7: _probe(url, False))
    rc = launcher.main(["--once"])
    assert rc == 0
    assert calls["ensure"] == []
    assert calls["tui"] == [["--once"]]

    # Explicit --service is forwarded even if unreachable (TUI shows disconnected).
    calls = _patch_main(monkeypatch, tty=False,
                        health=lambda url, timeout=0.7: _probe(url, False))
    rc = launcher.main(["--once", "--service", "http://127.0.0.1:9001"])
    assert rc == 0
    assert calls["ensure"] == []
    assert calls["tui"][0][:3] == ["--once", "--service", "http://127.0.0.1:9001"]

    # --once --no-start fails clearly if service unavailable.
    calls = _patch_main(monkeypatch, tty=False,
                        ensure_result=lambda url, kw: launcher.EnsureResult(
                            False, "unavailable", url,
                            detail="service_unavailable: x; Run `research --doctor`."))
    rc = launcher.main(["--once", "--no-start"])
    assert rc == 1
    assert calls["ensure"][0][1] == {"can_start": False, "no_start": True,
                                     "timeout": 0.2}
    assert calls["tui"] == []


def test_web_and_gui_launch_and_browser_errors(monkeypatch, capsys):
    calls = _patch_main(monkeypatch, tty=False)
    rc = launcher.main(["--web"])
    assert rc == 0 and calls["web"] == ["http://127.0.0.1:8593"]
    assert calls["ensure"] == [("http://127.0.0.1:8593",
                                {"can_start": True, "no_start": False})]

    calls = _patch_main(monkeypatch, tty=False)
    rc = launcher.main(["--web", "--service", "http://127.0.0.1:9002"])
    assert rc == 0 and calls["web"] == ["http://127.0.0.1:9002"]
    assert calls["ensure"] == [("http://127.0.0.1:9002",
                                {"can_start": False, "no_start": False})]

    calls = _patch_main(monkeypatch, tty=False)
    rc = launcher.main(["--gui"])
    assert rc == 0 and calls["gui"] == ["http://127.0.0.1:8593"]

    # Named error when no browser is available.
    calls = _patch_main(monkeypatch, tty=False)
    monkeypatch.setattr(launcher, "launch_web",
                        lambda url: (False, "browser_unavailable: no browser opener found"))
    rc = launcher.main(["--web"])
    assert rc == 1
    assert "browser_unavailable" in capsys.readouterr().err

    # Ensure failure prevents opening anything.
    calls = _patch_main(monkeypatch, tty=False, ensure_result=lambda url, kw: (
        launcher.EnsureResult(False, "unavailable", url,
                              detail="service_unavailable: x; Run `research --doctor`.")))
    rc = launcher.main(["--web"])
    assert rc == 1 and calls["web"] == []
    assert "research --doctor" in capsys.readouterr().err


def test_web_gui_helper_browser_and_window_contract(tmp_path, monkeypatch):
    opened = []

    def popen(argv, **kwargs):
        opened.append(list(argv))
        return _Proc(1)

    ok, message = launcher.open_web("http://127.0.0.1:8593", which=lambda _name: None,
                                    popen=popen)
    assert ok is False and "browser_unavailable" in message
    ok, message = launcher.open_web("http://127.0.0.1:8593",
                                    which=lambda _name: "/usr/bin/xdg-open",
                                    popen=popen)
    assert ok is True and opened[-1] == ["/usr/bin/xdg-open", "http://127.0.0.1:8593"]

    window = tmp_path / "peerforge-window"
    window.write_text("#!/bin/sh\n", encoding="utf-8")
    window.chmod(0o755)
    opened.clear()
    ok, message = launcher.launch_gui("http://127.0.0.1:8593", window=window,
                                      which=lambda _name: None, popen=popen)
    assert ok is True and opened[-1] == [str(window)]
    # Missing window falls back to browser; missing browser names the error.
    monkeypatch.setattr(launcher, "find_window_binary",
                        lambda which=None: None)
    ok, message = launcher.launch_gui("http://127.0.0.1:8593", window=None,
                                      which=lambda _name: None, popen=popen)
    assert ok is False and "browser_unavailable" in message


def test_serve_delegates_existing_arguments_and_conflicts_are_usage_errors(monkeypatch, capsys):
    calls = _patch_main(monkeypatch, tty=False)
    rc = launcher.main(["--serve", "--host", "127.0.0.1", "--port", "0",
                        "--headless"])
    assert rc == 0
    assert calls["serve"] == [["--host", "127.0.0.1", "--port", "0", "--headless"]]
    assert calls["ensure"] == []
    for argv in (["--serve", "--tui"], ["--tui", "--web"], ["--gui", "--web"],
                 ["--once", "--web"], ["--serve", "--no-start"]):
        calls = _patch_main(monkeypatch, tty=True)
        rc = launcher.main(argv)
        assert rc == 2, argv
        assert "usage:" in capsys.readouterr().err.lower()


def test_build_stamp_falls_back_to_retrieval_version(tmp_path, monkeypatch):
    version_dir = tmp_path / "adverge" / "retrieval"
    version_dir.mkdir(parents=True)
    (version_dir / "version.py").write_text('VERSION = "9.10.999"\n', encoding="utf-8")
    monkeypatch.setattr(launcher, "_app_root", lambda: tmp_path)
    monkeypatch.setattr(launcher, "_checkout_root", lambda: tmp_path)
    stamp = launcher.build_stamp()
    assert stamp["version"] == "9.10.999"
    assert stamp["source"].endswith("version.py")


def test_help_version_and_non_loopback_service_refusal(monkeypatch, capsys):
    monkeypatch.setattr(launcher, "build_stamp",
                        lambda: {"version": "9.10.118", "commit": "abc1234",
                                 "dirty": False, "source": "test"})
    rc = launcher.main(["--help"])
    out = capsys.readouterr()
    assert rc == 0
    assert "--tui" in out.out and "--gui" in out.out and "--web" in out.out
    assert "--serve" in out.out and "--doctor" in out.out and "--once" in out.out
    assert "--service" in out.out and "--no-start" in out.out

    rc = launcher.main(["--version"])
    out = capsys.readouterr()
    assert rc == 0 and "9.10.118" in out.out and "PeerForge Adverge Research" in out.out

    calls = _patch_main(monkeypatch, tty=True)
    rc = launcher.main(["--tui", "--service", "http://example.com:8593"])
    err = capsys.readouterr().err
    assert rc == 2 and "loopback" in err.lower()
    assert calls["ensure"] == [] and calls["tui"] == []
    rc = launcher.main(["--doctor", "--service", "http://user:pass@127.0.0.1:8593"])
    assert rc == 2 and "credentials" in capsys.readouterr().err


# ── doctor ──────────────────────────────────────────────────────────────────


def test_doctor_reports_health_paths_auth_and_build_without_secrets(monkeypatch, tmp_path, capsys):
    secret = "sk-doctor-secret-value-123456"
    monkeypatch.setenv("DEMO_API_KEY", secret)
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ADVERGE_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("PEERFORGE_LAUNCHER_DIR", str(tmp_path / "launcher"))

    monkeypatch.setattr(launcher, "check_health", lambda url, timeout=0.7: _probe(
        url, True, 200, {"healthy": True, "version": "9.10.118",
                         "commit": "abc1234", "pid": 77, "port": 8593}))
    monkeypatch.setattr(launcher, "_http_json", lambda url, timeout=0.7: (
        200, {"pid": 77, "port": 8593, "routes": 133, "uptime_s": 4.2}, ""))
    monkeypatch.setattr(launcher, "build_stamp", lambda: {
        "version": "9.10.118", "commit": "abc1234", "dirty": False,
        "source": "/usr/lib/peerforge/BUILD_INFO.json"})
    lines = launcher.doctor_report("http://127.0.0.1:8593")
    text = "\n".join(lines)
    assert "version: 9.10.118" in text
    assert "commit=abc1234" in text
    assert "health: reachable" in text and "healthy=True" in text
    assert "identity: pid=77 port=8593 routes=133" in text
    assert "state: %s" % (tmp_path / "state") in text
    assert "config: %s" % (tmp_path / "config.json") in text
    assert "launcher_dir: %s" % (tmp_path / "launcher") in text
    assert "service_lock:" in text and "service_pid:" in text and "service_log:" in text
    assert "loopback-only" in text and "Host/Origin" in text
    assert "legacy /usr/bin/peerforge" in text
    assert "Research (GUI)" in text and "Research (TUI)" in text
    assert secret not in text

    monkeypatch.setattr(launcher, "check_health", lambda url, timeout=0.7: _probe(
        url, False, 0, error="connection refused"))
    text = "\n".join(launcher.doctor_report("http://127.0.0.1:8593"))
    assert "health: unreachable (connection refused)" in text
    assert "research --doctor" in text
    assert secret not in text


def test_doctor_main_never_calls_ensure_and_prints_report(monkeypatch, capsys):
    calls = _patch_main(monkeypatch, tty=True)
    monkeypatch.setattr(launcher, "doctor_report",
                        lambda service: ["doctor-line-1", "service: %s" % service])
    rc = launcher.main(["--doctor", "--service", "http://127.0.0.1:9010"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "doctor-line-1" in out and "http://127.0.0.1:9010" in out
    assert calls["ensure"] == [] and calls["tui"] == []


# ── service autostart / lock / idempotence ─────────────────────────────────


def test_ensure_service_reuses_running_service_without_spawning(tmp_path):
    spawned = []
    result = launcher.ensure_service(
        "http://127.0.0.1:8593",
        health=lambda url: _probe(url, True, 200, {"healthy": True}),
        spawn=lambda url, log: spawned.append((url, log)) or _Proc(),
        runtime_dir=tmp_path)
    assert result.ok is True and result.action == "reused"
    assert spawned == []
    assert result.pid is None


def test_ensure_service_starts_user_service_with_lock_pid_log(tmp_path):
    spawned = []

    def spawn(url, log):
        spawned.append((url, str(log)))
        assert Path(log).parent == tmp_path
        return _Proc(pid=555)

    probes = iter([_probe(), _probe(), _probe("http://127.0.0.1:8593", True, 200,
                                              {"healthy": True})])

    def health(url):
        return next(probes, _probe(url, True, 200, {"healthy": True}))

    result = launcher.ensure_service("http://127.0.0.1:8593", health=health,
                                     spawn=spawn, runtime_dir=tmp_path, timeout=1.0)
    assert result.ok is True and result.action == "started"
    assert result.pid == 555
    assert spawned == [("http://127.0.0.1:8593", str(tmp_path / "service.log"))]
    pid_file = tmp_path / "service.pid"
    payload = json.loads(pid_file.read_text(encoding="utf-8"))
    assert payload["pid"] == 555 and payload["url"] == "http://127.0.0.1:8593"
    assert stat.S_IMODE(pid_file.stat().st_mode) == 0o600
    assert (tmp_path / "service.lock").exists()
    assert stat.S_IMODE((tmp_path / "service.lock").stat().st_mode) == 0o600

    # Idempotent: once healthy, a second call reuses and does not spawn again.
    result2 = launcher.ensure_service(
        "http://127.0.0.1:8593",
        health=lambda url: _probe(url, True, 200, {"healthy": True}),
        spawn=spawn, runtime_dir=tmp_path, timeout=1.0)
    assert result2.ok is True and result2.action == "reused"
    assert len(spawned) == 1


def test_ensure_service_no_start_attach_only_and_spawn_failures(tmp_path):
    spawned = []
    result = launcher.ensure_service(
        "http://127.0.0.1:8593", can_start=False,
        health=lambda url: _probe(url, False, 0, error="refused"),
        spawn=lambda url, log: spawned.append(url) or _Proc(),
        runtime_dir=tmp_path)
    assert result.ok is False and result.action == "unavailable"
    assert "service_unavailable" in result.detail and "--service" in result.detail
    assert "research --doctor" in result.detail
    assert spawned == []

    result = launcher.ensure_service(
        "http://127.0.0.1:8593", no_start=True,
        health=lambda url: _probe(url, False, 0, error="refused"),
        spawn=lambda url, log: spawned.append(url) or _Proc(),
        runtime_dir=tmp_path)
    assert result.ok is False and "--no-start" in result.detail
    assert spawned == []

    # Spawn raises: named failure with doctor hint.
    def bad_spawn(url, log):
        raise OSError("exec refused")

    result = launcher.ensure_service(
        "http://127.0.0.1:8593",
        health=lambda url: _probe(url, False, 0, error="refused"),
        spawn=bad_spawn, runtime_dir=tmp_path / "bad", timeout=0.5)
    assert result.ok is False and result.action == "failed"
    assert "service_start_failed" in result.detail
    assert "exec refused" in result.detail and "research --doctor" in result.detail

    # Child exits before readiness: named exit code and no kill call.
    proc = _Proc(pid=999, exit_code=7)

    def spawn_exit(url, log):
        Path(log).write_text("service failed to bind\n", encoding="utf-8")
        return proc

    result = launcher.ensure_service(
        "http://127.0.0.1:8593",
        health=lambda url: _probe(url, False, 0, error="refused"),
        spawn=spawn_exit, runtime_dir=tmp_path / "exit", timeout=0.5)
    assert result.ok is False and "exited with code 7" in result.detail
    assert result.pid == 999
    assert proc.killed is False and proc.terminated is False
    assert (tmp_path / "exit" / "service.log").exists()


def test_ensure_service_bounded_wait_never_kills_and_concurrent_lock_waits(tmp_path):
    proc = _Proc(pid=777, exit_code=None)
    clock = [0.0]

    def sleep(seconds):
        clock[0] += seconds

    result = launcher.ensure_service(
        "http://127.0.0.1:8593",
        health=lambda url: _probe(url, False, 0, error="refused"),
        spawn=lambda url, log: proc, runtime_dir=tmp_path / "timeout",
        timeout=0.35, clock=lambda: clock[0], sleep=sleep)
    assert result.ok is False
    assert "did not become ready within" in result.detail
    assert "did not kill" in result.detail and "research --doctor" in result.detail
    assert 0.35 <= clock[0] < 0.6
    assert proc.killed is False and proc.terminated is False

    # Another launcher holds the lock: this one must not spawn, must wait
    # bounded and name the in-progress failure (or reuse if health arrives).
    lock_dir = tmp_path / "busy"
    lock_dir.mkdir()
    lock_path = lock_dir / "service.lock"
    holder = open(lock_path, "a+", encoding="utf-8")
    fcntl.flock(holder.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    spawned = []
    clock2 = [0.0]
    try:
        result2 = launcher.ensure_service(
            "http://127.0.0.1:8593",
            health=lambda url: _probe(url, False, 0, error="refused"),
            spawn=lambda url, log: spawned.append(url) or _Proc(),
            runtime_dir=lock_dir, timeout=0.25,
            clock=lambda: clock2[0],
            sleep=lambda s: clock2.__setitem__(0, clock2[0] + s))
        assert result2.ok is False
        assert "service_start_in_progress" in result2.detail
        assert spawned == []
        assert 0.25 <= clock2[0] < 0.4
    finally:
        fcntl.flock(holder.fileno(), fcntl.LOCK_UN)
        holder.close()


def test_ensure_service_rejects_non_loopback_and_service_command_is_loopback():
    result = launcher.ensure_service("http://example.com:8593",
                                     health=lambda url: _probe(url, True),
                                     spawn=lambda url, log: _Proc())
    assert result.ok is False and "non_loopback_service" in result.detail
    assert launcher.validate_loopback_service("http://127.0.0.1:8593/") == "http://127.0.0.1:8593"
    assert launcher.validate_loopback_service("http://localhost:9000") == "http://localhost:9000"
    assert launcher.validate_loopback_service("http://[::1]:8593") == "http://[::1]:8593"
    for bad in ("http://example.com", "ftp://127.0.0.1", "http://u:p@127.0.0.1:8593",
                "http://127.0.0.1:8593/path", "http://127.0.0.1:8593?x=1", ""):
        with pytest.raises(launcher.LauncherError):
            launcher.validate_loopback_service(bad)
    cmd = launcher.service_command("http://127.0.0.1:8593")
    assert cmd[1:6] == ["-m", "peerforge.cli", "serve", "--headless", "--host"]
    assert cmd[6:] == ["127.0.0.1", "--port", "8593"]
    assert "sudo" not in cmd and "shell" not in cmd


def test_launcher_paths_under_user_state_and_no_signal_or_shell():
    paths = launcher.launcher_paths()
    assert paths["lock"].name == "service.lock"
    assert paths["pid"].name == "service.pid"
    assert paths["log"].name == "service.log"
    source = (ROOT / "peerforge" / "launcher.py").read_text(encoding="utf-8")
    assert "os.kill" not in source and "os.killpg" not in source
    assert "shell=True" not in source
    assert "sudo" not in source.replace("No sudo", "").replace("no sudo", "")
    assert "fcntl.flock" in source
    assert "start_new_session=True" in source


# ── wrappers / desktop entries / build ──────────────────────────────────────


def _desktop(path: Path) -> dict:
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("[") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        rows[key.strip()] = value.strip()
    return rows


def test_canonical_wrappers_equal_and_legacy_wrappers_preserved():
    research = PKG_DIR / "research"
    alias = PKG_DIR / "pf-research"
    assert research.is_file() and alias.is_symlink()
    assert os.readlink(alias) == "research"
    assert alias.read_text(encoding="utf-8") == research.read_text(encoding="utf-8")
    text = research.read_text(encoding="utf-8")
    assert 'PYTHONPATH="/usr/lib/peerforge' in text
    assert "python3 -m peerforge.launcher" in text
    assert "ADVERGE_CONFIG" in text and "config_writes.jsonl" in text

    cli = (PKG_DIR / "peerforge").read_text(encoding="utf-8")
    assert "python3 -m peerforge.cli" in cli and "PYTHONPATH" in cli
    gui = (PKG_DIR / "peerforge-adverge").read_text(encoding="utf-8")
    assert "http://127.0.0.1:8593" in gui
    assert "/usr/lib/peerforge/bin/peerforge-window" in gui
    assert "/usr/bin/peerforge" in gui


def test_desktop_entries_match_gui_tui_contract_and_guide_stays_separate():
    gui = _desktop(PKG_DIR / "peerforge-adverge.desktop")
    assert gui["Name"] == "Research (GUI)"
    assert gui["Exec"] == "research --gui"
    assert gui["Terminal"] == "false"
    assert gui["Icon"] == "/usr/share/icons/hicolor/128x128/apps/peerforge-adverge.png"
    assert gui["Type"] == "Application"

    tui = _desktop(PKG_DIR / "peerforge-adverge-tui.desktop")
    assert tui["Name"] == "Research (TUI)"
    assert tui["Exec"] == "research --tui"
    assert tui["Terminal"] == "true"
    assert tui["Icon"] == "utilities-terminal"
    assert tui["TryExec"] == "research"
    assert tui["Type"] == "Application"

    build = (ROOT / "scripts" / "build_deb.sh").read_text(encoding="utf-8")
    assert "Name=PeerForge Adverge User Guide" in build
    assert 'peerforge-adverge-guide.desktop' in build
    assert build.count("Name=Research (GUI)") <= 1
    assert build.count("Name=Research (TUI)") <= 1
    # Two shipped desktop files plus the separate generated guide entry.
    assert "$PKG.desktop" in build and "$PKG-tui.desktop" in build
    assert 'Exec=research --gui' not in build  # source files carry Exec; build installs them
    postinst = (ROOT / "packaging" / "deb" / "postinst").read_text(encoding="utf-8")
    assert "update-desktop-database" in postinst
    assert "gtk-update-icon-cache" in postinst


def test_build_installs_launchers_both_desktops_and_metadata():
    build = (ROOT / "scripts" / "build_deb.sh").read_text(encoding="utf-8")
    for token in (
        'install -m 0755 "$SRC/packaging/deb/peerforge" "$BUILD$BINDIR/peerforge"',
        'install -m 0755 "$SRC/packaging/deb/$PKG" "$BUILD$BINDIR/$PKG"',
        'install -m 0755 "$SRC/packaging/deb/research" "$BUILD$BINDIR/research"',
        'ln -s research "$BUILD$BINDIR/pf-research"',
        'install -m 0644 "$SRC/packaging/deb/$PKG.desktop" "$BUILD$APPDIR/$PKG.desktop"',
        'install -m 0644 "$SRC/packaging/deb/$PKG-tui.desktop" "$BUILD$APPDIR/$PKG-tui.desktop"',
    ):
        assert token in build, token
    meta = {}
    proc = subprocess.run(["bash", str(ROOT / "scripts" / "build_deb.sh"), "--metadata"],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    for line in proc.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            meta[key.strip()] = value.strip()
    assert meta["binaries"] == "peerforge,peerforge-adverge,research,pf-research,specdeck,specdeck-mcp"
    assert meta["tui_desktop"].endswith("/peerforge-adverge-tui.desktop")
    assert meta["desktop"].endswith("/peerforge-adverge.desktop")
    assert meta["guide_desktop"].endswith("/peerforge-adverge-guide.desktop")


def test_legacy_cli_commands_still_parse():
    from peerforge import cli as peerforge_cli
    parser = peerforge_cli.build_parser()
    choices = set(parser._subparsers._group_actions[0].choices)
    for command in ("serve", "tui", "research", "provider", "doctor"):
        assert command in choices, command
    args = parser.parse_args(["serve", "--headless"])
    assert args.func is peerforge_cli.cmd_serve
    args = parser.parse_args(["tui", "--once", "--fixture", "convergence"])
    assert args.func is peerforge_cli.cmd_tui
