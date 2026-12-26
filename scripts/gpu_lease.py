#!/usr/bin/env python3
"""The cross-process GPU lease shared by all five PeerForge applications.

PART 389 named the gap: Strata exclusivity and the 4K local ceiling were policy
and configuration, not an OS lock, so two applications could call Strata at the
same time. This module is the lock.

Two modes, one file:

* ``heavy``  — an exclusive ``flock``. Strata takes this mode. While a heavy
  lease is held no local call in any process can start.
* ``local``  — a shared ``flock``. Ollama, llama.cpp and vLLM take this mode.
  Several local calls may run concurrently; a heavy caller waits for all of
  them and then excludes new ones.

``flock`` is released by the kernel when the process exits, so a crashed app
does not strand the GPU. The file is a lock inode, not a state database; it
carries no pid and needs no stale-timeout heuristic. A platform without
``fcntl`` falls back to an atomic directory lock with a pid file and a bounded
stale age.

    python3 scripts/gpu_lease.py status
    python3 scripts/gpu_lease.py run --mode heavy -- <command> [args...]

The CLI is for an operator or a test; the Python API is what the apps call.
"""
from __future__ import annotations

import argparse
import errno
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence
from urllib.parse import urlsplit

DEFAULT_PATH = Path("~/.config/peerforge/gpu-lease.lock")
HOSTS_DEFAULT = Path("~/.config/peerforge/gpu-hosts.json")
ENV = "PEERFORGE_GPU_LEASE"
#: The environment path override is ignored unless this trusted switch is set.
#: Applications never set it; tests and an operator who runs five installs under
#: one account may. Without the switch the lock path is the same for every
#: process, so an inherited environment cannot silently split the lock.
ALLOW_ENV = "PEERFORGE_GPU_LEASE_ALLOW_ENV"
HOSTS_ENV = "PEERFORGE_GPU_HOSTS"
BACKEND_ENV = "PEERFORGE_GPU_LEASE_BACKEND"
LOCAL_HOSTS_ENV = "PEERFORGE_GPU_LEASE_LOCAL_HOSTS"
HEAVY_HOSTS_ENV = "PEERFORGE_GPU_LEASE_HEAVY_HOSTS"
HEAVY = "heavy"
LOCAL = "local"
MODES = (HEAVY, LOCAL)
LOCAL_PORTS = {11434, 8000, 8081}
#: The two tuned engines hold the whole 8 GiB card (local-llm briefs):
#: Strata on 8080 and Magnitude on 10100. 47831 is the retired Strata port,
#: kept classified so an old config cannot take a shared lease by mistake.
HEAVY_PORTS = {47831, 8080, 10100}
#: Loopback names only. A remote host that happens to listen on 11434, 8000 or
#: 8080 is not this machine's GPU; treating it as local used to queue unrelated
#: cloud calls behind the lock. An operator who does run a GPU on a LAN host
#: names it in ``PEERFORGE_GPU_LEASE_LOCAL_HOSTS``.
LOOPBACK_HOSTS = frozenset({
    "localhost", "127.0.0.1", "::1", "0:0:0:0:0:0:0:1",
    "host.docker.internal",
})
#: A single-label service name is a container-network alias for this host. A
#: dotted name such as ``strata.example.com`` is remote and takes no lease.
HEAVY_HOSTS = frozenset({"strata"})
#: A local endpoint embedded in a harness command or environment value. A row
#: can hide its endpoint from `api_base`; the command and env are scanned too.
URL_IN_TEXT = re.compile(
    r"(?:https?://[^\s\"'`]+|"
    r"(?:localhost|127\.0\.0\.1|\[::1\]|strata|host\.docker\.internal)"
    r":\d{2,5})", re.IGNORECASE)
POLL_S = 0.05
DEFAULT_TIMEOUT_S = 120.0
STALE_S = 3600.0
TIMEOUT_EXIT = 124


class LeaseTimeout(TimeoutError):
    """The lease was not granted before the deadline."""


