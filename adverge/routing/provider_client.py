"""Provider discovery and protocol helpers (provider seam).

The only network call this module makes is a model-list request the operator
explicitly asked for by pressing **Fetch available models**. It sends the key
the record already holds; it never writes one, and it never returns a response
body to the page. Failures are classified so the form can say what to change:

  ``auth``       401/403 — the key is wrong or absent
  ``not_found``  404 — this endpoint does not publish a model list
  ``network``    timeout, DNS, refused connection
  ``shape``      a response that is not a model list

An empty list is a fact, not an error: some gateways do not publish one.
"""
from __future__ import annotations

import http.client
import json
import socket
import urllib.error
import urllib.request
from typing import Any, Dict, List, Mapping, Optional
from urllib.parse import urlsplit

from adverge.routing.provider_catalog import PROTOCOL_IDS
from adverge.routing.provider_store import normalize_base_url

MAX_BYTES = 2 * 1024 * 1024
TIMEOUT_S = 8.0
MAX_PAGES = 4
LOCAL_CONTEXT_CEILING = 8192
LOCAL_CONTEXT_UNKNOWN = 4096
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}


class DiscoveryError(RuntimeError):
    def __init__(self, message: str, code: str = "network"):
        super().__init__(message)
        self.code = code


def _strip_suffix(path: str, suffix: str) -> str:
    return path[: -len(suffix)] if path.endswith(suffix) else path


def models_url(base_url: str, protocol: str) -> str:
    """The model-list URL for a base an operator would type.

    OpenAI-compatible base URLs already end at ``/v1`` (or a vendor equivalent).
    The Messages protocol SDK appends ``/v1/messages``, so an operator may type either the
    origin or an origin ending in ``/v1``; both reach ``/v1/models``.
    """
    base = normalize_base_url(base_url)
    if protocol == "anthropic-messages":
        clean = base.rstrip("/")
        clean = _strip_suffix(clean, "/v1/messages")
        clean = _strip_suffix(clean, "/messages")
        if clean.endswith("/v1"):
            return clean + "/models"
        return clean + "/v1/models"
    clean = base.rstrip("/")
    if clean.endswith("/models"):
        return clean
    return clean + "/models"


def auth_headers(protocol: str, api_key: str) -> Dict[str, str]:
    headers = {"Accept": "application/json", "User-Agent": "peerforge-adverge/9.10"}
    if api_key:
        if protocol == "anthropic-messages":
            headers["x-api-key"] = api_key
            headers["anthropic-version"] = "2023-06-01"
        else:
            headers["Authorization"] = "Bearer %s" % api_key
    return headers


def _read_page(url: str, headers: Mapping[str, str]) -> Dict[str, Any]:
    request = urllib.request.Request(url, method="GET", headers=dict(headers))
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise DiscoveryError("the model list is larger than 2 MB", "shape")
            body = raw.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        code = "auth" if exc.code in (401, 403) else (
            "not_found" if exc.code == 404 else "network")
        raise DiscoveryError("the endpoint answered %s %s" % (exc.code, exc.reason),
                             code) from exc
    except (urllib.error.URLError, socket.timeout, TimeoutError, OSError,
            http.client.HTTPException) as exc:
        reason = getattr(exc, "reason", exc)
        raise DiscoveryError("could not reach the endpoint: %s" % reason, "network") from exc
    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise DiscoveryError("the endpoint did not return JSON", "shape") from exc
    if not isinstance(payload, dict):
        raise DiscoveryError("the endpoint did not return a model object", "shape")
    return payload


def _context(item: Mapping[str, Any]) -> int | None:
    meta = item.get("meta") if isinstance(item.get("meta"), Mapping) else {}
    for key, value in (
            ("context_window", item.get("context_window")),
            ("context_length", item.get("context_length")),
            ("contextMax", item.get("contextMax")),
            ("max_model_len", item.get("max_model_len")),
            ("max_input_tokens", item.get("max_input_tokens")),
            ("contextWindow", item.get("contextWindow")),
            ("max_context_length", item.get("max_context_length")),
            ("n_ctx", item.get("n_ctx")),
            ("n_ctx", meta.get("n_ctx")),
            ("context", meta.get("context"))):
        if value in (None, ""):
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number > 0:
            return number
    return None


