#!/usr/bin/env python3
"""Process guard: spawn with birth token, quiescence, and env scrubbing.

Closes three verified v9.9 gaps that the DeepInfer plan names (P0-6, P0-7,
P0-8) and one dangling reference: ``spawn_agent`` returns
``_spawn_with_process_guard(...)`` but no such function exists in the
``process_guard`` module that the spec says defines it.

Contract
--------
* ``SpawnResult`` carries ``timed_out`` and ``signal`` so a child that traps
  SIGTERM and exits 0 is not recorded as success.
* The child environment drops ``*KEY*``, ``*SECRET*``, ``*TOKEN*`` and
  ``*PASSWORD*`` variables unless the caller explicitly allowlists them.
* Termination is quiescent: SIGTERM the process group -> drain
  ``communicate`` for up to 2 s -> SIGKILL the group -> drain again.
* POSIX uses ``os.killpg`` with ``start_new_session=True``. Other platforms
  degrade to ``terminate``/``kill`` (documented residual).
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

_SECRET_RE = re.compile(r"(KEY|SECRET|TOKEN|PASSWORD)", re.IGNORECASE)
_POSIX = os.name == "posix"

#: How much of a child's output is kept. A harness is a model client: it emits a
#: draft, not a filesystem. The cap exists because `communicate()` reads until
#: EOF into memory, so one member printing without end — by accident or on
#: purpose — took the orchestrator down with it, and a run that dies at round
#: three has destroyed the work it was midway through verifying. The kept prefix
#: is where a draft's claim is; the rest is counted as `truncated` rather than
#: silently kept or silently dropped.
STDOUT_CAP_BYTES = 16 * 1024 * 1024
STDERR_CAP_BYTES = 4 * 1024 * 1024


def _pid_start_time(pid: int) -> Optional[str]:
    """Field 22 of /proc/<pid>/stat, or None when /proc is unavailable."""
    try:
        raw = open(f"/proc/{pid}/stat", "rb").read().decode("utf-8", "replace")
    except (FileNotFoundError, ProcessLookupError, PermissionError, OSError):
        return None
    after = raw.rpartition(")")[2].split()
    return after[19] if len(after) >= 20 else None


def _identity_ok(pid: int, born: Optional[str]) -> bool:
    """Refuse to signal a recycled PID; a missing token is a documented residual."""
    if born is None:
        return True
    return _pid_start_time(pid) == born


@dataclass
class SpawnResult:
    returncode: int
    stdout: str
    stderr: str
    tokens: int = 0
    duration_s: float = 0.0
    export_path: Optional[str] = None
    session_id: Optional[str] = None
    timed_out: bool = False
    signal: Optional[int] = None
    #: PART 416: the child wrote more than the cap and the surplus was discarded
    #: after being read. A run reports it; nothing is silently shortened.
    stdout_truncated: bool = False
    stderr_truncated: bool = False
    #: PART 482 follow-up: the child produced no byte on either stream for the
    #: liveness bound and the group was killed. Distinct from a wall-clock
    #: timeout; both use exit 124 because the spawner's taxonomy already reads it.
    stalled: bool = False


def scrub_env(
    env: Optional[Dict[str, str]] = None,
    allow_keys: Sequence[str] = (),
) -> Dict[str, str]:
    """Return a copy of ``env`` with secret-looking variables removed.

    ``allow_keys`` names exact variables that may pass (for example an agent's
    configured ``api_key_env``). Name matching is case-insensitive for the
    deny pattern, exact for the allowlist.
    """
    base = dict(env if env is not None else os.environ)
    allowed = {str(k) for k in allow_keys}
    return {
        key: value
        for key, value in base.items()
        if key in allowed or not _SECRET_RE.search(key)
    }


def _drain_capped(stream: Any, cap: int, sink: List[Tuple[bytes, bool]],
                  activity: Optional[List[float]] = None) -> None:
    """Read one pipe to EOF, keeping at most ``cap`` bytes, into ``sink``.

    The surplus is **read and discarded**, not left in the pipe: a child blocked
    on a full pipe would be a hang, and closing the pipe early would kill a
    process that is doing nothing wrong but talking too much. One reader thread
    per stream keeps stdout and stderr independent — reading them in sequence
    deadlocks as soon as one of them fills.
    """
    kept = bytearray()
    truncated = False
    try:
        while True:
            # read1 returns the bytes available now; read(n) may wait for the
            # whole buffer, which would hide liveness until EOF.
            reader = getattr(stream, "read1", stream.read)
            chunk = reader(65536)
            if not chunk:
                break
            if activity is not None:
                activity[0] = time.monotonic()
            if isinstance(chunk, str):
                chunk = chunk.encode("utf-8", "replace")
            room = cap - len(kept)
            if room > 0:
                kept.extend(chunk[:room])
            if len(chunk) > max(0, room):
                truncated = True
    except (OSError, ValueError):
        pass
    finally:
        try:
            stream.close()
        except OSError:
            pass
    sink.append((bytes(kept), truncated))


def _terminate_group(
    proc: subprocess.Popen,
    grace_s: float = 2.0,
    born: Optional[str] = None,
) -> Tuple[bool, Optional[int]]:
    """SIGTERM the group, wait `grace_s`, SIGKILL if needed.

    Returns ``(needed_kill, last_signal)``. The streams are drained by the reader
    threads, not here: two readers of one pipe is a race, and the guard's whole
    job is to leave no such race behind.
    """
    needed_kill = False
    sent_signal: Optional[int] = None
    try:
        if _POSIX and _identity_ok(proc.pid, born):
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            sent_signal = int(signal.SIGTERM)
        else:  # pragma: no cover - non-POSIX fallback
            proc.terminate()
            sent_signal = int(signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        proc.wait(timeout=grace_s)
    except subprocess.TimeoutExpired:
        needed_kill = True
        try:
            if _POSIX and _identity_ok(proc.pid, born):
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            else:  # pragma: no cover
                proc.kill()
            sent_signal = int(signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=grace_s)
        except subprocess.TimeoutExpired:  # pragma: no cover - unkillable child
            pass
    return needed_kill, sent_signal


def spawn_with_process_guard(
    cmd: Sequence[str],
    cwd: Optional[str] = None,
    env: Optional[Dict[str, str]] = None,
    timeout: float = 120.0,
    allow_env_keys: Sequence[str] = (),
    stdin_text: Optional[str] = None,
    argv_prefix: Sequence[str] = (),
    **kwargs: Any,
) -> SpawnResult:
    """Spawn ``cmd``, wait up to ``timeout``, then terminate quiescently.

    ``stdin_text`` is optional and additive (PART 318 §318.2): when it is given,
    the text is written to the child's stdin and stdin is closed; when it is
    None, the child inherits ``/dev/null`` exactly as before, so every existing
    caller keeps its behaviour byte-for-byte.

    ``argv_prefix`` is the sandbox (PART 421): the caller puts a wrapper in front
    of the command it already built. Empty is the identity, so no existing call
    changes shape.
    """
    started = time.monotonic()
    child_env = scrub_env(env, allow_env_keys)
    proc = subprocess.Popen(
        list(argv_prefix or ()) + list(cmd),
        cwd=cwd,
        env=child_env,
        stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=_POSIX,
        **{k: v for k, v in kwargs.items() if k in ("shell", "text")},
    )
    born = _pid_start_time(proc.pid)
    # PART 416: start reading before the child can fill a pipe. Two threads, one
    # per stream, each keeping a bounded prefix and discarding the rest after
    # reading it — an unbounded `communicate()` turned one talkative member into
    # an out-of-memory kill for the whole run.
    sinks: Dict[str, List[Tuple[bytes, bool]]] = {"out": [], "err": []}
    activity = [time.monotonic()]
    readers = [
        threading.Thread(target=_drain_capped,
                         args=(proc.stdout, STDOUT_CAP_BYTES, sinks["out"], activity),
                         daemon=True),
        threading.Thread(target=_drain_capped,
                         args=(proc.stderr, STDERR_CAP_BYTES, sinks["err"], activity),
                         daemon=True),
    ]
    for reader in readers:
        reader.start()
    if stdin_text is not None:
        # Written before the wait so the child can read immediately; a child that
        # exits without reading is not an error (BrokenPipe is expected). The
        # stream is closed here because nothing else closes it now: `communicate`
        # used to, and a child that reads until EOF would otherwise wait forever.
        try:
            assert proc.stdin is not None
            proc.stdin.write(stdin_text.encode("utf-8"))
            proc.stdin.flush()
            proc.stdin.close()
        except (BrokenPipeError, ValueError, OSError):
            pass
    timed_out = False
    stalled = False
    sent: Optional[int] = None
    stall_s = float(os.environ.get("PEERFORGE_STALL_TIMEOUT_S", "600") or 0)
    stop_watch = threading.Event()
    kill_lock = threading.Lock()

    def _watch() -> None:
        nonlocal stalled, sent
        while not stop_watch.wait(1.0):
            if stall_s <= 0:
                return
            if (time.monotonic() - activity[0]) >= stall_s:
                with kill_lock:
                    stalled = True
                    _needed_kill, sent = _terminate_group(proc, born=born)
                return

    watcher = threading.Thread(target=_watch, daemon=True)
    watcher.start()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _needed_kill, sent = _terminate_group(proc, born=born)
    finally:
        stop_watch.set()
        watcher.join(timeout=2.0)
    # The readers finish when every writer of the pipe is gone. A grandchild that
    # inherited the pipe and outlived the run would hold it open for ever, so the
    # join is bounded: the guard must never be the process that hangs.
    for reader in readers:
        reader.join(timeout=5.0)
    out_bytes, out_trunc = sinks["out"][0] if sinks["out"] else (b"", False)
    err_bytes, err_trunc = sinks["err"][0] if sinks["err"] else (b"", False)
    code = proc.returncode if proc.returncode is not None else -1
    if timed_out or stalled:
        # 124 is the spawner's own timeout code, and the failure taxonomy reads it
        # as `h_timeout`. The killed process's code is negative after SIGTERM, so
        # passing it through classified every timeout as a harness signal crash —
        # the harness axis, which substitutes the executable instead of failing over.
        code = 124
    return SpawnResult(
        returncode=code,
        stdout=out_bytes.decode("utf-8", errors="replace"),
        stderr=err_bytes.decode("utf-8", errors="replace"),
        duration_s=time.monotonic() - started,
        timed_out=timed_out,
        stalled=stalled,
        signal=sent,
        stdout_truncated=bool(out_trunc),
        stderr_truncated=bool(err_trunc),
    )
