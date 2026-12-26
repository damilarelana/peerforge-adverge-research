#!/usr/bin/env python3
"""Call this machine's local inference engines through the local-llm arbiter.

The machine runs two tuned engines on one 8 GiB card: Magnitude
(``http://127.0.0.1:10100/inference/v1``) and Strata (``http://127.0.0.1:8080/v1``).
Only one can be loaded at a time. The authoritative briefs are
``~/.local/share/local-llm/README.md`` and ``HARNESS-MAGNITUDE.md`` /
``HARNESS-STRATA.md`` in that directory.

At login ``local-llm.service`` (enabled) runs ``local-llm boot``, which loads the
engine on record in ``~/.local/share/local-llm/engine`` (default ``magnitude``;
switch with ``local-llm use <engine>`` or by writing that file). The per-engine
units ``magnitude-qwen4.service`` and ``strata-qwen4.service`` are installed
disabled: the arbiter owns both. ``local-llm use`` holds a flock on
``~/.local/share/local-llm/lock``, so a concurrent caller waits for the switch
to finish instead of racing it.

Rules this module keeps for every caller:

1. Never start a model directly. State changes go through the arbiter
   ``~/.local/share/local-llm/local-llm`` (``use`` / ``ensure``).
2. Call ``ensure`` before a session's first request; the arbiter primes the
   engine instead of letting a request trigger a slow, badly-planned reload.
   A success is cached for ``READY_TTL_S`` (30 min) per process.
3. A request for an engine that is not the one on record first calls
   ``use <engine>``, which serialises through the arbiter's flock.
4. Exit codes: 0 ready, 1 failed, 2 another caller holds the lock (wait and
   retry after a minute).
5. Failure actions from the briefs: 422 ``model_does_not_fit`` re-claims the
   engine; 404/409/503 or a refused connection (status 0) ensure it and retry
   after a short backoff.
"""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

ENGINE_PORTS = {"strata": 8080, "magnitude": 10100}
PORT_ENGINES = {port: engine for engine, port in ENGINE_PORTS.items()}
MAGNITUDE_MODEL = (
    "hf:ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF/"
    "Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00001-of-00002.gguf")
STRATA_MODEL = "qwen4-35b-a3b-compact"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})
READY_TTL_S = 1800.0
ARBITER_TIMEOUT_S = 900.0
DEFAULT_RETRY_S = 60.0
DEFAULT_RECOVERY_S = 30.0
_BRIEFS = {
    "magnitude": "~/.local/share/local-llm/HARNESS-MAGNITUDE.md",
    "strata": "~/.local/share/local-llm/HARNESS-STRATA.md",
}
_ready_until: dict[str, float] = {}


class LocalEngineError(RuntimeError):
    """The arbiter could not make the engine ready."""

    def __init__(self, engine: str, message: str):
        self.engine = engine
        brief = _BRIEFS.get(engine, "~/.local/share/local-llm/README.md")
        super().__init__("local engine %s is not ready: %s (see %s)"
                         % (engine or "local-llm", message, brief))


def arbiter() -> Path:
    override = os.environ.get("PEERFORGE_LOCAL_LLM", "").strip()
    if override:
        return Path(override).expanduser()
    return Path("~/.local/share/local-llm/local-llm").expanduser()


def engine_for_url(url: str) -> str:
    """``"magnitude"`` or ``"strata"`` when the URL is that engine on loopback."""
    try:
        parts = urlsplit(str(url or ""))
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:
        return ""
    if host not in LOOPBACK_HOSTS:
        return ""
    return PORT_ENGINES.get(port, "")


def current_engine() -> str:
    """The engine on record, read from the arbiter's state file."""
    try:
        name = (arbiter().parent / "engine").read_text(encoding="utf-8").strip().lower()
        return name if name in ENGINE_PORTS else ""
    except OSError:
        return ""


def _env_seconds(name: str, default: float) -> float:
    try:
        return max(0.0, float(os.environ.get(name, default)))
    except (TypeError, ValueError):
        return default


def _run(args, timeout: float):
    try:
        completed = subprocess.run(
            [str(arbiter()), *args], capture_output=True, text=True,
            timeout=timeout, check=False)
    except FileNotFoundError as exc:
        raise LocalEngineError(
            "", "the local-llm arbiter is not installed at %s" % arbiter()) from exc
    except subprocess.TimeoutExpired as exc:
        raise LocalEngineError(
            "", "local-llm %s timed out after %.0fs" % (" ".join(args), timeout)) from exc
    return completed.returncode, ((completed.stdout or "") + (completed.stderr or ""))


def ensure_ready(engine: str, *, force: bool = False,
                 timeout: float = ARBITER_TIMEOUT_S, retries: int = 2,
                 sleep=time.sleep) -> None:
    """Make ``engine`` the active, serving engine through the arbiter.

    Caches a success per process for ``READY_TTL_S`` unless ``force``. Exit 2
    from the arbiter means another caller holds the lock: wait and retry.
    """
    if engine not in ENGINE_PORTS:
        raise LocalEngineError(str(engine), "not a local-llm engine")
    if not force and _ready_until.get(engine, 0.0) > time.monotonic():
        return
    if not arbiter().is_file():
        raise LocalEngineError(engine, "the local-llm arbiter is not installed at %s" % arbiter())
    retry_wait = _env_seconds("PEERFORGE_LOCAL_LLM_RETRY_S", DEFAULT_RETRY_S)
    last_message = ""
    for _attempt in range(retries + 1):
        if current_engine() != engine:
            code, out = _run(["use", engine], timeout)
            if code == 2:
                last_message = (out or "another caller holds the arbiter lock").strip()
                sleep(retry_wait)
                continue
            if code != 0:
                raise LocalEngineError(
                    engine, (out or "local-llm use exited %s" % code).strip()[:400])
        code, out = _run(["ensure"], timeout)
        if code == 0:
            _ready_until[engine] = time.monotonic() + READY_TTL_S
            return
        if code == 2:
            last_message = (out or "another caller holds the arbiter lock").strip()
            sleep(retry_wait)
            continue
        raise LocalEngineError(engine, (out or "local-llm ensure exited %s" % code).strip()[:400])
    raise LocalEngineError(engine, last_message or "the arbiter stayed busy")


def recovery_delay(engine: str, status: int, body: str = "") -> Optional[float]:
    """The brief's action for a failed call, as a retry delay in seconds (None = no retry).

    422 ``model_does_not_fit``: the plan does not fit the card -> re-claim the engine.
    404/409/503 (routes not serving yet) or a refused connection (status 0):
    ensure the engine is ready, then retry after the backoff.
    """
    if engine not in ENGINE_PORTS:
        return None
    if status == 422 and "model_does_not_fit" in str(body or ""):
        ensure_ready(engine, force=True)
        return _env_seconds("PEERFORGE_LOCAL_LLM_RECOVERY_S", DEFAULT_RECOVERY_S)
    if status in (0, 404, 409, 503):
        ensure_ready(engine, force=True)
        return _env_seconds("PEERFORGE_LOCAL_LLM_RECOVERY_S", DEFAULT_RECOVERY_S)
    return None