class LeaseError(RuntimeError):
    """The lock file could not be used."""


def _truthy(value: Any) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def lease_path() -> Path:
    override = os.environ.get(ENV, "").strip()
    if override and _truthy(os.environ.get(ALLOW_ENV)):
        return Path(override).expanduser()
    return DEFAULT_PATH.expanduser()


def hosts_path() -> Path:
    override = os.environ.get(HOSTS_ENV, "").strip()
    return Path(override).expanduser() if override else HOSTS_DEFAULT.expanduser()


def load_hosts(path: Optional[Path] = None) -> Dict[str, str]:
    """The discovered host allowlist: ``{host: local|heavy}``.

    Written by ``gpu_lease.py discover --write``; read by ``classify_url``. A
    missing or unreadable file is an empty map, never an error: a run must not
    fail because a discovery cache is absent.
    """
    target = Path(path) if path else hosts_path()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(payload, Mapping):
        return {}
    hosts = payload.get("hosts")
    if isinstance(hosts, Mapping):
        out = {}
        for host, mode in hosts.items():
            name = str(host).strip().strip("[]").rstrip(".").lower()
            value = str(mode).strip().lower()
            if name and value in MODES:
                out[name] = value
        return out
    out = {}
    for mode in MODES:
        values = payload.get(mode)
        if isinstance(values, list):
            for host in values:
                name = str(host).strip().strip("[]").rstrip(".").lower()
                if name:
                    out[name] = mode
    return out


def _write_hosts(hosts: Mapping[str, str], path: Optional[Path] = None) -> Path:
    target = Path(path) if path else hosts_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    body = {"schema_version": 1,
            "hosts": {name: hosts[name] for name in sorted(hosts)}}
    target.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
    return target


def _probe_endpoint(url: str, timeout: float) -> bool:
    """True when an OpenAI-compatible model list answers at ``url``."""
    import urllib.error
    import urllib.request

    base = str(url or "").strip().rstrip("/")
    if not base:
        return False
    probe = base + ("/models" if base.endswith("/v1") else "/v1/models")
    try:
        request = urllib.request.Request(probe, method="GET")
        with urllib.request.urlopen(request, timeout=max(0.05, timeout)) as response:
            body = response.read(65536)
            try:
                json.loads(body.decode("utf-8") or "{}")
                return True
            except ValueError:
                return False
    except (urllib.error.URLError, OSError, ValueError):
        return False


