"""Provider-backed critic lanes for the adversarial review gate.

Critic lanes are resolved through the product's existing provider seam (saved
provider records, harness mappings, the shipped local-model policy and the
operator's stored credentials/environment file).  ``--critic lane=COMMAND``
remains an explicit override; no external harness is required for a
nominal-user install.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple
from urllib.parse import urlsplit

from . import review as _review

DEFAULT_TIMEOUT = 120.0
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
LANE_MAX_TOKENS = 2600
LANE_MAX_TOKENS_CEILING = 16384
SYSTEM_PROMPT = (
    "You are a rigorous read-only adversarial code reviewer. "
    "Return only one JSON object matching the requested lane schema."
)
_LOOPBACK = {"localhost", "127.0.0.1", "::1", "[::1]"}


def _store():
    from adverge.routing import provider_store
    return provider_store


def _load_secrets() -> List[str]:
    """Load the operator's shared/provider env files into this process.

    A system unit exports ``EnvironmentFile=`` before Python starts; a CLI
    invocation or a service without that directive still reads the same
    ``~/.config/peerforge/secrets.env`` (or ``$PEERFORGE_SECRETS``).  A broken
    explicit path falls back to the standard home file so one stale variable
    cannot silently disable every configured provider.  ``/etc/peerforge/
    secrets.env`` is the shared system file documented for service installs.
    """
    applied: List[str] = []
    try:
        from adverge.security import secrets_store
    except Exception:  # noqa: BLE001 - provider seam can still work with env only
        return applied
    try:
        applied.extend(secrets_store.load_env_file())
    except Exception:  # noqa: BLE001 - explicit path may point inside a checkout
        try:
            home_file = secrets_store.home() / secrets_store.SECRETS_NAME
            if home_file.is_file():
                applied.extend(secrets_store.load_env_file(home_file))
        except Exception:  # noqa: BLE001
            pass
    try:
        system_file = Path("/etc/peerforge/secrets.env")
        if system_file.is_file():
            applied.extend(secrets_store.load_env_file(system_file))
    except Exception:  # noqa: BLE001 - optional/unreadable system file
        pass
    return applied


def _env_value(name: str) -> str:
    """Resolve one key from the process env, then the operator's env file."""
    env = str(name or "").strip()
    if not env:
        return ""
    value = str(os.environ.get(env, "") or "")
    if value:
        return value
    try:
        from adverge.security import secrets_store
        return str(secrets_store.secret(env) or "")
    except Exception:  # noqa: BLE001
        return ""


def _state_roots() -> List[Optional[Path]]:
    """Roots to inspect: active state, canonical product state, legacy dirs.

    Provider records normally live in the active state root.  A service started
    with ``ADVERGE_STATE_DIR`` set to a task root, or an install upgraded from a
    build whose package slug differed, can still have the operator's configured
    records in the canonical per-product directory.  Reading that directory as a
    fallback makes the configured provider reachable without moving state.
    """
    roots: List[Optional[Path]] = [None]
    try:
        from adverge.security import secrets_store
        current = secrets_store.state_dir()
        candidates = [secrets_store.home() / secrets_store.STATE_NAME /
                      secrets_store.product()]
        for legacy in getattr(secrets_store, "LEGACY_SLUGS", ()) or ():
            candidates.append(secrets_store.home() / secrets_store.STATE_NAME / legacy)
        for candidate in candidates:
            if candidate.is_dir() and candidate != current and candidate not in roots:
                roots.append(candidate)
    except Exception:  # noqa: BLE001 - fall back to the active store only
        pass
    return roots


def _rows(effective: bool = True):
    """Provider rows for the active state, with configured user rows first."""
    store = _store()
    current: List[Dict[str, Any]] = []
    try:
        fn = getattr(store, "effective_records" if effective else "records", None)
        if not callable(fn):
            fn = getattr(store, "records", None)
        rows = fn() if callable(fn) else []
        if rows:
            current = [dict(row) for row in rows if isinstance(row, Mapping)]
    except Exception:  # noqa: BLE001 - fail closed with an empty route list
        current = []

    def is_policy(row: Mapping[str, Any]) -> bool:
        return str(row.get("source") or "") == "policy"

    saved = [row for row in current if not is_policy(row)]
    policy = [row for row in current if is_policy(row)]
    ordered: List[Dict[str, Any]] = []
    seen_ids = set()

    def push(row: Mapping[str, Any], root: Optional[Path] = None) -> None:
        if not isinstance(row, Mapping):
            return
        item = dict(row)
        ident = str(item.get("id") or "")
        if ident and ident in seen_ids:
            return
        if root is not None:
            item["_state_root"] = str(root)
        if ident:
            seen_ids.add(ident)
        ordered.append(item)

    for row in saved:
        push(row)
    if effective:
        records_fn = getattr(store, "records", None)
        if callable(records_fn):
            for root in _state_roots()[1:]:
                try:
                    more = records_fn(root=root)
                except Exception:  # noqa: BLE001 - root is optional
                    continue
                for row in more or []:
                    if isinstance(row, Mapping) and not is_policy(row):
                        push(row, root=root)
        for row in policy:
            push(row)
    if not ordered:
        for row in current:
            push(row)
    return ordered


