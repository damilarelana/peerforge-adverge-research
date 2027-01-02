#!/usr/bin/env python3
"""OpenAI-compatible shim and the Connections page's one read (P2/P3).

The console already has provider records, a model list and a direct completion
seam (`adverge.inference.chat`). This module exposes that seam at the path an
OpenAI client already speaks:

    GET  /api/v3/models
    POST /api/v3/chat/completions
    GET  /api/v3/connections

It is a *direct model call*, not an AC run: it does not dispatch a mode, write a
chain, or pretend the gates ran. That is why the page says so and why the route
returns the upstream's finish reason and usage unchanged.

No key is ever returned by `/api/v3/connections` or `/api/v3/models`; the
completion handler resolves the record's key from the same store/environment the
runner uses and keeps it server-side.
"""
from __future__ import annotations

import os
import time
import uuid
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from adverge.hardware_envelope import present as hardware_present
from adverge.inference import chat
from adverge.routing import provider_store


def _ok(payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    return 200, {"status": 200, "payload": payload}


def _error(status: int, message: str, *, code: str,
           kind: str = "invalid_request_error") -> Tuple[int, Dict[str, Any]]:
    """OpenAI's error envelope; no path and no key crosses it."""
    return status, {"error": {"message": message, "type": kind, "code": code}}


def _model_ids(record: Mapping[str, Any]) -> List[str]:
    rows = record.get("models") or []
    if isinstance(rows, str):
        return [rows]
    out: List[str] = []
    for item in rows:
        if isinstance(item, Mapping):
            value = item.get("id") or item.get("model")
        else:
            value = item
        text = str(value or "").strip()
        if text and text not in out:
            out.append(text)
    default = str(record.get("model") or record.get("default_model") or "").strip()
    if default and default not in out:
        out.append(default)
    return out


def _model_rows() -> List[Dict[str, Any]]:
    """One OpenAI-shaped row per model a provider record names."""
    rows: List[Dict[str, Any]] = []
    seen: set[str] = set()
    try:
        records = provider_store.view_records()
        if not records:
            # A fresh install has no saved records; the packaged policy rows
            # are still routable and must appear here, not read as "no model".
            records = provider_store.view_effective_records()
    except provider_store.RecordError:
        return rows
    for record in records:
        provider_id = str(record.get("id") or "")
        for ident in _model_ids(record):
            if ident in seen:
                continue
            seen.add(ident)
            rows.append({
                "id": ident,
                "object": "model",
                "owned_by": provider_id,
                "provider_id": provider_id,
                "label": str(record.get("display_name") or provider_id or ident),
                "base_url": str(record.get("base_url") or ""),
            })
    return rows


def _resolve(model: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """The provider record for `model`, and the model id to send to it.

    Exact model ids win. `provider/model` is accepted as a disambiguator; a
    provider record's default model is the last chance. Unknown is `(None, id)`.
    """
    wanted = str(model or "").strip()
    if not wanted:
        return None, wanted
    try:
        records = provider_store.view_records()
        if not records:
            records = provider_store.view_effective_records()
    except provider_store.RecordError:
        return None, wanted
    default_matches: List[Tuple[Dict[str, Any], str]] = []
    for record in records:
        ids = _model_ids(record)
        if wanted in ids:
            return record, wanted
        default = str(record.get("model") or record.get("default_model") or "").strip()
        if default and wanted == default:
            default_matches.append((record, default))
        if "/" in wanted:
            provider, name = wanted.split("/", 1)
            if provider == str(record.get("id") or "") and name in ids:
                return record, name
    return (default_matches[0] if default_matches else (None, wanted))


def _messages_parts(messages: Any) -> Tuple[str, str]:
    """(system, prompt) from an OpenAI messages array.

    This shim is a completion seam, not a conversation store. A multi-turn
    history is flattened in order so the model still sees it; the roles are
    preserved as labels rather than silently dropped.
    """
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list")
    system: List[str] = []
    turns: List[str] = []
    for message in messages:
        if not isinstance(message, Mapping):
            raise ValueError("each message must be an object")
        role = str(message.get("role") or "user").strip() or "user"
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(
                str(part.get("text") or "") if isinstance(part, Mapping) else str(part)
                for part in content)
        text = str(content if content is not None else "").strip()
        if not text:
            continue
        if role == "system":
            system.append(text)
        elif role == "user" and not turns:
            turns.append(text)
        else:
            turns.append("%s: %s" % (role, text))
    if not turns:
        raise ValueError("messages must contain a non-empty user message")
    return "\n\n".join(system), "\n\n".join(turns)


def _api_key(record: Mapping[str, Any]) -> str:
    ident = str(record.get("id") or "")
    try:
        stored = provider_store.credential_value(ident)
    except provider_store.RecordError:
        stored = ""
    if stored:
        return stored
    env = str(record.get("api_key_env") or "")
    return os.environ.get(env, "") if env else ""


def h_models(_body):
    """The OpenAI model list: provider records, de-duplicated by model id."""
    return _ok({"object": "list", "data": _model_rows()})


def _openai_usage(raw: Any) -> Dict[str, int]:
    """Normalise the usage keys an OpenAI client expects.

    The seam passes the upstream's usage unchanged; several providers publish
    `input_tokens`/`output_tokens` instead of `prompt_tokens`/
    `completion_tokens`. The shim's contract is the OpenAI envelope, so the
    three standard keys are named here and the raw detail is not invented.
    """
    if not isinstance(raw, Mapping):
        return {}
    prompt = raw.get("prompt_tokens", raw.get("input_tokens"))
    completion = raw.get("completion_tokens", raw.get("output_tokens"))
    total = raw.get("total_tokens")
    out: Dict[str, int] = {}
    if isinstance(prompt, (int, float)):
        out["prompt_tokens"] = int(prompt)
    if isinstance(completion, (int, float)):
        out["completion_tokens"] = int(completion)
    if isinstance(total, (int, float)):
        out["total_tokens"] = int(total)
    elif "prompt_tokens" in out and "completion_tokens" in out:
        out["total_tokens"] = out["prompt_tokens"] + out["completion_tokens"]
    return out


def h_chat_completions(body):
    """One direct completion in the OpenAI chat-completions envelope."""
    if not isinstance(body, Mapping):
        return _error(400, "the request body must be a JSON object", code="bad_body")
    model = str(body.get("model") or "").strip()
    if not model:
        return _error(400, "model is required", code="model_required")
    try:
        system, prompt = _messages_parts(body.get("messages"))
    except ValueError as exc:
        return _error(400, str(exc), code="bad_messages")
    record, chosen = _resolve(model)
    if record is None:
        return _error(404, "no provider record carries model %s" % model,
                      code="model_not_found")
    try:
        max_tokens = int(body.get("max_tokens") or 1024)
    except (TypeError, ValueError):
        return _error(400, "max_tokens must be an integer", code="bad_max_tokens")
    try:
        temperature = float(body.get("temperature", 0.1))
    except (TypeError, ValueError):
        return _error(400, "temperature must be a number", code="bad_temperature")
    if max_tokens < 1 or max_tokens > 8192:
        return _error(400, "max_tokens must be between 1 and 8192",
                      code="bad_max_tokens")
    try:
        result = chat.complete(
            record, prompt, system=system, model=chosen,
            api_key=_api_key(record), max_tokens=max_tokens,
            temperature=temperature)
    except chat.ChatError as exc:
        if exc.code in ("no_key", "no_model", "no_endpoint", "unknown_protocol"):
            return _error(400, str(exc), code=exc.code, kind="configuration_error")
        return _error(502, str(exc), code=exc.code, kind="upstream_error")
    usage = _openai_usage(result.get("usage"))
    return _ok({
        "id": "chatcmpl-%s" % uuid.uuid4().hex,
        "object": "chat.completion",
        "created": int(time.time()),
        "model": str(result.get("model") or chosen),
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": str(result.get("text") or "")},
            "finish_reason": str(result.get("finish_reason") or "stop"),
        }],
        "usage": dict(usage),
    })


