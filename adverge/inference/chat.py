"""One direct model completion over the protocol a provider record declares.

The research loop needed a model for exactly one thing — the synthesis pass that
turns verified claims into prose — and had no way to call one. This module is
that way: it reuses the provider seam's records and credentials, speaks the
three protocols the settings form offers, and classifies every failure so the
caller can fall back to the extractive report instead of failing the run.

It never logs a key, never writes one, and never returns a response body to a
page. `complete()` raises :class:`ChatError` with a stable ``code``:

    no_key          the record needs a key and neither storage nor the env has one
    unknown_protocol the record names a protocol this build cannot speak
    network         DNS, refused connection, timeout, dropped connection
    http            a non-2xx response (``status`` carries the code)
    shape           a response that is not the protocol's completion object
    empty           a completion with no text

The transport retry is the documented one: a dropped keep-alive connection
(``http.client.RemoteDisconnected`` and friends) and a reset socket are the same
transient class and earn the same bounded backoff. A 401/403/404 is not retried.
"""
from __future__ import annotations

import gzip
import http.client
import json
import socket
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Mapping, Optional, Sequence
from urllib.parse import urlsplit

MAX_BYTES = 2 * 1024 * 1024
DEFAULT_TIMEOUT_S = 90
DEFAULT_MAX_TOKENS = 3000
MAX_TRUNCATED_RETRY_TOKENS = 16384
RETRY_ATTEMPTS = 3

# Below this a gzip encoder costs more than the bytes it saves.
COMPRESS_MIN_BYTES = 16 * 1024
# The one endpoint that accepts a gzip request body. A gateway that speaks the
# same wire may not, so the match is on the exact host and path, not the host.
GZIP_ENDPOINTS = {("https", "api.anthropic.com", "/v1/messages")}  # protocol: wire body


class ChatError(RuntimeError):
    """One completion failed; ``code`` is stable and safe to show."""

    def __init__(self, code: str, message: str, *, status: int = 0):
        super().__init__(message)
        self.code = code
        self.status = status


def _join(base: str, suffix: str) -> str:
    return str(base or "").rstrip("/") + "/" + suffix.lstrip("/")


def _is_local_base(base: str) -> bool:
    """True for a loopback endpoint; local engines take JSON from the prompt.

    Strata's JSON response_format runs out of its own output budget and
    answers 502 structured_output_failed; the local engines also need the
    prompt's own format to be honoured. Remote gateways keep the hint (with
    the 400/502 compatibility fallback below).
    """
    try:
        host = (urlsplit(str(base or "")).hostname or "").lower()
    except ValueError:
        return False
    return host in ("localhost", "127.0.0.1", "::1")


def _messages_url(base: str) -> str:
    clean = str(base or "").rstrip("/")
    if clean.endswith("/messages"):
        return clean
    if clean.endswith("/v1"):
        return clean + "/messages"
    return clean + "/v1/messages"


def _headers(protocol: str, api_key: str) -> Dict[str, str]:
    headers = {"Content-Type": "application/json",
               "User-Agent": "peerforge-adverge/9.10"}
    if api_key:
        if protocol == "anthropic-messages":
            headers["x-api-key"] = api_key
            headers["anthropic-version"] = "2023-06-01"
        else:
            headers["Authorization"] = "Bearer %s" % api_key
    return headers


def _wire_body(url: str, body: bytes):
    """The body to send and the headers that describe it.

    Only the Anthropic Messages protocol endpoint accepts a gzip request body. Sending
    it anywhere else turns a working call into a 400, so the allowlist is exact.
    """
    parts = urlsplit(url)
    if (parts.scheme, parts.hostname, parts.path) not in GZIP_ENDPOINTS:
        return body, {}
    if len(body) < COMPRESS_MIN_BYTES:
        return body, {}
    return gzip.compress(body, compresslevel=1, mtime=0), {
        "Content-Encoding": "gzip"}


