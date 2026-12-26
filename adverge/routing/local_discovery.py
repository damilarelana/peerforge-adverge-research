"""Discovery of the local inference engines already running on this machine.

The provider catalog (`adverge/routing/provider_catalog.py`) is data: it names
endpoints an operator *could* use. It cannot answer the question the console and
the terminal ask next — **is a local engine actually running, and what does it
serve?** This module is that answer. It probes the well-known loopback ports for
the engines this build knows how to talk to (Ollama, llama.cpp and vLLM) and
reports what answered, what it serves, and what telemetry it published.

Three rules shape the report:

1. **Unavailable is a fact, not a zero.** An engine that refuses the connection
   or times out is reported ``available: false`` with the reason the probe
   failed; no model is ever invented for it. The same honesty applies inside
   ``telemetry``: a value that could not be read stays ``None`` and the object
   says why.
2. **Nothing here runs at import.** The module imports only the standard library
   and opens no socket until ``discover()`` is called, so importing the routing
   package cannot stall a test run or start a port scan.
3. **The lists are bounded.** A broken or gigantic endpoint cannot make the
   report unbounded: at most ``MAX_MODELS`` model ids per engine, at most
   ``MAX_ENGINES`` engine rows, and a hard byte ceiling on every response body.

Probes are loopback by default. ``OLLAMA_BASE_URL``, ``LLAMACPP_BASE_URL`` and
``VLLM_BASE_URL`` override the
base an engine is probed at, and when ``OPENAI_BASE_URL`` is set an extra
``openai-compatible`` row asks that endpoint, because that is the variable an
operator who has pointed a local OpenAI-compatible server already uses. This
module never writes a file, installs an engine or starts a process.
"""
from __future__ import annotations

import http.client
import json
import os
import socket
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlsplit

# One response is one bounded allocation. A model list is small; a /metrics body
# from a busy server is not, so the cap is generous but absolute.
MAX_BYTES = 256 * 1024
# The console renders these lists; 100 ids per engine is far past what a local
# engine serves and keeps the payload small enough for the status route.
MAX_MODELS = 100
MAX_ENGINES = 8
MAX_REASON = 400
# Short by default: discovery is a read the console can paint immediately, not a
# health check that waits for a slow spawn. The whole scan runs concurrently, so
# the wall time is about one timeout, not one per engine.
DEFAULT_TIMEOUT = 1.0
MIN_TIMEOUT = 0.05
MAX_TIMEOUT = 30.0
USER_AGENT = "peerforge-adverge/9.10"
# Local models get a conservative working window regardless of the advertised
# maximum; an unpublished window is assumed to be 4K.
LOCAL_CONTEXT_CEILING = 8192
LOCAL_CONTEXT_UNKNOWN = 4096

LLAMACPP_PORT = 8081

# The engine rows in report order. A row is data, so an operator override is a
# base URL lookup, never a code path.
ENGINE_TARGETS: Tuple[Dict[str, Any], ...] = (
    {
        "engine": "ollama",
        "base_url": "http://127.0.0.1:11434",
        "env": "OLLAMA_BASE_URL",
        "model_paths": ("/api/tags", "/v1/models"),
        "telemetry_path": None,
        "status_path": None,
    },
    {
        "engine": "llamacpp",
        "base_url": "http://127.0.0.1:%d" % LLAMACPP_PORT,
        "env": "LLAMACPP_BASE_URL",
        "model_paths": ("/v1/models",),
        "telemetry_path": None,
        "status_path": None,
    },
    {
        "engine": "vllm",
        "base_url": "http://127.0.0.1:8000",
        "env": "VLLM_BASE_URL",
        "model_paths": ("/v1/models",),
        "telemetry_path": None,
        "status_path": None,
    },
    {
        "engine": "magnitude",
        "base_url": "http://127.0.0.1:10100/inference",
        "env": "MAGNITUDE_BASE_URL",
        "model_paths": ("/v1/models",),
        "telemetry_path": None,
        "status_path": None,
    },
    {
        # Strata is a local OpenAI-compatible gateway whose /v1/models lists
        # only a loaded instance. /api/models lists the library (state is
        # installed/loaded) and /api/serving distinguishes "listening, no model"
        # from "not running". The row is still discovered when no model is
        # loaded; only a loaded model is selectable.
        "engine": "strata",
        "base_url": "http://127.0.0.1:8080",
        "env": "STRATA_BASE_URL",
        "model_paths": ("/v1/models",),
        "telemetry_path": None,
        "status_path": "/api/serving",
        "strata": True,
    },
)