def _command_of(spec: Any) -> str:
    command = getattr(spec, "command", "")
    if isinstance(command, (list, tuple)):
        return " ".join(str(part) for part in command)
    return str(command or "")


def _config_paths() -> Dict[str, str]:
    from adverge.config.loader import default_config_path
    from adverge.paths import checkout_root

    paths = {
        "providers": str(provider_store.state_dir() / provider_store.RECORDS_FILE),
        "config": str(default_config_path()),
        "agents": str(checkout_root() / "agents.yaml"),
    }
    return paths


def _harness_rows() -> List[Dict[str, Any]]:
    """The roster, its command, its route and its key presence — never a key."""
    from adverge.agents.registry import load_registry
    from adverge.config.loader import load_global_config

    try:
        from providers_routes import route_rows
    except ImportError:  # package import
        from gui.backend.providers_routes import route_rows

    config = load_global_config() or {}
    registry = load_registry(config)
    routes = route_rows()
    rows: List[Dict[str, Any]] = []
    for harness, route in routes.items():
        spec = registry.get(harness)
        spec_row = spec.to_dict() if spec is not None else {}
        api_key_env = str(spec_row.get("api_key_env") or "")
        key_present = None
        if api_key_env:
            try:
                from adverge.security import secrets_store
                key_present = bool(secrets_store.retrieval_secret(api_key_env))
            except Exception:  # noqa: BLE001
                key_present = bool(os.environ.get(api_key_env))
        rows.append({
            "id": harness,
            "harness": str(spec_row.get("harness") or harness),
            "declared": bool(route.get("declared")),
            "available": bool(spec_row.get("available", False)) if spec else False,
            "command": _command_of(spec) if spec is not None else "",
            "command_env": str(spec_row.get("command_env") or ""),
            "api_key_env": api_key_env,
            "key_present": key_present,
            "provider_id": str(route.get("provider_id") or ""),
            "provider": str(route.get("provider") or ""),
            "model": str(route.get("route_model") or ""),
            "models": list(route.get("models") or []),
            "schedulable": bool(route.get("schedulable")),
            "last_error": route.get("last_error"),
        })
    return rows


