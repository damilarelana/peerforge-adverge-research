"""Disabled-by-default local-engine adapter with explicit status reporting.

Absolute path:
    /opt/peerforge

The adapter starts disabled (``enabled: False``). Status queries always
return explicit ``status: disabled`` dicts and never raise.
``enable()`` only succeeds when the configured engine binary exists,
is executable, and responds to a ``--version`` probe within the given
timeout; otherwise it returns an explicit failure dict and stays
disabled. Action entry points (``run``) while disabled return explicit
disabled dicts instead of executing.

``install_engine`` is an honest availability surface, not a silent pass:
it never downloads or executes an installer. When an engine binary is
already present and answers ``--version`` it returns ``status: ok`` with
``already_present: true`` (there is nothing to install); otherwise it
returns ``status: unavailable`` naming the missing binary and the
operator path (install the engine CLI yourself, then point
``LocalEngine(engine_path=...)`` at it).

Hardware envelope: at most ``MAX_CONCURRENT_AGENTS`` (4) concurrent
engine handles are tracked; further registrations return an explicit
refusal dict.

This module never imports from ``adverge/core`` and uses only the
Python standard library.
"""

from __future__ import annotations

import os
import shutil
import subprocess

MAX_CONCURRENT_AGENTS = 4
DEFAULT_TIMEOUT = 10.0
INSTALL_OWNER = "local-owner:engine-install"
ENGINE_DOC = "docs/USER-RUNBOOK.md#enabling-the-engine-cli"
ENGINE_OPERATOR_PATH = (
    "install the engine CLI yourself (any local executable that answers "
    "`--version` with exit 0), make it executable, then construct "
    "LocalEngine(engine_path=<path>) or set the adapter's engine_path and "
    "call enable(); no installer is bundled and none is fetched over the network"
)


def _check_timeout(timeout) -> float:
    try:
        value = float(timeout)
    except (TypeError, ValueError) as exc:
        raise ValueError("timeout must be numeric") from exc
    if value <= 0 or value != value or value in (float("inf"), float("-inf")):
        raise ValueError("timeout must be a positive finite number")
    return value


def _check_prompt(prompt) -> str:
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    if not prompt.strip():
        raise ValueError("prompt must not be empty")
    return prompt