def _payload(protocol: str, model: str, system: str, prompt: str,
             max_tokens: int, temperature: float,
             json_object: bool = False) -> Dict[str, Any]:
    if protocol in ("openai-chat", ""):
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        body: Dict[str, Any] = {"model": model, "messages": messages,
                                "temperature": temperature,
                                "max_tokens": max_tokens, "stream": False}
        if json_object:
            # A reasoning model spends its output budget before the answer.
            # Constraining the answer to one JSON object is both the shape the
            # caller parses and the shortest path through that budget.
            body["response_format"] = {"type": "json_object"}
        return body
    if protocol == "openai-responses":
        body: Dict[str, Any] = {
            "model": model,
            "input": [{"role": "user", "content": [
                {"type": "input_text", "text": prompt}]}],
            "max_output_tokens": max_tokens,
            "stream": False,
        }
        if system:
            body["instructions"] = system
        return body
    if protocol == "anthropic-messages":
        body = {"model": model, "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": [{"role": "user", "content": prompt}]}
        if system:
            body["system"] = system
        return body
    raise ChatError("unknown_protocol",
                    "provider protocol %r is not one this build speaks" % protocol)


def _text_of(protocol: str, payload: Mapping[str, Any]) -> str:
    if protocol == "anthropic-messages":
        blocks = payload.get("content")
        if isinstance(blocks, list):
            text = "".join(str(block.get("text") or "") for block in blocks
                           if isinstance(block, Mapping))
            if text.strip():
                return text
    if protocol == "openai-responses":
        text = payload.get("output_text")
        if isinstance(text, str) and text.strip():
            return text
        for item in payload.get("output") or []:
            for part in (item.get("content") or []) if isinstance(item, Mapping) else []:
                if isinstance(part, Mapping) and isinstance(part.get("text"), str):
                    return part["text"]
    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        message = choices[0].get("message") if isinstance(choices[0], Mapping) else None
        if isinstance(message, Mapping) and isinstance(message.get("content"), str):
            return message["content"]
        if isinstance(choices[0], Mapping) and isinstance(choices[0].get("text"), str):
            return choices[0]["text"]
    raise ChatError("shape", "the response has no completion text")


def _usage_of(payload: Mapping[str, Any]) -> Dict[str, int]:
    usage = payload.get("usage")
    if not isinstance(usage, Mapping):
        return {"input_tokens": 0, "output_tokens": 0}
    def pick(*names: str) -> int:
        for name in names:
            value = usage.get(name)
            if isinstance(value, int) and value >= 0:
                return value
        return 0
    return {"input_tokens": pick("prompt_tokens", "input_tokens"),
            "output_tokens": pick("completion_tokens", "output_tokens")}


def _lease_for(base: str, timeout: float):
    """The shared GPU lease for a local endpoint, or a null context."""
    import contextlib

    try:
        from scripts import gpu_lease
    except Exception:  # noqa: BLE001 - a checkout may not put scripts on the path
        try:
            import gpu_lease  # type: ignore
        except Exception:
            return contextlib.nullcontext()
    try:
        return gpu_lease.for_url(base, timeout=max(1.0, float(timeout)))
    except Exception as exc:  # noqa: BLE001 - a lease refusal is a network refusal
        if type(exc).__name__ == "LeaseTimeout":
            raise ChatError("network", "GPU lease timeout: %s" % exc) from exc
        return contextlib.nullcontext()


def _local_engine_module():
    """The shared local-llm arbiter client, or None in a tree that lacks it."""
    try:
        from scripts import local_engine  # type: ignore
        return local_engine
    except Exception:  # noqa: BLE001 - a checkout may not put scripts on the path
        try:
            import local_engine  # type: ignore
            return local_engine
        except Exception:
            return None


def _local_prepare(base: str):
    """(module, engine) when ``base`` is a local-llm engine on loopback.

    The HARNESS briefs require the arbiter's ``ensure`` (and ``use`` when the
    record names the other engine) before a session's first request; a model
    that unloaded after an hour of idleness must be primed by ``ensure``, not
    by the request itself. Raises ChatError("local_engine") when the arbiter
    cannot make it ready.
    """
    module = _local_engine_module()
    engine = module.engine_for_url(base) if module is not None else ""
    if not engine:
        return None, ""
    try:
        module.ensure_ready(engine)
    except Exception as exc:  # LocalEngineError or a missing arbiter
        raise ChatError("local_engine", str(exc)) from exc
    return module, engine