def _urls_from_records(path: Path) -> List[str]:
    """Every endpoint-looking value under a provider-records JSON/YAML file."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return []
    try:
        document = json.loads(text)
    except ValueError:
        try:
            import yaml  # type: ignore

            document = yaml.safe_load(text)
        except Exception:  # noqa: BLE001 - an unreadable records file has no URLs
            return []
    found: List[str] = []
    keys = {"base_url", "baseurl", "api_base", "host", "url", "endpoint"}

    def walk(node: Any) -> None:
        if isinstance(node, Mapping):
            for key, value in node.items():
                if str(key).strip().lower() in keys and isinstance(value, str):
                    value = value.strip()
                    if value.startswith(("http://", "https://")):
                        found.append(value)
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(document)
    return found


def discover(urls: Any, timeout: float = 1.0, *, cidr: str = "",
             ports: Optional[Sequence[int]] = None,
             max_hosts: int = 1024) -> List[Dict[str, Any]]:
    """Probe named endpoints and propose the host allowlist entries for them.

    A URL that answers an OpenAI-compatible model list (or Strata's model list)
    is a candidate. The mode follows the endpoint's declared port: 8080
    (Strata) and 10100 (Magnitude) are heavy, everything else is local. A
    probe that fails proposes nothing.

    ``cidr`` is an opt-in bounded scan: at most ``max_hosts`` addresses and the
    four known ports, with a short connect timeout. It never scans a range the
    operator did not name.
    """
    import ipaddress
    from concurrent.futures import ThreadPoolExecutor

    targets = [str(item or "").strip() for item in (urls or [])]
    targets = [item for item in targets if item]
    truncated = False
    if cidr:
        network = ipaddress.ip_network(cidr, strict=False)
        scan_ports = list(ports or sorted(LOCAL_PORTS | HEAVY_PORTS))
        hosts = list(network.hosts())
        if len(hosts) > max_hosts:
            hosts = hosts[:max_hosts]
            truncated = True
        for host in hosts:
            for port in scan_ports:
                targets.append("http://%s:%d/v1" % (host, port))
    seen_targets = set()
    unique_targets = []
    for target in targets:
        key = target.rstrip("/")
        if key and key not in seen_targets:
            seen_targets.add(key)
            unique_targets.append(target)

    def probe(target: str) -> Optional[Dict[str, Any]]:
        if not _probe_endpoint(target, timeout):
            return None
        base = target.rstrip("/")
        try:
            parts = urlsplit(base if "://" in base else "http://" + base)
            host = _hostname(parts)
            port = parts.port
        except ValueError:
            return None
        if not host:
            return None
        return {"host": host,
                "mode": HEAVY if port in HEAVY_PORTS else LOCAL,
                "url": target}

    proposals: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=32) as pool:
        for result in pool.map(probe, unique_targets):
            if result:
                proposals.append(result)
    seen = set()
    out = []
    for row in proposals:
        if row["host"] in seen:
            continue
        seen.add(row["host"])
        out.append(row)
    if truncated:
        out.append({"truncated": True, "max_hosts": max_hosts})
    return out


def _host_list(name: str) -> frozenset[str]:
    """A comma-separated host allowlist from the environment, normalised."""
    raw = os.environ.get(name, "")
    return frozenset(
        item.strip().strip("[]").rstrip(".").lower()
        for item in raw.split(",")
        if item.strip())


def _hostname(parts: Any) -> str:
    host = (parts.hostname or "").strip("[]").rstrip(".").lower()
    return host


def classify_url(url: str) -> Optional[str]:
    """``heavy`` for a Strata endpoint, ``local`` for a loopback small model.

    Only a loopback (or an explicitly named) host can touch this machine's GPU.
    A remote host on port 11434/8000/8080 is a cloud or LAN service and returns
    ``None``: it must not queue behind a local lease, and it must not exclude a
    real local call. A dotted name containing ``strata`` is not a Strata
    endpoint either; only the local service name and a loopback heavy port are.

    An operator who runs a GPU on a named LAN host sets
    ``PEERFORGE_GPU_LEASE_LOCAL_HOSTS`` (comma-separated). An operator who runs
    Strata on a named host sets ``PEERFORGE_GPU_LEASE_HEAVY_HOSTS``. An explicit
    allowlist entry is authoritative for every port.
    """
    text = str(url or "").strip()
    if not text:
        return None
    try:
        parts = urlsplit(text if "://" in text else "http://" + text)
    except ValueError:
        return None
    host = _hostname(parts)
    if not host:
        return None
    try:
        port = parts.port
    except ValueError:
        return None
    if host in _host_list(HEAVY_HOSTS_ENV):
        return HEAVY
    if host in _host_list(LOCAL_HOSTS_ENV):
        return LOCAL
    stored = load_hosts()
    if host in stored:
        return stored[host]
    if host in HEAVY_HOSTS:
        return HEAVY
    if host in LOOPBACK_HOSTS:
        if port in HEAVY_PORTS:
            return HEAVY
        if port in LOCAL_PORTS or port is None:
            return LOCAL
    return None


class _Flock:
    def __init__(self, path: Path, mode: str):
        self.path = path
        self.mode = mode
        self.fd: Optional[int] = None

    def acquire(self, timeout: float) -> None:
        import fcntl

        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT, 0o600)
        operation = fcntl.LOCK_EX if self.mode == HEAVY else fcntl.LOCK_SH
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            try:
                fcntl.flock(self.fd, operation | fcntl.LOCK_NB)
                return
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN):
                    self._close()
                    raise LeaseError("flock failed: %s" % exc) from exc
                if time.monotonic() >= deadline:
                    self._close()
                    raise LeaseTimeout(
                        "%s lease not granted within %.1fs" % (self.mode, timeout))
                time.sleep(POLL_S)

    def release(self) -> None:
        if self.fd is None:
            return
        try:
            import fcntl
            fcntl.flock(self.fd, fcntl.LOCK_UN)
        except (OSError, ImportError):
            pass
        self._close()

    def _close(self) -> None:
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None


class _DirectoryLock:
    """Portable reader/writer lock for a platform without ``fcntl``.

    A single exclusive directory cannot express "several local callers share,
    a heavy caller excludes all". This fallback is a readers/writer lock:

    * ``readers/<token>`` exists while a local caller runs;
    * ``writer`` exists while a heavy caller runs;
    * ``gate`` is a short-lived mutex around the decision, so a reader cannot
      register while a writer is being chosen and vice versa.

    A crashed holder leaves one file; it is reaped after ``STALE_S``. The gate
    is reaped after ``GATE_STALE_S`` because it is held for microseconds.
    """

    GATE_STALE_S = 30.0

    def __init__(self, path: Path, mode: str):
        self.base = path.with_name(path.name + ".rw")
        self.readers = self.base / "readers"
        self.writer = self.base / "writer"
        self.gate = path.with_name(path.name + ".gate")
        self.mode = mode
        self.timeout = DEFAULT_TIMEOUT_S
        self.token = "%d-%d" % (os.getpid(), time.monotonic_ns())
        self.reader_path = self.readers / self.token
        self.held = False

    def _enter_gate(self, deadline: float) -> None:
        self.gate.parent.mkdir(parents=True, exist_ok=True)
        while True:
            try:
                self.gate.mkdir()
                return
            except FileExistsError:
                self._reap(self.gate, self.GATE_STALE_S, directory=True)
                if time.monotonic() >= deadline:
                    raise LeaseTimeout(
                        "lease gate not granted within %.1fs" % self.timeout)
                time.sleep(POLL_S)

    def _leave_gate(self) -> None:
        shutil.rmtree(self.gate, ignore_errors=True)

    @staticmethod
    def _read_pid(path: Path) -> int:
        try:
            raw = path.read_text(encoding="utf-8").strip()
        except OSError:
            return 0
        head = raw.split("-", 1)[0].strip()
        try:
            return int(head)
        except ValueError:
            return 0

    @staticmethod
    def _pid_alive(pid: int) -> bool:
        if pid <= 0:
            return False
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return True

    @classmethod
    def _reap(cls, path: Path, stale_s: float, directory: bool = False) -> None:
        try:
            age = time.time() - path.stat().st_mtime
        except OSError:
            return
        if not directory:
            pid = cls._read_pid(path)
            if pid and not cls._pid_alive(pid):
                try:
                    path.unlink()
                except OSError:
                    pass
                return
        if age <= stale_s:
            return
        if directory:
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                path.unlink()
            except OSError:
                pass

    def _reap_all(self) -> None:
        self._reap(self.writer, STALE_S)
        try:
            entries = list(self.readers.iterdir())
        except OSError:
            entries = []
        for entry in entries:
            self._reap(entry, STALE_S)

    def acquire(self, timeout: float) -> None:
        self.timeout = float(timeout)
        try:
            self.readers.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        deadline = time.monotonic() + max(0.0, self.timeout)
        while True:
            self._enter_gate(deadline)
            acquired = False
            try:
                self._reap_all()
                if self.mode == HEAVY:
                    busy = self.writer.exists() or any(self.readers.iterdir())
                    if not busy:
                        self.writer.write_text(str(os.getpid()))
                        acquired = True
                elif not self.writer.exists():
                    self.reader_path.write_text(str(os.getpid()))
                    acquired = True
            finally:
                self._leave_gate()
            if acquired:
                self.held = True
                return
            if time.monotonic() >= deadline:
                raise LeaseTimeout(
                    "%s lease not granted within %.1fs"
                    % (self.mode, self.timeout))
            time.sleep(POLL_S)

    def release(self) -> None:
        if not self.held:
            return
        try:
            if self.mode == HEAVY:
                self.writer.unlink(missing_ok=True)
            else:
                self.reader_path.unlink(missing_ok=True)
        except OSError:
            pass
        self.held = False


class Lease:
    def __init__(self, mode: str, timeout: float, path: Optional[Path] = None):
        if mode not in MODES:
            raise ValueError("mode must be one of %s" % (", ".join(MODES),))
        self.mode = mode
        self.timeout = float(timeout)
        self.path = Path(path) if path else lease_path()
        forced = os.environ.get(BACKEND_ENV, "").strip().lower() == "directory"
        have_fcntl = False
        if not forced:
            try:
                import fcntl  # noqa: F401
                have_fcntl = True
            except ImportError:
                have_fcntl = False
        if have_fcntl:
            self.backend = "flock"
            self._impl: Any = _Flock(self.path, mode)
        else:
            self.backend = "directory"
            self._impl = _DirectoryLock(self.path, mode)
        self.acquired_at: Optional[float] = None

    def acquire(self) -> "Lease":
        self._impl.acquire(self.timeout)
        self.acquired_at = time.time()
        return self

    def release(self) -> None:
        self._impl.release()
        self.acquired_at = None

    def __enter__(self) -> "Lease":
        # ``acquire()`` returns an already-held Lease; entering that object must
        # not open a second descriptor and deadlock against itself.
        return self if self.acquired_at is not None else self.acquire()

    def __exit__(self, *exc: Any) -> bool:
        self.release()
        return False


def acquire(mode: str, timeout: float = DEFAULT_TIMEOUT_S,
            path: Optional[Path] = None) -> Lease:
    return Lease(mode, timeout, path).acquire()


def for_url(url: str, timeout: float = DEFAULT_TIMEOUT_S,
            path: Optional[Path] = None):
    """A null context for a cloud URL, a lease context for a local one."""
    mode = classify_url(url)
    if mode is None:
        import contextlib
        return contextlib.nullcontext()
    return Lease(mode, timeout, path)


def wrap_argv(argv: Any, mode: str, timeout: float = DEFAULT_TIMEOUT_S,
              path: Optional[Path] = None) -> list[str]:
    """An argv that acquires ``mode`` before it starts ``argv``.

    A CLI harness is a child process; the parent cannot hold a lock *inside* the
    child's socket. This wrapper makes the child queue before it is exec'd: the
    small ``run`` subcommand acquires the same file, holds it for the child's
    whole lifetime, and exits with the child's code (or 124 when the lease was
    not granted). The child does not need to know this module exists.

    The command is never interpolated into a shell string: every element stays a
    separate argv entry, so a prompt or path with spaces is not re-split.
    """
    if mode not in MODES:
        raise ValueError("mode must be one of %s" % (", ".join(MODES),))
    command = [str(part) for part in (argv or [])]
    if not command:
        raise ValueError("wrap_argv needs a non-empty command")
    # An embedded interpreter can report an empty executable; the wrapper still
    # needs a Python that can run this file.
    python = sys.executable or shutil.which("python3") or "python3"
    lease_path_arg = ["--path", str(Path(path).expanduser())] if path else []
    return [
        python,
        str(Path(__file__).resolve()),
        "run",
        "--mode", mode,
        "--timeout", "%.1f" % max(0.0, float(timeout)),
        *lease_path_arg,
        "--",
        *command,
    ]


def _agent_urls(agent: Any) -> List[str]:
    """Every endpoint-looking string in a row's command, exec and env."""
    texts: List[str] = []
    if hasattr(agent, "get"):
        command = agent.get("command")
        execs = agent.get("exec")
        env = agent.get("env") or {}
    else:
        command = getattr(agent, "command", "")
        execs = getattr(agent, "exec", None)
        env = getattr(agent, "env", {}) or {}
    if command:
        texts.append(str(command))
    if isinstance(execs, (list, tuple)):
        texts.append(" ".join(str(part) for part in execs))
    elif execs:
        texts.append(str(execs))
    if isinstance(env, Mapping):
        texts.extend(str(value) for value in env.values())
    found: List[str] = []
    for text in texts:
        found.extend(match.group(0).rstrip(".,;")
                     for match in URL_IN_TEXT.finditer(text))
    return found