# Extra row, present only when the operator already exports the OpenAI SDK's
# base variable. It is not a sixth default: a variable nobody set must not add a
# row to every report.
OPENAI_COMPATIBLE_TARGET: Dict[str, Any] = {
    "engine": "openai-compatible",
    "base_url": "",
    "env": "OPENAI_BASE_URL",
    "model_paths": ("/v1/models", "/models"),
    "telemetry_path": None,
    "status_path": None,
}

_TELEMETRY_KEYS: Tuple[str, ...] = ("speed", "vram", "ram", "active_requests")


def _check_timeout(timeout: Any) -> float:
    """A positive finite timeout, clamped to the short-read window."""
    try:
        value = float(timeout)
    except (TypeError, ValueError) as exc:
        raise ValueError("timeout must be numeric") from exc
    if value != value or value in (float("inf"), float("-inf")) or value <= 0:
        raise ValueError("timeout must be a positive finite number")
    return max(MIN_TIMEOUT, min(MAX_TIMEOUT, value))


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _normalize_base(value: Any) -> str:
    """One base URL as the report prints it, or ``""`` when it is unusable.

    A local engine is probed at an origin, not at an API path, so a trailing
    ``/v1`` an operator copied from a client setting is folded away before the
    known endpoint paths are appended. Credentials, a query or a fragment are
    refused: they would either leak into a report or change the request.
    """
    text = str(value if value is not None else "").strip()
    if not text:
        return ""
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return ""
    if parts.username or parts.password or parts.query or parts.fragment:
        return ""
    path = parts.path.rstrip("/")
    if path.endswith("/v1"):
        path = path[: -len("/v1")]
    return "%s://%s%s" % (parts.scheme, parts.netloc, path)


def _targets() -> List[Dict[str, Any]]:
    """The rows to probe this call, with the environment applied.

    Read at call time, never at import: a test, a CLI invocation and the console
    can each set a different base URL in the same process.
    """
    rows: List[Dict[str, Any]] = []
    for spec in ENGINE_TARGETS:
        row = dict(spec)
        override = os.environ.get(str(spec["env"]), "").strip()
        base = _normalize_base(override) if override else _normalize_base(spec["base_url"])
        if not base:
            row["base_url"] = ""
            row["_config_error"] = "invalid base URL in %s" % spec["env"]
        else:
            row["base_url"] = base
            row["_config_error"] = None
        rows.append(row)
    extra_env = os.environ.get(str(OPENAI_COMPATIBLE_TARGET["env"]), "").strip()
    if extra_env:
        row = dict(OPENAI_COMPATIBLE_TARGET)
        base = _normalize_base(extra_env)
        row["base_url"] = base
        row["_config_error"] = None if base else "invalid base URL in OPENAI_BASE_URL"
        rows.append(row)
    return rows[:MAX_ENGINES]