def _local_after_failure(module, engine: str, status: int, body: str, sleep) -> bool:
    """The brief's action for one failed local call; True means retry."""
    if not module or not engine:
        return False
    try:
        delay = module.recovery_delay(engine, status, body)
    except Exception as exc:
        raise ChatError("local_engine", str(exc)) from exc
    if delay is None:
        return False
    sleep(delay)
    return True


def complete(record: Mapping[str, Any], prompt: str, **kwargs):
    """One completion under the shared GPU lease when the endpoint is local."""
    base = str(record.get("base_url") or "")
    timeout = float(kwargs.get("timeout", DEFAULT_TIMEOUT_S))
    with _lease_for(base, timeout):
        return _complete(record, prompt, **kwargs)


def _complete(record: Mapping[str, Any], prompt: str, *, system: str = "",
             model: str = "", api_key: str = "",
             max_tokens: int = DEFAULT_MAX_TOKENS,
             temperature: float = 0.1,
             timeout: float = DEFAULT_TIMEOUT_S,
             json_object: bool = False,
             opener: Any = None,
             sleep=time.sleep) -> Dict[str, Any]:
    """One completion. Returns text, usage, model and the protocol used."""
    protocol = str(record.get("api_protocol") or "openai-chat").strip().lower()
    chosen = str(model or record.get("model") or record.get("default_model")
                 or (record.get("models") or [{}])[0].get("id") or "").strip()
    if not chosen:
        raise ChatError("no_model", "the provider record names no model")
    base = str(record.get("base_url") or "")
    if not base:
        raise ChatError("no_endpoint", "the provider record names no base URL")
    local_engine, local_engine_name = _local_prepare(base)
    if protocol == "openai-responses":
        url = _join(base, "responses")
    elif protocol == "anthropic-messages":
        url = _messages_url(base)
    elif protocol in ("openai-chat", ""):
        url = _join(base, "chat/completions")
        protocol = protocol or "openai-chat"
    else:
        raise ChatError("unknown_protocol",
                        "provider protocol %r is not one this build speaks" % protocol)
    wants_json = bool(json_object and protocol == "openai-chat"
                      and not _is_local_base(base))
    body = json.dumps(_payload(protocol, chosen, system, prompt, max_tokens,
                               temperature, wants_json)).encode("utf-8")
    wire_body, wire_headers = _wire_body(url, body)
    headers = _headers(protocol, api_key)
    headers.update(wire_headers)
    request = urllib.request.Request(url, data=wire_body, method="POST",
                                     headers=headers)

    def _retry_truncated(attempt_no: int, budget: int) -> Optional[int]:
        nonlocal body, wire_body, wire_headers, request
        if attempt_no + 1 >= RETRY_ATTEMPTS or budget >= MAX_TRUNCATED_RETRY_TOKENS:
            return None
        new_budget = min(MAX_TRUNCATED_RETRY_TOKENS, max(2048, int(budget) * 2))
        body = json.dumps(_payload(protocol, chosen, system, prompt, new_budget,
                                   temperature, wants_json)).encode("utf-8")
        wire_body, wire_headers = _wire_body(url, body)
        retry_headers = _headers(protocol, api_key)
        retry_headers.update(wire_headers)
        request = urllib.request.Request(url, data=wire_body, method="POST",
                                         headers=retry_headers)
        return new_budget

    last: Optional[Exception] = None
    for attempt in range(RETRY_ATTEMPTS):
        try:
            if opener is not None:
                with opener.open(request, timeout=timeout) as response:
                    raw = response.read(MAX_BYTES + 1)
            else:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ChatError("shape", "the completion is larger than 2 MB")
            try:
                payload = json.loads(raw.decode("utf-8", errors="replace"))
            except ValueError as exc:
                raise ChatError("shape", "the completion is not JSON") from exc
            if not isinstance(payload, Mapping):
                raise ChatError("shape", "the completion is not an object")
            choice = (payload.get("choices") or [{}])[0]
            finish = str(choice.get("finish_reason") or "") if isinstance(
                choice, Mapping) else ""
            try:
                text = _text_of(protocol, payload).strip()
            except ChatError:
                if finish == "length":
                    new_budget = _retry_truncated(attempt, max_tokens)
                    if new_budget is not None:
                        max_tokens = new_budget
                        continue
                    raise ChatError("truncated",
                                    "the model spent its output budget before "
                                    "the answer")
                raise
            if not text:
                if finish == "length":
                    new_budget = _retry_truncated(attempt, max_tokens)
                    if new_budget is not None:
                        max_tokens = new_budget
                        continue
                    raise ChatError("truncated",
                                    "the model spent its output budget before "
                                    "the answer")
                raise ChatError("empty", "the model returned no text")
            return {"text": text, "usage": _usage_of(payload), "model": chosen,
                    "protocol": protocol, "attempts": attempt + 1,
                    "finish_reason": finish}
        except urllib.error.HTTPError as exc:
            if wants_json and exc.code in (400, 502):
                # Some gateways reject `response_format` (400); Stratas
                # returns 502 structured_output_failed when its JSON mode
                # runs out of budget. The prompt already asks for JSON, so
                # retry without the response_format hint instead of failing a
                # synthesis over a compatibility/budget flag.
                retry_compat = exc.code == 400
                if exc.code == 502:
                    try:
                        error_body = exc.read(4096).decode("utf-8", "replace")
                    except Exception:
                        error_body = ""
                    retry_compat = ("structured_output" in error_body.lower()
                                    or "structured output" in error_body.lower())
                if retry_compat:
                    wants_json = False
                    body = json.dumps(_payload(protocol, chosen, system, prompt,
                                               max_tokens, temperature,
                                               False)).encode("utf-8")
                    retry_body, retry_extra = _wire_body(url, body)
                    retry_headers = _headers(protocol, api_key)
                    retry_headers.update(retry_extra)
                    request = urllib.request.Request(url, data=retry_body,
                                                     method="POST",
                                                     headers=retry_headers)
                    continue
            if local_engine_name and attempt + 1 < RETRY_ATTEMPTS:
                try:
                    error_body = exc.read(4096).decode("utf-8", "replace")
                except Exception:
                    error_body = ""
                if _local_after_failure(local_engine, local_engine_name,
                                        int(exc.code or 0), error_body, sleep):
                    continue
            if exc.code in (408, 429) and attempt + 1 < RETRY_ATTEMPTS:
                last = exc
                sleep(min(20.0, 2 ** attempt))
                continue
            raise ChatError("http", "HTTP %s from %s" % (exc.code, url),
                            status=int(exc.code or 0)) from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError,
                http.client.HTTPException) as exc:
            # A dropped keep-alive connection is not a URLError; it is the same
            # transient class as a reset socket and earns the same retry.
            last = exc
            if local_engine_name and attempt + 1 < RETRY_ATTEMPTS:
                if _local_after_failure(local_engine, local_engine_name, 0, "", sleep):
                    continue
            if attempt + 1 < RETRY_ATTEMPTS:
                sleep(min(20.0, 2 ** attempt))
                continue
            reason = getattr(exc, "reason", exc)
            code = "network"
            if isinstance(reason, (TimeoutError, socket.timeout)) or isinstance(
                    exc, (TimeoutError, socket.timeout)):
                code = "network"
            raise ChatError(code, "could not reach %s: %s" % (url, reason)) from exc
    raise ChatError("network", "no attempt reached %s: %s" % (url, last))


def messages_for(prompt: str, system: str = "") -> Sequence[Mapping[str, str]]:
    """The shape a caller can log without exposing a key."""
    rows = []
    if system:
        rows.append({"role": "system", "chars": len(system)})
    rows.append({"role": "user", "chars": len(prompt)})
    return rows