def lease_mode_for(agent: Any, base_url: str = "") -> str:
    """The lease a harness must take: explicit first, then its base URL.

    PART 393 closes the "undeclared local harness" gap. A row that names a local
    endpoint in ``api_base`` (or ``base_url``/``host``) is leased even when it
    does not repeat the declaration. An explicit ``gpu_lease`` always wins; an
    unknown explicit value is a configuration error, never "no lease".
    """
    if hasattr(agent, "get"):
        raw = agent.get("gpu_lease")
    else:
        raw = getattr(agent, "gpu_lease", "")
    explicit = str(raw or "").strip().lower()
    if explicit:
        if explicit not in MODES:
            raise ValueError(
                "gpu_lease must be 'local' or 'heavy' (got %r)" % (explicit,))
        return explicit
    candidates = []
    if base_url:
        candidates.append(base_url)
    for key in ("api_base", "base_url", "host", "url"):
        value = (agent.get(key) if hasattr(agent, "get")
                 else getattr(agent, key, ""))
        if value:
            candidates.append(str(value))
    modes = {classify_url(value) for value in candidates}
    modes.update(classify_url(value) for value in _agent_urls(agent))
    if HEAVY in modes:
        return HEAVY
    if LOCAL in modes:
        return LOCAL
    return ""