def _mappings() -> Dict[str, Any]:
    store = _store()
    merged: Dict[str, Any] = {}
    try:
        rows = store.load_mappings()
        if isinstance(rows, Mapping):
            merged.update(rows)
    except Exception:  # noqa: BLE001
        pass
    for root in _state_roots()[1:]:
        try:
            rows = store.load_mappings(root=root)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(rows, Mapping):
            for key, value in rows.items():
                merged.setdefault(key, value)
    return merged


def _key(record: Mapping[str, Any]) -> str:
    """Resolve the record's credential without ever logging the value."""
    rid = str(record.get("id") or "")
    root = record.get("_state_root")
    kwargs = {"root": root} if root else {}
    store = _store()
    credential_value = getattr(store, "credential_value", None)
    if callable(credential_value) and rid:
        try:
            value = credential_value(rid, **kwargs)
            if value:
                return str(value)
        except Exception:  # noqa: BLE001 - fall through to other sources
            pass
    resolve_agent_key = getattr(store, "resolve_agent_key", None)
    if callable(resolve_agent_key):
        try:
            value = resolve_agent_key(dict(record), **kwargs)
            if value:
                return str(value)
        except Exception:  # noqa: BLE001
            pass
    env = str(record.get("api_key_env") or "").strip()
    if env:
        credential_for_env = getattr(store, "credential_value_for_env", None)
        if callable(credential_for_env):
            try:
                value = credential_for_env(env, **kwargs)
                if value:
                    return str(value)
            except Exception:  # noqa: BLE001
                pass
        value = _env_value(env)
        if value:
            return value
    return ""


def _model(record: Mapping[str, Any]) -> str:
    model = str(record.get("model") or record.get("default_model") or "").strip()
    if model:
        return model
    for item in record.get("models") or []:
        if isinstance(item, Mapping) and str(item.get("id") or "").strip():
            return str(item["id"])
        if isinstance(item, str) and item.strip():
            return item.strip()
    return ""


def _usable(record: Mapping[str, Any]) -> bool:
    if not str(record.get("base_url") or "").strip() or not _model(record):
        return False
    required = record.get("key_required")
    if required is None:
        required = bool(str(record.get("api_key_env") or "").strip())
    return not (required and not _key(record))


def _active_policy_id() -> str:
    try:
        path = getattr(_store(), "POLICY_FILE", None)
        if not path:
            return ""
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        active = payload.get("active") if isinstance(payload, Mapping) else {}
        return str((active or {}).get("engine") or "")
    except Exception:  # noqa: BLE001
        return ""


def _policy_keyed(row: Mapping[str, Any]) -> bool:
    return bool(_key(row))


