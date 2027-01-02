#!/usr/bin/env python3
# peerforge/launcher.py — TUI-first launcher for PeerForge Adverge Research.
"""Canonical ``research`` / ``pf-research`` launcher (PART 495).

The short canonical entry is TUI-first and owns only process orchestration and
client selection; it is a client of the existing local service, not a second
server or engine. Legacy ``/usr/bin/peerforge`` and ``/usr/bin/peerforge-adverge``
remain available unchanged.

Modes:
  * interactive TTY + no args -> ensure/reuse loopback service, launch TUI
  * --tui                     -> explicit TUI; TUI args pass through
  * --gui                     -> native window when installed, else browser
  * --web                     -> ensure/reuse service, open web console
  * --serve ...               -> delegate to ``peerforge serve`` (args preserved)
  * --once ...                -> plain snapshot via TUI; never auto-starts
  * --doctor                  -> health, paths, auth/loopback, build; no secrets
  * --service URL             -> attach only, never autostart
  * --no-start                -> fail clearly if the service is unavailable
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

PRODUCT_NAME = "PeerForge Adverge Research"
DEFAULT_SERVICE = "http://127.0.0.1:8593"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
HEALTH_PATH = "/api/v3/deployment/status"
IDENTITY_PATH = "/api/v3/identity"
DEFAULT_START_TIMEOUT = 10.0
HEALTH_TIMEOUT = 0.7
POLL_SECONDS = 0.1


class LauncherError(ValueError):
    """A named launcher refusal (loopback, missing browser, bad usage)."""


@dataclass
class ServiceProbe:
    url: str
    reachable: bool
    status: int = 0
    payload: Dict[str, Any] = field(default_factory=dict)
    error: str = ""


@dataclass
class EnsureResult:
    ok: bool
    action: str  # reused | started | unavailable | failed
    url: str
    pid: Optional[int] = None
    log_path: str = ""
    detail: str = ""
    probe: Optional[ServiceProbe] = None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects from the loopback health probe (no remote hop)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="research",
        description="PeerForge Adverge Research launcher (TUI-first).",
        epilog=(
            "TUI pass-through options: --fixture NAME, --width N, --height N, "
            "--destination NAME, --attach-run TASK_ID, --interval SECONDS, "
            "--mock, --no-color, --fullscreen, --attention, --session-dir DIR, "
            "--once, --service URL.\n"
            "Legacy commands /usr/bin/peerforge and /usr/bin/peerforge-adverge "
            "remain available. Canonical alias: pf-research."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--tui", action="store_true",
                      help="explicitly launch the Research TUI (interactive by default)")
    mode.add_argument("--gui", action="store_true",
                      help="launch the existing native/browser GUI (legacy GUI entry)")
    mode.add_argument("--web", action="store_true",
                      help="open the existing web console in the browser")
    mode.add_argument("--serve", action="store_true",
                      help="service/daemon mode: delegate to `peerforge serve` with remaining args")
    mode.add_argument("--doctor", action="store_true",
                      help="print service health, state/config paths, auth/loopback notes and build")
    parser.add_argument("--once", action="store_true",
                        help="deterministic plain snapshot (no curses, no auto-start)")
    parser.add_argument("--service", metavar="URL",
                        help="attach only to this loopback service URL; never autostart")
    parser.add_argument("--no-start", action="store_true",
                        help="fail clearly if the service is unavailable; never autostart")
    parser.add_argument("--version", action="store_true",
                        help="print launcher/product version and exit")
    # TUI pass-through options are accepted here so they cannot be mistaken for
    # positional errors; they are reconstructed for the TUI parser.
    parser.add_argument("--fixture", metavar="NAME", help=argparse.SUPPRESS)
    parser.add_argument("--width", type=int, metavar="N", help=argparse.SUPPRESS)
    parser.add_argument("--height", type=int, metavar="N", help=argparse.SUPPRESS)
    parser.add_argument("--destination", metavar="NAME", help=argparse.SUPPRESS)
    parser.add_argument("--attach-run", metavar="TASK_ID", help=argparse.SUPPRESS)
    parser.add_argument("--interval", type=float, metavar="SECONDS", help=argparse.SUPPRESS)
    parser.add_argument("--mock", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--no-color", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--fullscreen", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--attention", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--session-dir", metavar="DIR", help=argparse.SUPPRESS)
    return parser


# ── paths / build facts ─────────────────────────────────────────────────────


def _app_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _checkout_root() -> Path:
    try:
        from adverge.paths import checkout_root
        return checkout_root()
    except Exception:
        return _app_root()


def build_stamp() -> Dict[str, Any]:
    """Version/commit/dirty for the local tree or installed payload (no secrets)."""
    stamp: Dict[str, Any] = {"version": "unknown", "commit": "unknown",
                             "dirty": None, "source": "unknown"}
    info = _app_root() / "BUILD_INFO.json"
    if info.is_file():
        try:
            data = json.loads(info.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                stamp.update({
                    "version": str(data.get("version") or "unknown"),
                    "commit": str(data.get("commit") or "unknown"),
                    "dirty": data.get("dirty"),
                    "source": str(info),
                })
                return stamp
        except (OSError, ValueError):
            pass
    conf = _app_root() / "native-gui" / "window" / "tauri.conf.json"
    if conf.is_file():
        try:
            data = json.loads(conf.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("version"):
                stamp["version"] = str(data["version"])
                stamp["source"] = str(conf)
        except (OSError, ValueError):
            pass
    if stamp["version"] == "unknown":
        version_file = _app_root() / "adverge" / "retrieval" / "version.py"
        if version_file.is_file():
            try:
                import re as _re
                match = _re.search(r'VERSION\s*=\s*["\']([^"\']+)["\']',
                                   version_file.read_text(encoding="utf-8"))
                if match:
                    stamp["version"] = match.group(1)
                    stamp["source"] = str(version_file)
            except (OSError, ValueError):
                pass
    try:
        proc = subprocess.run(["git", "-C", str(_checkout_root()), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=3)
        if proc.returncode == 0 and proc.stdout.strip():
            stamp["commit"] = proc.stdout.strip()
        status = subprocess.run(["git", "-C", str(_checkout_root()), "status", "--porcelain"],
                                capture_output=True, text=True, timeout=3)
        if status.returncode == 0:
            stamp["dirty"] = bool(status.stdout.strip())
    except Exception:
        pass
    return stamp


def version_line() -> str:
    return "%s %s" % (PRODUCT_NAME, build_stamp().get("version", "unknown"))


def state_root() -> Path:
    try:
        from adverge.paths import state_root as _state_root
        return _state_root()
    except Exception:
        override = os.environ.get("ADVERGE_STATE_DIR", "").strip()
        if override:
            return Path(override).expanduser()
        base = os.environ.get("XDG_STATE_HOME", "").strip()
        root = Path(base).expanduser() if base else Path.home() / ".local" / "state"
        return root / "peerforge" / "adverge-research"


def config_path() -> Path:
    override = os.environ.get("ADVERGE_CONFIG", "").strip()
    if override:
        return Path(override).expanduser()
    try:
        from adverge.config.loader import default_config_path
        return default_config_path()
    except Exception:
        return state_root() / "config.json"


def launcher_runtime_dir() -> Path:
    override = os.environ.get("PEERFORGE_LAUNCHER_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    state = os.environ.get("ADVERGE_STATE_DIR", "").strip()
    if state:
        return Path(state).expanduser() / "launcher"
    return state_root() / "launcher"


def launcher_paths() -> Dict[str, Path]:
    root = launcher_runtime_dir()
    return {"dir": root, "lock": root / "service.lock",
            "pid": root / "service.pid", "log": root / "service.log"}


def service_working_dir() -> Path:
    return state_root()


def service_command(url: str) -> List[str]:
    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or "").lower()
    bind = "::1" if host == "::1" else "127.0.0.1"
    port = parsed.port or 8593
    return [sys.executable, "-m", "peerforge.cli", "serve", "--headless",
            "--host", bind, "--port", str(port)]


def validate_loopback_service(service: str) -> str:
    raw = str(service or "").strip()
    if not raw:
        raise LauncherError("service URL is required")
    parts = urllib.parse.urlsplit(raw)
    if parts.scheme not in ("http", "https"):
        raise LauncherError("service URL must use http or https: %s" % raw)
    if parts.username or parts.password:
        raise LauncherError("service URL must not carry credentials")
    host = (parts.hostname or "").lower()
    if host not in LOOPBACK_HOSTS:
        raise LauncherError(
            "non_loopback_service: launcher accepts loopback services only (%s), got %r"
            % (", ".join(sorted(LOOPBACK_HOSTS)), host or raw))
    if parts.path not in ("", "/"):
        raise LauncherError("service URL must not include a path: %s" % raw)
    if parts.query or parts.fragment:
        raise LauncherError("service URL must not include a query or fragment")
    try:
        port = parts.port
    except ValueError as exc:
        raise LauncherError("service URL has an invalid port: %s" % exc) from exc
    host_text = "[%s]" % host if ":" in host else host
    netloc = host_text if port is None else "%s:%d" % (host_text, port)
    return "%s://%s" % (parts.scheme, netloc)


# ── health / doctor ─────────────────────────────────────────────────────────


def _health_opener():
    return urllib.request.build_opener(_NoRedirect())


def _http_json(url: str, timeout: float = HEALTH_TIMEOUT) -> Tuple[int, Optional[Dict[str, Any]], str]:
    if (urllib.parse.urlsplit(url).hostname or "").lower() not in LOOPBACK_HOSTS:
        return 0, None, "non_loopback_url"
    request = urllib.request.Request(url, method="GET")
    request.add_header("Accept", "application/json")
    try:
        with _health_opener().open(request, timeout=timeout) as response:
            raw = response.read(262144)
            status = int(getattr(response, "status", 200))
        try:
            body = json.loads(raw.decode("utf-8", errors="replace"))
        except (ValueError, TypeError):
            return status, None, "invalid_json"
        if isinstance(body, dict) and isinstance(body.get("payload"), dict):
            return status, body["payload"], ""
        return status, body if isinstance(body, dict) else None, ""
    except urllib.error.HTTPError as exc:
        return int(exc.code), None, "http_%d" % int(exc.code)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        return 0, None, str(reason) or type(exc).__name__


def check_health(url: str, timeout: float = HEALTH_TIMEOUT,
                 probe: Optional[Callable[..., Tuple[int, Optional[Dict[str, Any]], str]]] = None) -> ServiceProbe:
    """GET the existing health route on loopback; never starts anything."""
    try:
        clean = validate_loopback_service(url)
    except LauncherError as exc:
        return ServiceProbe(url=str(url), reachable=False, error=str(exc))
    call = probe or _http_json
    status, payload, error = call(clean + HEALTH_PATH, timeout)
    healthy = (200 <= int(status) < 300 and isinstance(payload, dict)
               and payload.get("healthy") is not False)
    if healthy:
        return ServiceProbe(url=clean, reachable=True, status=status,
                            payload=dict(payload or {}))
    reason = error or (("http_%d" % status) if status else "unreachable")
    return ServiceProbe(url=clean, reachable=False, status=status,
                        payload=dict(payload or {}), error=reason)


def doctor_report(service: str = DEFAULT_SERVICE) -> List[str]:
    """Human-readable health/paths/build report; contains no secret values."""
    stamp = build_stamp()
    paths = launcher_paths()
    probe = check_health(service)
    lines = [
        "%s — launcher doctor" % PRODUCT_NAME,
        "version: %s" % stamp.get("version", "unknown"),
        "build: commit=%s dirty=%s source=%s"
        % (stamp.get("commit", "unknown"), stamp.get("dirty", "unknown"),
           stamp.get("source", "unknown")),
        "service: %s" % service,
    ]
    if probe.reachable:
        payload = probe.payload
        lines.extend([
            "health: reachable (HTTP %s, healthy=%s, version=%s, commit=%s, pid=%s, port=%s)"
            % (probe.status, payload.get("healthy"), payload.get("version"),
               payload.get("commit"), payload.get("pid"), payload.get("port")),
        ])
        ident_status, ident, ident_error = _http_json(probe.url + IDENTITY_PATH)
        if ident_status and ident:
            lines.append("identity: pid=%s port=%s routes=%s uptime_s=%s"
                         % (ident.get("pid"), ident.get("port"), ident.get("routes"),
                            ident.get("uptime_s")))
        else:
            lines.append("identity: unavailable (%s)" % (ident_error or "no answer"))
    else:
        lines.append("health: unreachable (%s)" % (probe.error or "no answer"))
        lines.append("next: start the service with `research --serve` or the packaged service, "
                     "or run `research --doctor` again after startup.")
    lines.extend([
        "state: %s" % state_root(),
        "config: %s" % config_path(),
        "launcher_dir: %s" % paths["dir"],
        "service_lock: %s" % paths["lock"],
        "service_pid: %s" % paths["pid"],
        "service_log: %s" % paths["log"],
        "auth_loopback: loopback-only service; no API key is required for the local research "
        "API; Host/Origin policy rejects non-loopback clients; provider keys are write-only "
        "and are never printed, read by the launcher or placed in argv.",
        "compatibility: legacy /usr/bin/peerforge and /usr/bin/peerforge-adverge remain available.",
        "desktop: Research (GUI) -> research --gui; Research (TUI) -> research --tui.",
    ])
    return lines


# ── lock / spawn / readiness ────────────────────────────────────────────────


def _write_pid(path: Path, pid: int, url: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"pid": int(pid), "url": url, "started_at": time.time()}
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".service-pid-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, sort_keys=True)
            handle.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass


def spawn_user_service(url: str, log_path: Path) -> Any:
    """Start the existing user-owned ``peerforge serve --headless`` entry point.

    No sudo, no shell, loopback bind only, detached session, output bounded to
    the launcher log file under the user state/cache directory.
    """
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_fd = os.open(str(log_path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    env = dict(os.environ)
    app = str(_app_root())
    current = env.get("PYTHONPATH", "")
    if app not in [part for part in current.split(os.pathsep) if part]:
        env["PYTHONPATH"] = app + (os.pathsep + current if current else "")
    try:
        cwd = service_working_dir()
        cwd.mkdir(parents=True, exist_ok=True)
        return subprocess.Popen(
            service_command(url),
            stdin=subprocess.DEVNULL,
            stdout=log_fd,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            close_fds=True,
            cwd=str(cwd),
            env=env,
            shell=False,
        )
    finally:
        os.close(log_fd)


@contextmanager
def _try_lock(lock_path: Path):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
    handle = os.fdopen(fd, "a+", encoding="utf-8")
    acquired = False
    try:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            acquired = True
        except BlockingIOError:
            acquired = False
        yield acquired, handle
    finally:
        try:
            if acquired:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


def ensure_service(url: str = DEFAULT_SERVICE, *,
                   can_start: bool = True,
                   no_start: bool = False,
                   timeout: Optional[float] = None,
                   health: Optional[Callable[[str], ServiceProbe]] = None,
                   spawn: Optional[Callable[[str, Path], Any]] = None,
                   clock: Callable[[], float] = time.monotonic,
                   sleep: Callable[[float], None] = time.sleep,
                   runtime_dir: Optional[Path] = None) -> EnsureResult:
    """Reuse an existing loopback service or autostart the user-owned one."""
    try:
        clean = validate_loopback_service(url)
    except LauncherError as exc:
        return EnsureResult(False, "unavailable", str(url), detail=str(exc))
    health_fn = health or check_health
    paths = launcher_paths()
    if runtime_dir is not None:
        root = Path(runtime_dir)
        paths = {"dir": root, "lock": root / "service.lock",
                 "pid": root / "service.pid", "log": root / "service.log"}
    probe = health_fn(clean)
    if probe.reachable:
        return EnsureResult(True, "reused", clean, detail="service already reachable",
                            probe=probe)
    if no_start or not can_start:
        why = ("--no-start" if no_start else "--service")
        detail = ("service_unavailable: no loopback service is listening at %s (%s); "
                  "%s never auto-starts a service. Run `research --doctor` for details."
                  % (clean, probe.error or "unreachable", why))
        return EnsureResult(False, "unavailable", clean, detail=detail, probe=probe)

    wait = DEFAULT_START_TIMEOUT if timeout is None else max(0.0, float(timeout))
    deadline = clock() + wait
    with _try_lock(paths["lock"]) as (acquired, lock_handle):
        if not acquired:
            # Another launcher owns startup; wait for the service it is starting.
            while clock() < deadline:
                sleep(POLL_SECONDS)
                probe = health_fn(clean)
                if probe.reachable:
                    return EnsureResult(True, "reused", clean,
                                        detail="service became reachable while another "
                                               "launcher was starting it", probe=probe)
            detail = ("service_start_in_progress: another launcher holds %s and the service "
                      "did not answer within %.1fs. Run `research --doctor` for details."
                      % (paths["lock"], wait))
            return EnsureResult(False, "failed", clean, detail=detail, probe=probe)
        # Double-check under the lock so two launchers cannot both spawn.
        probe = health_fn(clean)
        if probe.reachable:
            return EnsureResult(True, "reused", clean, detail="service already reachable",
                                probe=probe)
        spawn_fn = spawn or spawn_user_service
        try:
            proc = spawn_fn(clean, paths["log"])
        except Exception as exc:  # noqa: BLE001 - named startup failure
            detail = ("service_start_failed: could not start `peerforge serve --headless`: "
                      "%s; log=%s. Run `research --doctor` for details."
                      % (exc, paths["log"]))
            return EnsureResult(False, "failed", clean, log_path=str(paths["log"]),
                                detail=detail, probe=probe)
        pid = int(getattr(proc, "pid", 0) or 0)
        if pid:
            try:
                _write_pid(paths["pid"], pid, clean)
            except OSError:
                pass
        poll = getattr(proc, "poll", None)
        while clock() < deadline:
            probe = health_fn(clean)
            if probe.reachable:
                return EnsureResult(True, "started", clean, pid=pid or None,
                                    log_path=str(paths["log"]),
                                    detail="service started and healthy", probe=probe)
            if callable(poll):
                try:
                    code = poll()
                except Exception:
                    code = None
                if code is not None:
                    detail = ("service_start_failed: `peerforge serve --headless` exited "
                              "with code %s; log=%s. Run `research --doctor` for details."
                              % (code, paths["log"]))
                    return EnsureResult(False, "failed", clean, pid=pid or None,
                                        log_path=str(paths["log"]), detail=detail,
                                        probe=probe)
            sleep(POLL_SECONDS)
        detail = ("service_start_failed: the loopback service did not become ready within "
                  "%.1fs (log=%s). The launcher did not kill any process. Run "
                  "`research --doctor` for details." % (wait, paths["log"]))
        return EnsureResult(False, "failed", clean, pid=pid or None,
                            log_path=str(paths["log"]), detail=detail, probe=probe)


# ── client launch helpers ───────────────────────────────────────────────────


def is_interactive_tty() -> bool:
    try:
        return bool(sys.stdin.isatty() and sys.stdout.isatty())
    except Exception:
        return False


def run_tui(argv: Sequence[str]) -> int:
    from adverge_tui.__main__ import main as tui_main
    return int(tui_main(list(argv)))


def run_serve(argv: Sequence[str]) -> int:
    from peerforge.cli import main as cli_main
    return int(cli_main(["serve", *list(argv)]))


def run_adversarial(argv: Sequence[str]) -> int:
    from adverge.adversarial.cli import main as adversarial_main
    return int(adversarial_main(list(argv)))


def run_specdeck(argv: Sequence[str]) -> int:
    from adverge.specdeck import main as specdeck_main
    return int(specdeck_main(list(argv)))


def open_web(url: str, *, which: Optional[Callable[[str], Optional[str]]] = None,
             popen: Optional[Callable[..., Any]] = None) -> Tuple[bool, str]:
    """Open the web console with xdg-open; return (ok, message)."""
    finder = which or shutil.which
    command = os.environ.get("PEERFORGE_BROWSER", "").strip() or finder("xdg-open")
    if not command:
        return False, ("browser_unavailable: no browser opener found (xdg-open missing); "
                       "open %s in a browser manually." % url)
    runner = popen or subprocess.Popen
    try:
        runner([command, url], stdin=subprocess.DEVNULL,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
               start_new_session=True)
    except Exception as exc:  # noqa: BLE001 - named browser failure
        return False, "browser_unavailable: could not run %s: %s" % (command, exc)
    return True, "opened web console at %s with %s" % (url, command)


def find_window_binary(which: Optional[Callable[[str], Optional[str]]] = None) -> Optional[Path]:
    override = os.environ.get("PEERFORGE_WINDOW", "").strip()
    candidates: List[Path] = []
    if override:
        candidates.append(Path(override).expanduser())
    candidates.extend([
        _app_root() / "bin" / "peerforge-window",
        Path("/usr/lib/peerforge/bin/peerforge-window"),
    ])
    for candidate in candidates:
        if candidate.is_file() and os.access(str(candidate), os.X_OK):
            return candidate
    return None


def launch_gui(url: str, *,
               window: Optional[Path] = None,
               which: Optional[Callable[[str], Optional[str]]] = None,
               popen: Optional[Callable[..., Any]] = None) -> Tuple[bool, str]:
    """Existing GUI behavior: native window when installed, else browser."""
    binary = window if window is not None else find_window_binary(which)
    if binary is not None and Path(binary).is_file() and os.access(str(binary), os.X_OK):
        runner = popen or subprocess.Popen
        child_env = dict(os.environ)
        # WebKitGTK's DMA-BUF renderer aborts with EGL_NOT_INITIALIZED when the
        # user cannot open the GPU render node; use the shared-memory fallback
        # unless the operator explicitly opts back in.
        child_env.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")
        try:
            runner([str(binary)], stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   start_new_session=True, env=child_env)
        except Exception as exc:  # noqa: BLE001 - fall back to the browser
            ok, message = open_web(url, which=which, popen=popen)
            return ok, "native window failed (%s); %s" % (exc, message)
        return True, "opened native window %s" % binary
    return open_web(url, which=which, popen=popen)


def launch_web(url: str, *, which: Optional[Callable[[str], Optional[str]]] = None,
               popen: Optional[Callable[..., Any]] = None) -> Tuple[bool, str]:
    return open_web(url, which=which, popen=popen)


# ── TUI argv reconstruction / usage ─────────────────────────────────────────


def _tui_argv(args: argparse.Namespace, service: Optional[str],
              unknown: Sequence[str]) -> List[str]:
    out: List[str] = []
    if args.once or "--once" in unknown:
        out.append("--once")
    selected_service = service or getattr(args, "service", None)
    if selected_service:
        out.extend(["--service", selected_service])
    if args.fixture is not None:
        out.extend(["--fixture", str(args.fixture)])
    if args.width is not None:
        out.extend(["--width", str(args.width)])
    if args.height is not None:
        out.extend(["--height", str(args.height)])
    if args.destination is not None:
        out.extend(["--destination", str(args.destination)])
    if args.attach_run is not None:
        out.extend(["--attach-run", str(args.attach_run)])
    if args.interval is not None:
        out.extend(["--interval", str(args.interval)])
    if args.mock:
        out.append("--mock")
    if args.no_color:
        out.append("--no-color")
    if args.fullscreen:
        out.append("--fullscreen")
    if args.attention:
        out.append("--attention")
    if args.session_dir is not None:
        out.extend(["--session-dir", str(args.session_dir)])
    rest = list(unknown)
    if rest and rest[0] == "--":
        rest = rest[1:]
    out.extend(rest)
    return out


def _usage(parser: argparse.ArgumentParser, message: str) -> int:
    print(parser.format_usage().rstrip(), file=sys.stderr)
    print("research: error: %s" % message, file=sys.stderr)
    return 2


def main(argv: Optional[Sequence[str]] = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] == "adversarial":
        return run_adversarial(raw[1:])
    if raw and raw[0] == "specdeck":
        return run_specdeck(raw[1:])
    if raw and raw[0] == "strategy":
        from peerforge.cli import main as cli_main
        return int(cli_main(raw))
    parser = build_parser()
    try:
        args, unknown = parser.parse_known_args(raw)
    except SystemExit as exc:  # --help (0) or parser error (2)
        return int(exc.code or 0)
    if args.version:
        print(version_line())
        return 0
    if args.serve:
        conflicts = [name for name, flag in (("--tui", args.tui), ("--gui", args.gui),
                                             ("--web", args.web), ("--doctor", args.doctor),
                                             ("--once", args.once), ("--service", bool(args.service)),
                                             ("--no-start", args.no_start)) if flag]
        if conflicts:
            return _usage(parser, "--serve cannot be combined with %s" % ", ".join(conflicts))
        rest = list(unknown)
        if rest and rest[0] == "--":
            rest = rest[1:]
        return run_serve(rest)
    if args.doctor:
        service = args.service or DEFAULT_SERVICE
        try:
            service = validate_loopback_service(service)
        except LauncherError as exc:
            print("research: %s" % exc, file=sys.stderr)
            return 2
        for line in doctor_report(service):
            print(line)
        return 0

    service = args.service or DEFAULT_SERVICE
    try:
        service = validate_loopback_service(service)
    except LauncherError as exc:
        print("research: %s" % exc, file=sys.stderr)
        return 2

    # TUI snapshot mode: deterministic, no curses, never auto-starts a service.
    if args.once:
        if args.web or args.gui:
            return _usage(parser, "--once cannot be combined with --web/--gui")
        if args.fixture:
            chosen = service if args.service else None
            return run_tui(_tui_argv(args, chosen, unknown))
        if args.no_start:
            result = ensure_service(service, can_start=False, no_start=True,
                                    timeout=0.2)
            if not result.ok:
                print("research: %s" % result.detail, file=sys.stderr)
                return 1
            return run_tui(_tui_argv(args, result.url, unknown))
        if args.service:
            # Attach only; the TUI renders disconnected state if it is absent.
            return run_tui(_tui_argv(args, service, unknown))
        probe = check_health(service, timeout=0.3)
        chosen = service if probe.reachable else None
        return run_tui(_tui_argv(args, chosen, unknown))

    # Web mode.
    if args.web:
        result = ensure_service(service, can_start=args.service is None,
                                no_start=args.no_start)
        if not result.ok:
            print("research: %s" % result.detail, file=sys.stderr)
            return 1
        ok, message = launch_web(result.url)
        if not ok:
            print("research: %s" % message, file=sys.stderr)
            return 1
        print("research: %s" % message)
        return 0

    # GUI mode (existing native/browser GUI).
    if args.gui:
        result = ensure_service(service, can_start=args.service is None,
                                no_start=args.no_start)
        if not result.ok:
            print("research: %s" % result.detail, file=sys.stderr)
            return 1
        ok, message = launch_gui(result.url)
        if not ok:
            print("research: %s" % message, file=sys.stderr)
            return 1
        print("research: %s" % message)
        return 0

    # Default / explicit TUI.
    if not args.tui and not raw:
        if not is_interactive_tty():
            return _usage(parser, "no arguments and stdin/stdout is not a TTY; "
                                  "use --once for a plain snapshot or --help for usage")
    if not is_interactive_tty() and not args.tui:
        return _usage(parser, "interactive TUI requires a TTY; use --once for a plain snapshot")
    if args.mock or args.fixture:
        chosen = service if args.service else None
        return run_tui(_tui_argv(args, chosen, unknown))
    if not is_interactive_tty():
        # Explicit --tui without a TTY: let the TUI report its own non-TTY rule
        # without starting a service for a launch that cannot open curses.
        return run_tui(_tui_argv(args, service if args.service else None, unknown))
    result = ensure_service(service, can_start=args.service is None,
                            no_start=args.no_start)
    if not result.ok:
        print("research: %s" % result.detail, file=sys.stderr)
        return 1
    return run_tui(_tui_argv(args, result.url, unknown))


if __name__ == "__main__":
    raise SystemExit(main())