def wrap_for_agent(agent: Any, argv: Any, timeout: float = DEFAULT_TIMEOUT_S
                   ) -> tuple[list[str], str]:
    """Wrap ``argv`` when the harness reaches a local GPU.

    The mode is ``gpu_lease`` when declared, otherwise derived from the row's
    base URL. A cloud row leaves the argv untouched and returns an empty mode.
    """
    command = [str(part) for part in (argv or [])]
    mode = lease_mode_for(agent)
    if not mode:
        return command, ""
    return wrap_argv(command, mode, timeout=timeout), mode


def describe(path: Optional[Path] = None) -> Dict[str, Any]:
    target = Path(path) if path else lease_path()
    info: Dict[str, Any] = {
        "path": str(target),
        "exists": target.exists(),
        "heavy_ports": sorted(HEAVY_PORTS),
        "local_ports": sorted(LOCAL_PORTS),
        "loopback_hosts": sorted(LOOPBACK_HOSTS),
        "heavy_hosts": sorted(HEAVY_HOSTS),
        "extra_local_hosts": sorted(_host_list(LOCAL_HOSTS_ENV)),
        "extra_heavy_hosts": sorted(_host_list(HEAVY_HOSTS_ENV)),
        "hosts_path": str(hosts_path()),
        "discovered_hosts": load_hosts(),
        "env_override_ignored": bool(
            os.environ.get(ENV, "").strip()
            and not _truthy(os.environ.get(ALLOW_ENV))),
        "backend": "directory" if (
            os.environ.get(BACKEND_ENV, "").strip().lower() == "directory"
        ) else "flock",
    }
    try:
        import fcntl  # noqa: F401
    except ImportError:
        info["backend"] = "directory"
    info["shared"] = info["backend"] == "flock"
    return info