def h_connections(_body):
    """The one read behind `gui/frontend/connections.html`.

    The page gets the shim paths, the harness rows, the model menu and the
    three files an operator may need to open. It never gets a credential.
    """
    try:
        models = _model_rows()
    except Exception:  # noqa: BLE001 - a page read must not blank the page
        models = []
    try:
        harnesses = _harness_rows()
    except Exception as exc:  # noqa: BLE001 - name the failure, do not invent rows
        return _ok({"shim": {"base_path": "/api/v3"}, "harnesses": [],
                    "models": models, "config": _config_paths(),
                    "hardware": hardware_present(),
                    "error": "harness rows unavailable: %s" % exc})
    return _ok({
        "shim": {
            "base_path": "/api/v3",
            "chat": "/api/v3/chat/completions",
            "models": "/api/v3/models",
            "protocol": "openai-chat",
        },
        "harnesses": harnesses,
        "models": models,
        "hardware": hardware_present(),
        "config": _config_paths(),
        "notes": [
            "A completion through this path is a direct model call, not an AC run.",
            "The key is resolved server-side; this page never displays it.",
            "A harness command is the one agents.yaml declares, not a guessed flag.",
        ],
    })


ROUTES_EXTENSION = {
    "connections/models": {
        "method": "GET", "path": "/api/v3/models", "handler": h_models,
    },
    "connections/chat": {
        "method": "POST", "path": "/api/v3/chat/completions",
        "handler": h_chat_completions,
    },
    "connections/page": {
        "method": "GET", "path": "/api/v3/connections", "handler": h_connections,
    },
}