def _ordered_records(records, mappings: Mapping[str, Any]):
    """Usable routes in configured order, never re-sorted alphabetically.

    Priority is the explicit ``adversarial``/``workflow`` binding, then the
    operator's other harness bindings, then saved records, then the policy's
    active engine and remaining policy rows.  The old rank sort put the active
    policy first and broke ties by provider id, so a configured DeepSeek route
    could lose to an unrelated provider whose name sorted earlier.
    """
    by_id = {str(row.get("id") or ""): row for row in records}
    ordered: List[Dict[str, Any]] = []
    seen = set()

    def add(row, model_override=""):
        if not isinstance(row, Mapping):
            return
        row = dict(row)
        if model_override:
            row["model"] = model_override
        if not _usable(row):
            return
        key = (str(row.get("id") or ""), _model(row), str(row.get("base_url") or ""))
        if key in seen:
            return
        seen.add(key)
        ordered.append(row)

    explicit = ("adversarial", "workflow")
    for harness in explicit:
        mapping = mappings.get(harness)
        if isinstance(mapping, Mapping) and mapping.get("enabled", True) is not False:
            row = by_id.get(str(mapping.get("provider_id") or ""))
            if row:
                add(row, str(mapping.get("model_id") or ""))
    for harness in sorted(mappings):
        if harness in explicit:
            continue
        mapping = mappings.get(harness)
        if isinstance(mapping, Mapping) and mapping.get("enabled", True) is not False:
            row = by_id.get(str(mapping.get("provider_id") or ""))
            if row:
                add(row, str(mapping.get("model_id") or ""))

    # Saved/configured records come before packaged defaults.  A saved record's
    # source is ui/cli/repair/config; policy rows are labelled ``policy``.
    saved = [row for row in records if str(row.get("source") or "") != "policy"]
    for row in saved:
        add(row)
    active_id = _active_policy_id()
    policy_rows = [row for row in records if str(row.get("source") or "") == "policy"]
    if active_id:
        row = by_id.get(active_id)
        if row is not None and str(row.get("source") or "") == "policy":
            add(row)
    # Prefer policy rows that actually have credentials before unkeyed locals.
    keyed = [row for row in policy_rows if _policy_keyed(row)]
    unkeyed = [row for row in policy_rows if row not in keyed]
    for row in keyed + unkeyed:
        add(row)
    for row in records:
        add(row)
    return ordered


def select_routes(*, saved_only: bool = False) -> List[Dict[str, Any]]:
    """All usable provider routes in priority order (primary first)."""
    _load_secrets()
    records = _rows(effective=not saved_only)
    if not records:
        return []
    return _ordered_records(records, _mappings())


def select_route(*, saved_only: bool = False) -> Optional[Dict[str, Any]]:
    routes = select_routes(saved_only=saved_only)
    return routes[0] if routes else None


def _normalized_base(record: Mapping[str, Any]) -> str:
    base = str(record.get("base_url") or "").strip().rstrip("/")
    protocol = str(record.get("api_protocol") or "openai-chat").strip().lower()
    if protocol == "anthropic-messages":
        return base[:-len("/messages")] if base.endswith("/messages") else base
    if protocol == "openai-responses":
        if base.endswith("/responses"):
            return base[:-len("/responses")]
        return base if re.search(r"/v\d+$", base) else base + "/v1"
    if base.endswith("/chat/completions"):
        return base[:-len("/chat/completions")]
    return base if re.search(r"/v\d+$", base) else base + "/v1"


def _is_loopback(base: str) -> bool:
    try:
        return (urlsplit(str(base or "")).hostname or "").lower() in _LOOPBACK
    except ValueError:
        return False


def _extract_text(protocol: str, payload: Mapping[str, Any]) -> str:
    if protocol == "anthropic-messages":
        blocks = payload.get("content")
        if isinstance(blocks, list):
            return "".join(str(block.get("text") or "") for block in blocks
                           if isinstance(block, Mapping)).strip()
    if protocol == "openai-responses":
        text = payload.get("output_text")
        if isinstance(text, str) and text.strip():
            return text.strip()
        parts = []
        for item in payload.get("output") or []:
            for part in (item.get("content") or []) if isinstance(item, Mapping) else []:
                if isinstance(part, Mapping) and isinstance(part.get("text"), str):
                    parts.append(part["text"])
        return "".join(parts).strip()
    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0] if isinstance(choices[0], Mapping) else {}
        message = first.get("message") if isinstance(first.get("message"), Mapping) else {}
        content = message.get("content")
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            return "".join(str(part.get("text") or "") for part in content
                           if isinstance(part, Mapping)).strip()
        if isinstance(first.get("text"), str):
            return first["text"].strip()
    raise RuntimeError("provider response had no completion text")


def _post_json(url: str, body: Mapping[str, Any], headers: Mapping[str, str],
               timeout: float, *, allow_format_retry: bool = False) -> Any:
    payload = dict(body)
    while True:
        request = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers=dict(headers), method="POST")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
            break
        except urllib.error.HTTPError as exc:
            if (allow_format_retry and exc.code in (400, 422)
                    and "response_format" in payload):
                payload.pop("response_format", None)
                allow_format_retry = False
                continue
            raise RuntimeError("provider request failed: %s" % exc) from exc
        except Exception as exc:  # noqa: BLE001 - fail closed with bounded reason
            raise RuntimeError("provider request failed: %s" % exc) from exc
    if len(raw) > MAX_RESPONSE_BYTES:
        raise RuntimeError("provider response exceeded the bounded size")
    try:
        decoded = json.loads(raw.decode("utf-8", "replace"))
    except ValueError as exc:
        raise RuntimeError("provider response was not JSON") from exc
    if not isinstance(decoded, Mapping):
        raise RuntimeError("provider response was not an object")
    return decoded