class LocalEngine:
    """Opt-in local execution handle; disabled until ``enable()`` proves liveness."""

    def __init__(self, engine_path: str | None = None, timeout: float = DEFAULT_TIMEOUT) -> None:
        if engine_path is not None and (not isinstance(engine_path, str) or not engine_path):
            raise ValueError("engine_path must be a non-empty string or None")
        self._engine_path = engine_path
        self._timeout = _check_timeout(timeout)
        self._enabled = False
        self._detail = "disabled by default; call enable() to probe an engine binary"
        self._handles: list[str] = []

    def status(self) -> dict:
        """Return explicit status; never raises on mere status queries."""
        if self._enabled:
            return {
                "status": "enabled",
                "available": True,
                "engine_path": self._engine_path,
                "detail": "engine binary probed live",
                "handles": list(self._handles),
            }
        return {
            "status": "disabled",
            "available": False,
            "engine_path": self._engine_path,
            "detail": self._detail,
            "handles": list(self._handles),
        }

    def enable(self, engine_path: str | None = None, timeout: float | None = None) -> dict:
        """Probe the engine binary; only marks enabled on a live response."""
        candidate = engine_path if engine_path is not None else self._engine_path
        if candidate is not None and (not isinstance(candidate, str) or not candidate):
            self._enabled = False
            self._detail = "enable refused: engine_path must be a non-empty string"
            return {"status": "disabled", "available": False, "engine_path": candidate, "detail": self._detail}
        limit = _check_timeout(timeout) if timeout is not None else self._timeout
        if candidate is None:
            self._enabled = False
            self._detail = "enable refused: no engine binary path configured"
            return {"status": "disabled", "available": False, "engine_path": None, "detail": self._detail}
        resolved = shutil.which(candidate) if os.path.basename(candidate) == candidate else (candidate if os.path.exists(candidate) else None)
        if resolved is None or not os.path.isfile(resolved):
            self._enabled = False
            self._detail = "enable refused: engine binary not found: %s" % candidate
            return {"status": "disabled", "available": False, "engine_path": candidate, "detail": self._detail}
        if not os.access(resolved, os.X_OK):
            self._enabled = False
            self._detail = "enable refused: engine binary not executable: %s" % resolved
            return {"status": "disabled", "available": False, "engine_path": resolved, "detail": self._detail}
        try:
            proc = subprocess.run(
                [resolved, "--version"],
                capture_output=True,
                text=True,
                timeout=limit,
            )
        except subprocess.TimeoutExpired:
            self._enabled = False
            self._detail = "enable refused: engine binary timed out after %.1fs: %s" % (limit, resolved)
            return {"status": "disabled", "available": False, "engine_path": resolved, "detail": self._detail}
        except OSError as exc:
            self._enabled = False
            self._detail = "enable refused: engine binary failed to launch (%s): %s" % (resolved, exc)
            return {"status": "disabled", "available": False, "engine_path": resolved, "detail": self._detail}
        if proc.returncode != 0:
            self._enabled = False
            self._detail = "enable refused: engine binary exited %d: %s" % (proc.returncode, resolved)
            return {"status": "disabled", "available": False, "engine_path": resolved, "detail": self._detail}
        self._engine_path = resolved
        self._timeout = limit
        self._enabled = True
        self._detail = "engine binary probed live"
        output = (proc.stdout or proc.stderr or "").strip().splitlines()
        version = output[0].strip() if output else "unknown"
        return {
            "status": "enabled",
            "available": True,
            "engine_path": resolved,
            "detail": "engine binary probed live",
            "version": version,
        }

    def disable(self) -> dict:
        """Return to disabled state explicitly."""
        self._enabled = False
        self._detail = "disabled by operator request"
        return {"status": "disabled", "available": False, "engine_path": self._engine_path, "detail": self._detail}

    def register_handle(self, handle_id: str) -> dict:
        """Track one concurrent handle id; refuses beyond the envelope."""
        if not isinstance(handle_id, str) or not handle_id:
            raise ValueError("handle_id must be a non-empty string")
        if not self._enabled:
            return {"status": "disabled", "available": False, "detail": self._detail, "registered": False}
        if handle_id in self._handles:
            return {"status": "enabled", "available": True, "registered": True, "handles": list(self._handles)}
        if len(self._handles) >= MAX_CONCURRENT_AGENTS:
            return {
                "status": "enabled",
                "available": True,
                "registered": False,
                "detail": "handle envelope full (%d)" % MAX_CONCURRENT_AGENTS,
                "handles": list(self._handles),
            }
        self._handles.append(handle_id)
        return {"status": "enabled", "available": True, "registered": True, "handles": list(self._handles)}

    def run(self, prompt: str, timeout: float | None = None) -> dict:
        """Execute a prompt only when enabled; else explicit disabled dict."""
        _check_prompt(prompt)
        limit = _check_timeout(timeout) if timeout is not None else self._timeout
        if not self._enabled:
            return {"status": "disabled", "available": False, "detail": self._detail, "output": None}
        try:
            proc = subprocess.run(
                [str(self._engine_path)],
                input=prompt,
                capture_output=True,
                text=True,
                timeout=limit,
            )
        except subprocess.TimeoutExpired:
            return {"status": "error", "available": True, "detail": "engine timed out", "output": None}
        except OSError as exc:
            return {"status": "error", "available": True, "detail": "engine launch failed: %s" % exc, "output": None}
        if proc.returncode != 0:
            return {
                "status": "error",
                "available": True,
                "detail": "engine exited %d: %s" % (proc.returncode, (proc.stderr or "").strip()),
                "output": None,
            }
        return {"status": "ok", "available": True, "detail": "engine responded", "output": proc.stdout}

    def install_engine(self, engine_path: str | None = None, timeout: float | None = None) -> dict:
        """Report the engine-install capability; never raises DeferredError.

        This adapter ships no installer and downloads nothing. When
        ``engine_path`` (or the adapter's configured path) names a local
        binary that answers ``--version``, the engine is already present:
        returns ``status: ok`` with ``already_present: True`` and leaves
        the adapter enabled. Otherwise returns ``status: unavailable``
        naming the missing input, the operator path and the runbook
        section. Invalid argument types still raise ``ValueError``.
        """
        candidate = engine_path if engine_path is not None else self._engine_path
        record = {
            "install_supported": False,
            "already_present": False,
            "owner": INSTALL_OWNER,
            "doc": ENGINE_DOC,
        }
        if candidate is None:
            record.update(
                {
                    "status": "unavailable",
                    "available": False,
                    "engine_path": None,
                    "reason": (
                        "no engine binary path was supplied and this adapter "
                        "does not install one"
                    ),
                    "missing": ["engine_path (a local engine CLI)"],
                    "operator_path": ENGINE_OPERATOR_PATH,
                }
            )
            return record
        if not isinstance(candidate, str) or not candidate:
            raise ValueError("engine_path must be a non-empty string or None")
        probe = self.enable(engine_path=candidate, timeout=timeout)
        if probe.get("status") == "enabled":
            record.update(
                {
                    "status": "ok",
                    "available": True,
                    "engine_path": probe.get("engine_path", candidate),
                    "already_present": True,
                    "detail": (
                        "engine binary is present and answered --version; "
                        "nothing was installed"
                    ),
                    "version": probe.get("version"),
                }
            )
            return record
        record.update(
            {
                "status": "unavailable",
                "available": False,
                "engine_path": probe.get("engine_path", candidate),
                "reason": probe.get("detail") or "engine binary is not usable",
                "missing": ["a present, executable engine CLI that answers --version"],
                "operator_path": ENGINE_OPERATOR_PATH,
                "detail": probe.get("detail"),
            }
        )
        return record
