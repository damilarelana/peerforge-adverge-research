#!/usr/bin/env python3
"""The cross-process chain-slot lock (plan §6.4, invariant SEQ-5).

Every `peerforge research run` is its own process, so "at most
`max_concurrent_chains` sequential chains run at once on this repository" is a
fact that has to live outside process memory. This module is the file-lock pool:

    ${XDG_RUNTIME_DIR:-/tmp}/peerforge-chain-locks/<repo-key>/slot-<n>.lock

with `<repo-key>` a hash of the resolved repo root. The directory is created
mode 0700 and each slot file is opened `O_CREAT|O_RDWR|O_NOFOLLOW` at mode 0600,
so a symlink planted where a slot should be is refused instead of followed.

The lock is held with `fcntl.flock(LOCK_EX|LOCK_NB)` for the whole run and is
released by process exit even on SIGKILL; the payload (pid, repo root, start
time, task id) exists so a *reclaim* can be recorded: when a slot is acquired
and its previous payload names a pid this host no longer has, or a start time
older than the chain clock, that is a stale holder and the handle says so.

The wait for a slot is measured (`lock_wait_s`) and is deliberately not charged
to the chain budget: queueing is not agent work (§6.11 rule 7).
"""

from __future__ import annotations

import errno
import fcntl
import hashlib
import json
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

DIR_MODE = 0o700
FILE_MODE = 0o600
SLOT_NAME = "slot-%d.lock"
PAYLOAD_LIMIT = 8192


class ChainLockError(RuntimeError):
    """A slot path this process must not use (a symlink, an unwritable root)."""


def repo_key(repo_root: Path | str) -> str:
    """A stable, filesystem-safe key for one repository root."""
    resolved = str(Path(repo_root).resolve())
    return hashlib.sha256(resolved.encode("utf-8")).hexdigest()[:16]


def runtime_root(repo_root: Path | str) -> Path:
    """The lock pool directory for one repository, outside the operator tree."""
    base = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    return Path(base) / "peerforge-chain-locks" / repo_key(repo_root)


def _ensure_dir(path: Path) -> Path:
    path = Path(path)
    try:
        path.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
    except OSError as exc:  # pragma: no cover - a broken runtime dir is an env fault
        raise ChainLockError("cannot create chain lock directory %s: %s" % (path, exc))
    if path.is_symlink():
        raise ChainLockError("chain lock directory %s is a symbolic link" % path)
    try:
        os.chmod(path, DIR_MODE)
    except OSError as exc:  # pragma: no cover
        raise ChainLockError("cannot set mode on %s: %s" % (path, exc))
    return path


def slot_path(repo_root: Path | str, slot: int) -> Path:
    return runtime_root(repo_root) / (SLOT_NAME % int(slot))


@dataclass
class LockHandle:
    """One held chain slot. `reclaimed` is a recorded fact, not a guess."""

    repo_root: Path
    slot: int
    path: Path
    fd: int
    wait_s: float
    reclaimed: bool = False
    reclaimed_from: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "lock_slot": self.slot,
            "lock_path": str(self.path),
            "lock_wait_s": round(float(self.wait_s), 3),
            "lock_reclaimed": bool(self.reclaimed),
            "lock_reclaimed_from": self.reclaimed_from,
        }

    def release(self) -> None:
        """Release the slot. Idempotent, and never raises on a double release."""
        fd = getattr(self, "fd", -1)
        if fd is None or fd < 0:
            return
        try:
            self.fd = -1
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            try:
                os.close(fd)
            except OSError:
                pass


def _read_payload(fd: int) -> Dict[str, Any]:
    try:
        os.lseek(fd, 0, os.SEEK_SET)
        raw = os.read(fd, PAYLOAD_LIMIT)
    except OSError:
        return {}
    if not raw:
        return {}
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _write_payload(fd: int, payload: Dict[str, Any]) -> None:
    text = json.dumps(payload, sort_keys=True).encode("utf-8")
    try:
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        os.write(fd, text[:PAYLOAD_LIMIT])
        os.fsync(fd)
    except OSError:
        pass