def _response_truncated(protocol: str, payload: Mapping[str, Any]) -> bool:
    """True when a provider response stopped before the answer completed."""
    if protocol == "anthropic-messages":
        return str(payload.get("stop_reason") or "") == "max_tokens"
    if protocol == "openai-responses":
        details = payload.get("incomplete_details")
        details = details if isinstance(details, Mapping) else {}
        return (str(payload.get("status") or "") == "incomplete"
                or str(details.get("reason") or "") == "max_output_tokens")
    choices = payload.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], Mapping):
        return str(choices[0].get("finish_reason") or "") == "length"
    return False


def _valid_json_object(text: Any) -> bool:
    raw = str(text or "").strip()
    if not raw:
        return False
    if raw.startswith("```"):
        lines = raw.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw = "\n".join(lines).strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        return False
    try:
        return isinstance(json.loads(raw[start:end + 1]), dict)
    except (ValueError, TypeError):
        return False


def _direct_completion(record: Mapping[str, Any], prompt: str, *, timeout: float,
                       max_tokens: int, temperature: float) -> str:
    protocol = str(record.get("api_protocol") or "openai-chat").strip().lower()
    base = _normalized_base(record)
    key = _key(record)
    model = _model(record)
    if not model:
        raise RuntimeError("provider record names no model")
    headers = {"Content-Type": "application/json", "User-Agent": "peerforge-adversarial/1"}
    budget = max(1, int(max_tokens or LANE_MAX_TOKENS))
    deadline = time.monotonic() + float(timeout)
    attempts = 0
    current_prompt = prompt
    current_temperature = temperature
    while attempts < 5:
        attempts += 1
        remaining = max(1.0, deadline - time.monotonic())
        if protocol in ("openai-chat", ""):
            url = base + "/chat/completions"
            if key:
                headers["Authorization"] = "Bearer %s" % key
            body: Dict[str, Any] = {"model": model, "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": current_prompt}],
                "temperature": current_temperature, "max_tokens": budget,
                "stream": False}
            if not _is_loopback(base):
                body["response_format"] = {"type": "json_object"}
            payload = _post_json(url, body, headers, remaining,
                                 allow_format_retry=not _is_loopback(base))
        elif protocol == "openai-responses":
            url = base + "/responses"
            if key:
                headers["Authorization"] = "Bearer %s" % key
            body = {"model": model, "input": [{"role": "user", "content": [
                {"type": "input_text", "text": current_prompt}]}],
                "instructions": SYSTEM_PROMPT,
                "max_output_tokens": budget, "stream": False}
            payload = _post_json(url, body, headers, remaining)
        elif protocol == "anthropic-messages":
            url = base + "/v1/messages" if not base.endswith("/v1") else base + "/messages"
            if key:
                headers["x-api-key"] = key
                headers["anthropic-version"] = "2023-06-01"
            body = {"model": model, "max_tokens": budget,
                    "temperature": current_temperature, "system": SYSTEM_PROMPT,
                    "messages": [{"role": "user", "content": current_prompt}]}
            payload = _post_json(url, body, headers, remaining)
        else:
            raise RuntimeError("provider protocol %r is not supported" % protocol)
        text = _extract_text(protocol, payload)
        if (_response_truncated(protocol, payload)
                and budget < LANE_MAX_TOKENS_CEILING
                and time.monotonic() < deadline - 1.0):
            budget = min(LANE_MAX_TOKENS_CEILING, budget * 2)
            continue
        if (text and not _valid_json_object(text) and attempts < 5
                and time.monotonic() < deadline - 1.0):
            budget = min(LANE_MAX_TOKENS_CEILING, budget * 2)
            current_temperature = min(0.5, 0.1 * attempts)
            if attempts == 2:
                current_prompt = (
                    prompt + "\n\nYour previous reply was not a valid JSON "
                    "object. Return ONLY one JSON object matching the lane "
                    "schema: no prose, no markdown fences.")
            continue
        return text


