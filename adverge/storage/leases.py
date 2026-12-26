"""Run leases, heartbeats and explicit run-state vocabulary.

A lock file is created exclusively (``O_CREAT | O_EXCL``) with the owner pid
and a lease id.  While the run executes, a daemon heartbeat updates a sibling
``.heartbeat.json`` atomically; readers treat the newest of lock/heartbeat
timestamps as the renewal time and a dead pid as immediately stale.  Existing
lock files without a lease id remain readable, so older runs and tests keep
working.
"""
from __future__ import annotations

import contextlib
import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

from . import atomic, generations
from ..observability import typed_metrics as _metrics

RUN_STATES = ("queued", "running", "committing", "failed",
              "halted", "completed", "recovering")

PHASE_TO_RUN_STATE = {
    "planning": "running",
    "searching": "running",
    "acquiring": "running",
    "assessing": "running",
    "binding": "running",
    "reporting": "committing",
    "running": "running",
    "completed": "completed",
    "halted": "halted",
    "failed": "failed",
    "error": "failed",
    "cancelled": "halted",
    "absent": "queued",
}

_HEARTBEAT_LOCK = threading.RLock()
_ACTIVE_COUNT = 0


class LeaseHeld(RuntimeError):
    """Another live process owns this lock."""


def state_for_phase(phase: Optional[str]) -> str:
    return PHASE_TO_RUN_STATE.get(str(phase or "").strip().lower(), "running")


def validate_state(state: str) -> str:
    value = str(state or "").strip().lower()
    if value not in RUN_STATES:
        raise ValueError("unknown run state: %s" % state)
    return value


