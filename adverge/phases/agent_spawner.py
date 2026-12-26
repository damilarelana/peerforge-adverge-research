#!/usr/bin/env python3
"""Agent spawner wrapper over the quiescent process guard.

The historical `spawn_agent` returned `_spawn_with_process_guard(...)`, which
did not exist. This wrapper calls the real `spawn_with_process_guard` and keeps
the Devin headless flags and model override behaviour from PART 139.7.
"""
from __future__ import annotations

import os
import signal
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from adverge.subsystems.process_guard import SpawnResult, spawn_with_process_guard

__all__ = [
    "AgentProcess",
    "SpawnResult",
    "spawn_agent",
    "spawn_agent_process",
    "kill_agent_tree",
    "kill_all_agents",
    "get_active_agent_count",
    "kill_process_group",
]


class AgentProcess:
    """Tracks a spawned agent process and its process group (v3.2 Fix 3)."""

    def __init__(self, proc: subprocess.Popen, agent_id: str, phase: str, round_num: int):
        self.proc = proc
        self.agent_id = agent_id
        self.phase = phase
        self.round_num = round_num
        self.pid = proc.pid
        try:
            self.pgid = os.getpgid(proc.pid) if proc.pid else None
        except (ProcessLookupError, OSError):
            self.pgid = None
        self.spawn_time = time.time()

    def is_alive(self) -> bool:
        return self.proc.poll() is None

    def elapsed_seconds(self) -> float:
        return time.time() - self.spawn_time


_active_processes: Dict[str, AgentProcess] = {}


def spawn_agent_process(
    agent_id: str,
    cmd: Sequence[str] | str,
    cwd: Optional[str] = None,
    env: Optional[Dict[str, str]] = None,
    phase: str = "generate",
    round_num: int = 1,
) -> AgentProcess:
    """Spawn a tracked agent process in its own session (non-blocking)."""
    argv = _normalise(cmd)
    if not argv:
        raise ValueError("cmd must not be empty")
    if env is None:
        child_env = os.environ.copy()
    else:
        child_env = {**os.environ, **env}
    proc = subprocess.Popen(
        argv,
        cwd=str(cwd) if cwd else None,
        env=child_env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=os.name == "posix",
    )
    tracked = AgentProcess(proc, agent_id, phase, round_num)
    _active_processes[agent_id] = tracked
    return tracked


def kill_agent_tree(agent_id: str) -> bool:
    """SIGTERM the agent's group, wait 3 s, then SIGKILL; True if handled."""
    tracked = _active_processes.get(agent_id)
    if tracked is None:
        return False
    pgid = tracked.pgid
    try:
        if pgid is not None and os.name == "posix":
            os.killpg(pgid, signal.SIGTERM)
            for _ in range(15):
                time.sleep(0.2)
                try:
                    os.killpg(pgid, 0)
                except (ProcessLookupError, PermissionError):
                    _active_processes.pop(agent_id, None)
                    return True
            try:
                os.killpg(pgid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        else:  # pragma: no cover - non-POSIX fallback
            tracked.proc.terminate()
        try:
            tracked.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            tracked.proc.kill()
    except (ProcessLookupError, PermissionError, OSError):
        _active_processes.pop(agent_id, None)
        return False
    _active_processes.pop(agent_id, None)
    return True


def kill_all_agents() -> int:
    """Kill every tracked agent; return the number successfully handled."""
    return sum(1 for aid in list(_active_processes) if kill_agent_tree(aid))


def get_active_agent_count() -> int:
    """Count currently tracked agent processes."""
    return len(_active_processes)


def _normalise(cmd: Sequence[str] | str) -> List[str]:
    return list(cmd) if not isinstance(cmd, str) else cmd.split()


def spawn_agent(
    cmd: Sequence[str] | str,
    cwd: Optional[str] = None,
    env: Optional[Dict[str, str]] = None,
    timeout: float = 120,
    model_overrides: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
) -> SpawnResult:
    """Spawn one agent command and return a SpawnResult.

    `model_overrides` may carry `model_id`; `export_path` is forwarded to the
    harness. Unknown kwargs are ignored so a caller cannot accidentally pass an
    unsupported flag through the guard.
    """
    argv = _normalise(cmd)
    if not argv:
        raise ValueError("cmd must not be empty")

    is_devin = any("devin" in part for part in argv[:1]) or any(
        "devin" in part for part in argv
    )
    if is_devin:
        joined = " ".join(argv)
        if "--permission-mode" not in joined:
            argv[1:1] = ["--permission-mode", "bypass"]
        if "--print" not in " ".join(argv):
            argv[1:1] = ["--print"]
        if "--respect-workspace-trust" not in " ".join(argv):
            argv[1:1] = ["--respect-workspace-trust", "false"]

    if model_overrides:
        model_id = model_overrides.get("model_id")
        if model_id:
            argv.extend(["--model", str(model_id)])

    export_path = kwargs.get("export_path")
    if export_path:
        argv.extend(["--export", str(export_path)])

    result = spawn_with_process_guard(
        argv,
        cwd=cwd,
        env=env if env is not None else os.environ.copy(),
        timeout=timeout,
        allow_env_keys=kwargs.get("allow_env_keys", ()),
    )
    if export_path:
        result.export_path = str(export_path)
    return result


def kill_process_group(proc: Any, sig: int = 15) -> None:
    """Best-effort process-group kill for callers that hold a Popen handle."""
    if proc is None or proc.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(os.getpgid(proc.pid), sig)
        else:  # pragma: no cover - non-POSIX fallback
            proc.terminate()
    except (ProcessLookupError, PermissionError):
        return