def _pid_alive(pid: Any) -> bool:
    try:
        value = int(pid)
    except (TypeError, ValueError):
        return False
    if value <= 0:
        return False
    try:
        os.kill(value, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _payload_is_stale(payload: Dict[str, Any], *, stale_after_s: float,
                      now: float) -> bool:
    """A payload is stale when its owner is gone, or it is older than the clock.

    The lock itself is the authority: a live holder keeps the flock, so a
    payload that only *looks* old is still not reclaimed if the process lives.
    The age test covers the case the pid cannot decide alone — a lock file left
    behind by a process on another host or by an older build.
    """
    if not payload:
        return False
    pid = payload.get("pid")
    if not _pid_alive(pid):
        return True
    try:
        started = float(payload.get("started_at") or 0.0)
    except (TypeError, ValueError):
        started = 0.0
    if started > 0 and (now - started) > float(stale_after_s):
        return True
    return False


def _open_and_lock(path: Path) -> Optional[int]:
    flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW
    try:
        fd = os.open(str(path), flags, FILE_MODE)
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.EMLINK):
            raise ChainLockError("chain lock slot %s is a symbolic link" % path)
        raise ChainLockError("cannot open chain lock slot %s: %s" % (path, exc))
    try:
        os.fchmod(fd, FILE_MODE)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def acquire(repo_root: Path | str, max_slots: int, *,
            task_id: str = "",
            wait_s: Optional[float] = None,
            poll_s: float = 0.05,
            stale_after_s: float = 4 * 3600.0) -> Optional[LockHandle]:
    """Hold one slot from the pool, queueing when every slot is busy.

    Returns ``None`` only when ``wait_s`` is a finite ceiling that expired before
    a slot freed. ``wait_s=None`` waits until a slot is free.
    """
    slots = max(1, int(max_slots))
    root = _ensure_dir(runtime_root(repo_root))
    started = time.monotonic()
    deadline = (None if wait_s is None else started + max(0.0, float(wait_s)))
    while True:
        for slot in range(1, slots + 1):
            path = root / (SLOT_NAME % slot)
            fd = _open_and_lock(path)
            if fd is None:
                continue
            now = time.time()
            previous = _read_payload(fd)
            stale = _payload_is_stale(previous, stale_after_s=stale_after_s, now=now)
            _write_payload(fd, {
                "pid": os.getpid(),
                "repo_root": str(Path(repo_root).resolve()),
                "started_at": now,
                "task_id": str(task_id or ""),
                "slot": slot,
            })
            return LockHandle(repo_root=Path(repo_root).resolve(), slot=slot,
                              path=path, fd=fd,
                              wait_s=time.monotonic() - started,
                              reclaimed=bool(stale),
                              reclaimed_from=previous if stale else None)
        if deadline is not None and time.monotonic() >= deadline:
            return None
        time.sleep(max(0.005, float(poll_s)))


def peek(repo_root: Path | str, max_slots: int) -> Dict[str, Any]:
    """A read-only view of the pool, for diagnostics and tests.

    It never takes a lock: ``held`` is measured by trying a non-blocking lock and
    releasing it immediately, which is the only honest answer short of reading
    the kernel's lock table.
    """
    slots = max(1, int(max_slots))
    pool = runtime_root(repo_root)
    rows = []
    for slot in range(1, slots + 1):
        path = pool / (SLOT_NAME % slot)
        row: Dict[str, Any] = {"slot": slot, "path": str(path), "exists": path.exists(),
                               "held": False, "payload": {}}
        try:
            fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW)
        except OSError:
            rows.append(row)
            continue
        try:
            row["payload"] = _read_payload(fd)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                row["held"] = True
        finally:
            os.close(fd)
        rows.append(row)
    return {"root": str(pool), "slots": rows}