def heartbeat_path(lock_path: Path | str) -> Path:
    path = Path(lock_path)
    if path.name.endswith(".lock"):
        return path.with_name(path.name[:-5] + ".heartbeat.json")
    return path.with_name(path.name + ".heartbeat.json")


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _pid_alive(pid: Any) -> bool:
    try:
        number = int(pid)
    except (TypeError, ValueError):
        return False
    if number <= 0:
        return False
    try:
        os.kill(number, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def lock_is_live(lock_path: Path | str,
                 stale_seconds: float = 3600.0) -> bool:
    """Whether a lease is live: owner alive and heartbeat/lease fresh."""
    path = Path(lock_path)
    info = _read_json(path)
    if not info:
        try:
            return (time.time() - path.stat().st_mtime) <= float(stale_seconds)
        except OSError:
            return False
    beat_path = heartbeat_path(path)
    beat = _read_json(beat_path)
    if beat and str(beat.get("lease_id") or "") not in ("", str(info.get("lease_id") or "")):
        beat = {}
    timestamps = []
    for source in (info, beat):
        try:
            value = float(source.get("at") or 0.0)
        except (TypeError, ValueError):
            value = 0.0
        if value:
            timestamps.append(value)
    newest = max(timestamps) if timestamps else 0.0
    pid = info.get("pid", beat.get("pid"))
    if pid is not None:
        if not _pid_alive(pid):
            return False
    elif not timestamps:
        try:
            newest = max(path.stat().st_mtime,
                         beat_path.stat().st_mtime if beat_path.exists() else 0.0)
        except OSError:
            return False
    if newest and (time.time() - newest) > float(stale_seconds):
        return False
    if not timestamps and pid is None:
        try:
            return (time.time() - path.stat().st_mtime) <= float(stale_seconds)
        except OSError:
            return False
    return True


class RunLease:
    """Exclusive run lock + heartbeat + state transitions."""

    def __init__(self, lock_path: Path | str, task_id: str, *,
                 owner_pid: Optional[int] = None,
                 ttl_seconds: float = 3600.0,
                 state: str = "running",
                 heartbeat_interval: float = 30.0) -> None:
        self.lock_path = Path(lock_path)
        self.heartbeat_path = heartbeat_path(lock_path)
        self.task_id = str(task_id)
        self.owner_pid = int(owner_pid if owner_pid is not None else os.getpid())
        self.ttl_seconds = float(ttl_seconds)
        self.heartbeat_interval = max(0.05, float(heartbeat_interval))
        self.state = validate_state(state)
        self.lease_id = uuid.uuid4().hex
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.active = False

    def _write_lock(self) -> None:
        payload = {"pid": self.owner_pid, "at": time.time(),
                   "lease_id": self.lease_id, "task_id": self.task_id,
                   "state": self.state, "version": 2}
        fd = os.open(str(self.lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        try:
            os.write(fd, json.dumps(payload, sort_keys=True).encode("utf-8"))
            os.fsync(fd)
        except Exception:
            with contextlib.suppress(OSError):
                os.close(fd)
            with contextlib.suppress(OSError):
                self.lock_path.unlink()
            raise
        else:
            os.close(fd)

    def acquire(self) -> "RunLease":
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in (0, 1):
            try:
                self._write_lock()
                self.active = True
                self.touch()
                _bump_active(1)
                return self
            except FileExistsError:
                if attempt == 0 and not lock_is_live(self.lock_path, self.ttl_seconds):
                    recover_stale(self.lock_path.parent)
                    continue
                raise LeaseHeld("task %s is already locked" % self.task_id)
        raise LeaseHeld("task %s is already locked" % self.task_id)

    def touch(self, state: Optional[str] = None) -> Dict[str, Any]:
        if state is not None:
            self.state = validate_state(state)
        payload = {
            "lease_id": self.lease_id,
            "task_id": self.task_id,
            "pid": self.owner_pid,
            "at": time.time(),
            "state": self.state,
        }
        try:
            atomic.atomic_write_json(self.heartbeat_path, payload)
        except OSError:
            pass
        _metrics.gauge("run.state", 1.0, {"state": self.state})
        return payload

    def set_state(self, state: str) -> None:
        self.state = validate_state(state)
        self.touch(self.state)

    def start_heartbeat(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()

        def loop() -> None:
            while not self._stop.wait(self.heartbeat_interval):
                if not self.lock_path.exists():
                    break
                self.touch()

        self._thread = threading.Thread(target=loop,
                                        name="peerforge-lease-%s" % self.task_id[:24],
                                        daemon=True)
        self._thread.start()

    def stop_heartbeat(self) -> None:
        self._stop.set()
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=0.5)

    def release(self) -> None:
        self.stop_heartbeat()
        if not self.active:
            return
        info = _read_json(self.lock_path)
        if not info or str(info.get("lease_id") or "") in ("", self.lease_id):
            try:
                self.lock_path.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                pass
        try:
            beat = _read_json(self.heartbeat_path)
            if not beat or str(beat.get("lease_id") or "") in ("", self.lease_id):
                self.heartbeat_path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass
        self.active = False
        _bump_active(-1)

    def __enter__(self) -> "RunLease":
        return self.acquire()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()


def _bump_active(delta: int) -> None:
    global _ACTIVE_COUNT
    with _HEARTBEAT_LOCK:
        _ACTIVE_COUNT = max(0, _ACTIVE_COUNT + delta)
        _metrics.gauge("run.active_leases", _ACTIVE_COUNT)


def recover_stale(task_root: Path | str) -> List[str]:
    """Remove dead/stale run locks under every task directory in ``task_root``."""
    root = Path(task_root)
    removed: List[str] = []
    if (root / "tasks").is_dir():
        candidates = sorted((root / "tasks").glob("*/research.lock"))
    elif root.name == "tasks" and root.is_dir():
        candidates = sorted(root.glob("*/research.lock"))
    elif (root / "research.lock").is_file():
        candidates = [root / "research.lock"]
    elif root.is_dir():
        # A bare state directory may hold task directories directly.
        candidates = sorted(root.glob("*/research.lock"))
    else:
        candidates = []
    for lock in candidates:
        if not lock.is_file():
            continue
        if lock_is_live(lock):
            continue
        try:
            lock.unlink()
        except OSError:
            pass
        try:
            heartbeat_path(lock).unlink()
        except OSError:
            pass
        removed.append(lock.parent.name)
        _metrics.counter("run", "lease.expired", 1)
    return removed


def recover_task(task_dir: Path | str) -> Dict[str, Any]:
    """Recover stale lease state and generation artifacts for one task."""
    root = Path(task_dir)
    lease_removed: List[str] = []
    lock = root / "research.lock"
    if lock.is_file() and not lock_is_live(lock):
        try:
            lock.unlink()
            heartbeat_path(lock).unlink(missing_ok=True)
            lease_removed.append(root.name)
            _metrics.counter("run", "lease.expired", 1)
        except OSError:
            pass
    generation_report = generations.recover(root)
    return {"task_id": root.name, "leases_removed": lease_removed,
            "generations": generation_report}


def read_lease(lock_path: Path | str) -> Dict[str, Any]:
    path = Path(lock_path)
    info = _read_json(path)
    beat = _read_json(heartbeat_path(path))
    if not info and not beat:
        return {"live": False, "exists": False}
    out = dict(info)
    out.update({k: v for k, v in beat.items() if k in ("at", "state", "pid", "lease_id")})
    out["live"] = lock_is_live(path)
    out["exists"] = True
    return out


__all__ = [
    "LeaseHeld", "PHASE_TO_RUN_STATE", "RUN_STATES", "RunLease",
    "heartbeat_path", "lock_is_live", "read_lease", "recover_stale",
    "recover_task", "state_for_phase", "validate_state",
]