def status(path: Optional[Path] = None) -> Dict[str, Any]:
    info = describe(path)
    probe = Lease(LOCAL, 0.0, path or lease_path())
    try:
        probe.acquire()
        info["held"] = False
        info["available"] = True
    except LeaseTimeout:
        info["held"] = True
        info["available"] = False
    finally:
        try:
            probe.release()
        except Exception:
            pass
    return info


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    status_cmd = sub.add_parser("status")
    status_cmd.add_argument("--path")
    run = sub.add_parser("run")
    run.add_argument("--mode", choices=MODES, default=LOCAL)
    run.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S)
    run.add_argument("--path",
                     help="the lock file; tests and an explicit operator pass it")
    run.add_argument("command", nargs=argparse.REMAINDER)
    discover_cmd = sub.add_parser("discover")
    discover_cmd.add_argument("--url", action="append", default=[],
                              help="an OpenAI-compatible endpoint to probe")
    discover_cmd.add_argument("--file",
                              help="JSON list of URLs, or {\"urls\": [...]}")
    discover_cmd.add_argument("--timeout", type=float, default=1.0)
    discover_cmd.add_argument("--cidr",
                              help="opt-in bounded scan, e.g. 192.168.1.0/24")
    discover_cmd.add_argument("--ports",
                              help="comma-separated ports for --cidr")
    discover_cmd.add_argument("--max-hosts", type=int, default=1024)
    discover_cmd.add_argument("--from-records",
                              help="JSON/YAML provider records to read base URLs from")
    discover_cmd.add_argument("--plan",
                              help="a JSON discovery plan (ports, records, auto_write)")
    discover_cmd.add_argument("--write", action="store_true",
                              help="merge the proposals into the host allowlist")
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "status":
        target = Path(args.path) if getattr(args, "path", None) else None
        print(json.dumps(status(target), indent=2, sort_keys=True))
        return 0
    if args.command == "discover":
        urls = list(args.url or [])
        if args.file:
            try:
                payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                print("discover: cannot read %s: %s" % (args.file, exc),
                      file=sys.stderr)
                return 2
            if isinstance(payload, Mapping):
                payload = payload.get("urls") or []
            if isinstance(payload, list):
                urls.extend(str(item) for item in payload)
        plan = {}
        if args.plan:
            try:
                plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                print("discover: cannot read plan %s: %s" % (args.plan, exc),
                      file=sys.stderr)
                return 2
            if not isinstance(plan, Mapping):
                print("discover: plan must be a JSON object", file=sys.stderr)
                return 2
            urls.extend(str(item) for item in (plan.get("urls") or []))
            for record in plan.get("records") or []:
                urls.extend(_urls_from_records(Path(record)))
        if args.from_records:
            urls.extend(_urls_from_records(Path(args.from_records)))
        ports = None
        if args.ports:
            try:
                ports = [int(item) for item in args.ports.split(",") if item.strip()]
            except ValueError:
                print("discover: --ports must be integers", file=sys.stderr)
                return 2
        cidr = args.cidr or str(plan.get("cidr") or "")
        if ports is None and plan.get("ports"):
            ports = [int(item) for item in plan["ports"]]
        max_hosts = args.max_hosts if args.max_hosts != 1024 else int(
            plan.get("max_hosts") or args.max_hosts)
        proposals = discover(urls, timeout=args.timeout, cidr=cidr,
                             ports=ports, max_hosts=max(1, max_hosts))
        write = args.write or bool(plan.get("auto_write"))
        if write and proposals:
            merged = load_hosts()
            merged.update({row["host"]: row["mode"] for row in proposals
                           if row.get("host")})
            target = _write_hosts(merged)
            print(json.dumps({"written": str(target),
                              "hosts": merged}, indent=2, sort_keys=True))
        else:
            print(json.dumps({"proposals": proposals}, indent=2, sort_keys=True))
        return 0
    command = [item for item in args.command if item != "--"]
    if not command:
        parser.error("run needs a command after --")
    try:
        with acquire(args.mode, args.timeout,
                     Path(args.path) if getattr(args, "path", None) else None):
            proc = subprocess.run(command)
    except LeaseTimeout as exc:
        # A bounded refusal is a timeout, not a traceback: a caller can read 124
        # the same way it reads a killed harness, and the message says why.
        print("gpu lease timeout: %s" % exc, file=sys.stderr)
        return TIMEOUT_EXIT
    return int(proc.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