def _read_endpoint(base_url: str, path: str, timeout: float) -> Dict[str, Any]:
    """GET one known path and decode a JSON object, or name why it did not.

    The result always has the same four keys so a caller never branches on the
    exception type: ``ok``, ``payload``, ``reason`` and ``url``.
    """
    url = base_url + path
    request = urllib.request.Request(
        url, method="GET",
        headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        return {"url": url, "ok": False, "payload": None,
                "reason": "HTTP %s" % exc.code}
    except (urllib.error.URLError, http.client.HTTPException) as exc:
        detail = getattr(exc, "reason", exc)
        if isinstance(detail, (TimeoutError, socket.timeout)) or \
                "timed out" in str(detail).lower():
            return {"url": url, "ok": False, "payload": None,
                    "reason": "timed out after %.2f s" % timeout}
        return {"url": url, "ok": False, "payload": None,
                "reason": "connection failed: %s" % detail}
    except (TimeoutError, socket.timeout):
        return {"url": url, "ok": False, "payload": None,
                "reason": "timed out after %.2f s" % timeout}
    except OSError as exc:
        return {"url": url, "ok": False, "payload": None,
                "reason": "connection failed: %s" % exc}
    if len(raw) > MAX_BYTES:
        return {"url": url, "ok": False, "payload": None,
                "reason": "response exceeded %d bytes" % MAX_BYTES}
    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return {"url": url, "ok": False, "payload": None,
                "reason": "malformed JSON"}
    if not isinstance(payload, dict):
        return {"url": url, "ok": False, "payload": None,
                "reason": "JSON body is not an object"}
    return {"url": url, "ok": True, "payload": payload, "reason": None}


def _context_of(item: Any) -> Optional[int]:
    """A model's context maximum, or None when the provider did not publish one."""
    if not isinstance(item, dict):
        return None
    meta = item.get("meta") if isinstance(item.get("meta"), dict) else {}
    for value in (item.get("context_window"), item.get("context_length"),
                  item.get("contextMax"), item.get("max_context_length"),
                  item.get("max_model_len"), item.get("max_input_tokens"),
                  item.get("n_ctx"),
                  meta.get("n_ctx"), meta.get("context")):
        if value in (None, ""):
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number > 0:
            return number
    return None


def _model_entries(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Bounded ``{id, context_window}`` rows from the shapes the engines publish."""
    raw: Any = payload.get("data")
    if raw is None:
        raw = payload.get("models")
    if raw is None:
        raw = payload.get("result")
    if isinstance(raw, dict):
        expanded: List[Any] = []
        for ident, value in raw.items():
            item = dict(value) if isinstance(value, dict) else {}
            item.setdefault("id", ident)
            expanded.append(item)
        raw = expanded
    if not isinstance(raw, list):
        return []
    out: List[Dict[str, Any]] = []
    seen: set = set()
    for item in raw:
        if isinstance(item, str):
            ident = item
            source = {}
        elif isinstance(item, dict):
            ident = (item.get("id") or item.get("name") or item.get("model") or "")
            source = item
        else:
            continue
        text = str(ident).strip()
        if not text or text in seen:
            continue
        seen.add(text)
        row: Dict[str, Any] = {"id": text[:200]}
        context = _context_of(source)
        if context:
            row["context_window"] = context
        out.append(row)
    return out


def _model_ids(payload: Dict[str, Any]) -> List[str]:
    """Model ids from the shapes the five engines publish, in their order.

    Ollama's ``/api/tags`` names them ``name``; OpenAI-compatible servers use
    ``data[].id``; a few gateways answer with a ``models`` list or an object
    keyed by id. A row without a usable id is skipped, never printed as ``None``.
    """
    return [row["id"] for row in _model_entries(payload)]


def _strata_entries(library: Any, runtime: Any) -> List[Dict[str, Any]]:
    """Loaded Strata models, with the runtime window when it is published."""
    rows: List[Dict[str, Any]] = []

    def add(ident: Any, context: Any = None) -> None:
        text = str(ident or "").strip()
        if not text:
            return
        row: Dict[str, Any] = {"id": text[:200]}
        if context not in (None, ""):
            try:
                number = int(context)
            except (TypeError, ValueError):
                number = 0
            if number > 0:
                row["context_window"] = number
        rows.append(row)

    if isinstance(library, dict):
        for key in ("loaded", "current"):
            value = library.get(key)
            if isinstance(value, dict):
                add(value.get("id") or value.get("model") or value.get("apiModelId"),
                    value.get("context_length") or value.get("context_window")
                    or value.get("context"))
            elif isinstance(value, str):
                add(value)
        for row in library.get("variants") or []:
            if isinstance(row, dict) and row.get("state") == "loaded":
                add(row.get("id"), row.get("context_length") or row.get("context"))
    if isinstance(runtime, dict):
        rows.extend(_model_entries(runtime))
    # Runtime rows win: they carry the window the instance was actually loaded
    # with, not the model's maximum.
    merged: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        merged[row["id"]] = row
    return list(merged.values())


def _number(value: Any) -> Optional[Any]:
    """A reported number, or ``None``. Booleans are not measurements."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _dig(payload: Any, path: Iterable[str]) -> Any:
    current = payload
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _unavailable_telemetry(reason: str) -> Dict[str, Any]:
    row: Dict[str, Any] = {"available": False, "reason": reason, "source": None}
    row.update({key: None for key in _TELEMETRY_KEYS})
    return row


def _discover_engine(spec: Dict[str, Any], timeout: float) -> Dict[str, Any]:
    """Probe one engine row. Never raises for a network condition."""
    engine = str(spec.get("engine") or "")
    base = str(spec.get("base_url") or "")
    config_error = spec.get("_config_error")
    if not base:
        row = {"engine": engine, "base_url": "", "available": False,
               "models": [], "model_count": 0,
               "telemetry": _unavailable_telemetry(
                   str(config_error or "no base URL to probe"))}
        row["reason"] = str(config_error or "no base URL to probe")
        return row

    entries: List[Dict[str, Any]] = []
    seen: set[str] = set()
    errors: List[str] = []
    any_ok = False
    runtime_payload: Dict[str, Any] = {"data": []}
    for path in spec.get("model_paths") or ():
        probe = _read_endpoint(base, str(path), timeout)
        if probe["ok"]:
            any_ok = True
            runtime_payload = probe["payload"] or {}
            for row in _model_entries(probe["payload"] or {}):
                ident = row["id"]
                if ident not in seen:
                    seen.add(ident)
                    entries.append(row)
        else:
            errors.append("%s: %s" % (path, probe["reason"]))
        if len(entries) >= MAX_MODELS:
            break

    listening = any_ok
    if engine == "ollama":
        # /api/ps is Ollama's only read that names the loaded context; /tags
        # and /v1/models publish no window.
        ps = _read_endpoint(base, "/api/ps", timeout)
        if ps["ok"]:
            for row in _model_entries({"models": (ps["payload"] or {}).get("models") or []}):
                ident = row["id"]
                if ident in seen:
                    entries = [row if existing["id"] == ident else existing
                               for existing in entries]
                else:
                    seen.add(ident)
                    entries.append(row)
    if spec.get("strata"):
        status_path = str(spec.get("status_path") or "/api/serving")
        status = _read_endpoint(base, status_path, timeout)
        if status["ok"]:
            listening = True
            if not (status["payload"] or {}).get("running", False):
                listening = False
        library = _read_endpoint(base, "/api/models", timeout)
        if library["ok"]:
            listening = True
            for row in _strata_entries(library["payload"], runtime_payload):
                ident = row["id"]
                if ident in seen:
                    entries = [row if existing["id"] == ident else existing
                               for existing in entries]
                else:
                    seen.add(ident)
                    entries.append(row)
        else:
            errors.append("/api/models: %s" % library["reason"])

    # The shipped engines publish no telemetry this module reads; keep the
    # field in the report shape with an honest reason rather than an estimate.
    telemetry = _unavailable_telemetry(
        "this engine publishes no telemetry that local discovery reads")
    models = [row["id"] for row in entries[:MAX_MODELS]]
    contexts = {row["id"]: min(int(row["context_window"]), LOCAL_CONTEXT_CEILING)
                for row in entries[:MAX_MODELS] if row.get("context_window")}
    assumed: List[str] = []
    if engine in ("ollama", "llamacpp", "vllm", "strata"):
        for model in models:
            if model not in contexts:
                contexts[model] = LOCAL_CONTEXT_UNKNOWN
                assumed.append(model)
    available = bool(models)
    if available:
        reason = None
    elif listening and spec.get("strata"):
        reason = "API listening; no model installed or loaded"
    else:
        reason = "; ".join(errors)[:MAX_REASON] or "no model list answered"
    return {
        "engine": engine,
        "base_url": base,
        "available": available,
        "listening": listening,
        "reason": reason,
        "models": models,
        "model_count": len(models),
        "model_contexts": contexts,
        "context_assumed": assumed,
        "telemetry": telemetry,
    }


def discover(timeout: float = DEFAULT_TIMEOUT) -> Dict[str, Any]:
    """Probe the known local engines and return one bounded report.

    Pure apart from reading the environment and opening the probes: nothing is
    written, installed or started. ``timeout`` bounds each HTTP request, not the
    scan; the rows are probed concurrently, so a machine with no engines answers
    after about one timeout rather than five.
    """
    limit = _check_timeout(timeout)
    targets = _targets()
    if not targets:
        engines: List[Dict[str, Any]] = []
    else:
        workers = max(1, min(MAX_ENGINES, len(targets)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            engines = list(pool.map(
                lambda spec: _discover_engine(spec, limit), targets))
    return {"engines": engines, "scanned_at": _utc_now()}