def _complete(record: Mapping[str, Any], prompt: str, timeout: float) -> str:
    record = dict(record)
    record["base_url"] = _normalized_base(record)
    key = _key(record)
    model = _model(record)
    deadline = time.monotonic() + float(timeout)
    try:
        from adverge.inference import chat
    except Exception:
        chat = None
    if chat is not None:
        budget = LANE_MAX_TOKENS
        try:
            attempts = 0
            current_prompt = prompt
            current_temperature = 0.0
            while attempts < 5:
                attempts += 1
                remaining = max(1.0, deadline - time.monotonic())
                result = chat.complete(
                    record, current_prompt, model=model, api_key=key,
                    system=SYSTEM_PROMPT,
                    max_tokens=budget, temperature=current_temperature,
                    json_object=True, timeout=remaining)
                finish = str(result.get("finish_reason") or "") if isinstance(result, Mapping) else ""
                text = (str(result.get("text") or "") if isinstance(result, Mapping)
                        else str(result or "")).strip()
                can_retry = (finish == "length" and text
                             and budget < LANE_MAX_TOKENS_CEILING
                             and time.monotonic() < deadline - 1.0)
                if can_retry:
                    budget = min(LANE_MAX_TOKENS_CEILING, budget * 2)
                    continue
                if (text and not _valid_json_object(text) and attempts < 5
                        and time.monotonic() < deadline - 1.0):
                    budget = min(LANE_MAX_TOKENS_CEILING, budget * 2)
                    current_temperature = min(0.5, 0.1 * attempts)
                    if attempts == 2:
                        current_prompt = (
                            prompt + "\n\nYour previous reply was not a valid "
                            "JSON object. Return ONLY one JSON object matching "
                            "the lane schema: no prose, no markdown fences.")
                    continue
                if text:
                    return text
                break
        except Exception as exc:  # noqa: BLE001 - fall back to direct HTTP
            last_chat_error = exc
    remaining = max(1.0, deadline - time.monotonic())
    try:
        return _direct_completion(record, prompt, timeout=remaining,
                                  max_tokens=LANE_MAX_TOKENS_CEILING, temperature=0.0)
    except Exception as exc:
        if "last_chat_error" in locals():
            raise RuntimeError("provider completion failed: %s; direct transport: %s"
                               % (last_chat_error, exc)) from exc
        raise


def _route_info(route: Mapping[str, Any]) -> Dict[str, Any]:
    return {"provider_id": str(route.get("id") or ""),
            "model": _model(route),
            "source": str(route.get("source") or "")}


def build_provider_invoke(*, saved_only: bool = False,
                          timeout: float = DEFAULT_TIMEOUT
                          ) -> Tuple[Optional[Callable[[str, str, Dict[str, Any]], str]],
                                     Dict[str, Dict[str, str]], Dict[str, Any]]:
    """Return ``(invoke, critic_identities, info)`` for configured providers.

    Every lane receives a fresh session identity.  The route order honours the
    operator's mappings and saved records; if the primary route is unavailable
    (for example an idle local engine), the invoke tries the remaining usable
    routes with their own credentials before failing closed.  When no usable
    provider is configured, ``invoke`` is ``None``.
    """
    routes = select_routes(saved_only=saved_only)
    if not routes:
        return None, {}, {"available": False, "reason": "no usable provider record configured"}
    primary = routes[0]
    provider_id = str(primary.get("id") or "")
    model = _model(primary)
    info = {"available": True, "provider_id": provider_id, "model": model,
            "source": str(primary.get("source") or ""),
            "candidates": [_route_info(route) for route in routes]}

    def invoke(lane_id: str, prompt: str, context: Mapping[str, Any]) -> str:
        deadline = time.monotonic() + float(context.get("timeout") or timeout)
        errors: List[str] = []
        for route in routes:
            remaining = max(1.0, deadline - time.monotonic())
            try:
                return _complete(route, prompt, remaining)
            except Exception as exc:  # noqa: BLE001 - try the next configured route
                errors.append("%s: %s" % (route.get("id") or "provider", exc))
        raise RuntimeError("all provider routes failed: %s" % " | ".join(errors))

    identities = {
        str(lane["id"]): {
            "harness": "provider:%s" % provider_id,
            "model": model,
            "session": "adversarial-%s-%s" % (lane["id"], uuid.uuid4().hex[:10]),
        }
        for lane in _review.LANES
    }
    return invoke, identities, info