def _usd_per_million(item: Mapping[str, Any], key: str) -> Optional[float]:
    """A published per-token price as USD per million tokens, or ``None``.

    OpenRouter publishes ``pricing: {prompt, completion, input_cache_read}`` as
    USD *per token* strings ("0.00000002"). Storing that in a field named
    "per million" is off by 10^6, so the conversion lives here, once. A
    provider that publishes nothing yields ``None`` — never zero, which would
    read as measured.
    """
    pricing = item.get("pricing")
    if not isinstance(pricing, Mapping):
        return None
    raw = pricing.get(key)
    try:
        per_token = float(raw)
    except (TypeError, ValueError):
        return None
    if per_token < 0:
        return None
    return round(per_token * 1_000_000, 6)


def parse_models(payload: Mapping[str, Any]) -> List[Dict[str, Any]]:
    raw = payload.get("data")
    if raw is None:
        raw = payload.get("models")
    if raw is None:
        raw = payload.get("result")
    if isinstance(raw, dict):
        items = []
        for ident, value in raw.items():
            item = dict(value) if isinstance(value, dict) else {}
            item.setdefault("id", ident)
            items.append(item)
        raw = items
    if not isinstance(raw, list):
        raise DiscoveryError("the endpoint did not return a model list", "shape")
    seen: set[str] = set()
    rows: List[Dict[str, Any]] = []
    for item in raw:
        if isinstance(item, str):
            item = {"id": item}
        if not isinstance(item, dict):
            continue
        ident = str(item.get("id") or item.get("model") or item.get("name") or "").strip()
        if not ident or ident in seen:
            continue
        seen.add(ident)
        name = str(item.get("display_name") or item.get("name") or ident).strip()
        row = {"id": ident[:200], "name": name[:200]}
        context = _context(item)
        if context:
            row["context_window"] = context
        # Only where the endpoint actually publishes a price. A model list is
        # also the cheapest place to read a cloud $/M: it is the same poll the
        # page already makes, and the number carries its endpoint as provenance.
        prompt_price = _usd_per_million(item, "prompt")
        if prompt_price is not None:
            row["usd_per_million_input"] = prompt_price
        completion_price = _usd_per_million(item, "completion")
        if completion_price is not None:
            row["usd_per_million_output"] = completion_price
        rows.append(row)
    return rows


def discover_models(base_url: str, protocol: str, api_key: str = "") -> Dict[str, Any]:
    if protocol not in PROTOCOL_IDS:
        raise DiscoveryError("unknown API protocol: %s" % protocol, "shape")
    url = models_url(base_url, protocol)
    headers = auth_headers(protocol, api_key)
    payload = _read_page(url, headers)
    rows = parse_models(payload)
    # The Messages protocol paginates with ``has_more``/``last_id``; OpenAI-compatible
    # gateways rarely do, so following the cursor is additive, never assumed.
    pages = 1
    while (protocol == "anthropic-messages" and payload.get("has_more")
           and pages < MAX_PAGES):
        last = str(payload.get("last_id") or "")
        if not last:
            break
        separator = "&" if "?" in url else "?"
        payload = _read_page(url + separator + "after_id=" + last, headers)
        for row in parse_models(payload):
            if row["id"] not in {existing["id"] for existing in rows}:
                rows.append(row)
        pages += 1
    try:
        local = urlsplit(base_url).hostname in LOOPBACK_HOSTS
    except ValueError:
        local = False
    if local:
        for row in rows:
            context = row.get("context_window")
            if context:
                row["context_window"] = min(int(context), LOCAL_CONTEXT_CEILING)
            else:
                row["context_window"] = LOCAL_CONTEXT_UNKNOWN
                row["context_assumed"] = True
    return {"models": rows, "count": len(rows), "url": url, "pages": pages}
