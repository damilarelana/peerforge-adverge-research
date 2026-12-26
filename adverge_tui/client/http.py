"""Bounded stdlib HTTP client for the local ``/api/v3`` service.

Design constraints from the TUI plan:

* stdlib only (``urllib``), loopback-only base URL;
* no browser-style ``Origin`` header (the service's loopback policy allows
  missing headers for non-browser clients and rejects non-loopback origins);
* only routes in :mod:`adverge_tui.policy` may be requested;
* bounded read timeouts (10 s default; SSE connect 30 s) and explicit failure
  states instead of exceptions in screen code;
* no silent retry of write actions — a caller sees the exact status, error code
  and fields from the service.
"""
from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

from adverge_tui import policy

Transport = Callable[[str, str, Dict[str, str], Optional[bytes], float],
                     Tuple[int, bytes]]
SSEOpen = Callable[[str, Dict[str, str], float], Any]

DEFAULT_TIMEOUT = 10.0
SSE_TIMEOUT = 30.0


class LoopbackRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse redirects that leave loopback.

    A redirect from a local service to an external host would turn an
    allowlisted local read into an outbound request. Refusing it keeps the
    loopback invariant even if a route or intermediate proxy misbehaves.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urllib.parse.urlsplit(newurl)
        if (parts.hostname or "").lower() not in policy.LOOPBACK_HOSTS:
            raise urllib.error.URLError(
                "redirect from loopback service to non-loopback host refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


import urllib.parse  # noqa: E402  (used by LoopbackRedirectHandler)


@dataclass
class ApiResult:
    """One service response, already unwrapped once from the router envelope."""

    status: int = 0
    data: Any = None
    ok: bool = False
    error: str = ""
    fields: Any = None
    reason: str = ""
    message: str = ""
    detail: str = ""
    disconnected: bool = False
    raw_text: str = ""
    headers: Dict[str, str] = field(default_factory=dict)

    @property
    def payload(self) -> Any:
        return self.data

    def as_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "ok": self.ok,
            "data": policy.redact_value(self.data),
            "error": self.error,
            "fields": policy.redact_value(self.fields),
            "reason": policy.redact_text(self.reason),
            "message": policy.redact_text(self.message),
            "detail": policy.redact_text(self.detail),
            "disconnected": self.disconnected,
        }


def _parse_json(raw: bytes) -> Tuple[Any, str]:
    if not raw:
        return None, "empty_response"
    try:
        text = raw.decode("utf-8", errors="replace")
    except Exception:
        return None, "undecodable_response"
    try:
        return json.loads(text), ""
    except (ValueError, TypeError):
        return None, "invalid_json"


def _unpack(status: int, body: Any, raw_text: str,
            headers: Optional[Mapping[str, str]] = None) -> ApiResult:
    result = ApiResult(status=int(status), raw_text=raw_text,
                       headers=dict(headers or {}))
    result.ok = 200 <= result.status < 300
    if isinstance(body, dict):
        payload = body.get("payload") if "payload" in body else body
        result.data = payload
        if result.ok:
            # A 200/202 router envelope carries the payload; a handler that
            # returns its own dict keeps its fields.
            if result.data is None:
                result.data = {}
            result.error = str(body.get("error") or "")
        else:
            result.error = str(body.get("error") or "")
            result.fields = body.get("fields")
            result.reason = str(body.get("reason") or "")
            result.message = str(body.get("message") or "")
            result.detail = str(body.get("detail") or "")
            if result.data is None:
                result.data = body
            elif isinstance(result.data, dict):
                # 409/404 research/apply refusals sometimes put the named
                # refusal inside the payload; keep both surfaces.
                result.error = result.error or str(result.data.get("error") or "")
    else:
        result.data = body
        if not result.ok and body is None:
            result.error = "invalid_json"
    if result.status == 403 and not result.error:
        result.error = "forbidden"
    return result


class HttpClient:
    """Allowlisted JSON client over ``urllib`` with an injectable transport."""

    def __init__(self, service: str = policy.DEFAULT_SERVICE,
                 timeout: float = DEFAULT_TIMEOUT,
                 transport: Optional[Transport] = None,
                 sse_open: Optional[SSEOpen] = None) -> None:
        self.service = policy.validate_service_url(service)
        self.timeout = float(timeout)
        self._transport = transport
        self._sse_open = sse_open
        self._opener = None
        if transport is None:
            self._opener = urllib.request.build_opener(LoopbackRedirectHandler())

    def _default_transport(self, method: str, url: str, headers: Dict[str, str],
                           body: Optional[bytes], timeout: float) -> Tuple[int, bytes]:
        request = urllib.request.Request(url, data=body, method=method)
        for name, value in headers.items():
            request.add_header(name, value)
        try:
            with self._opener.open(request, timeout=timeout) as response:
                return int(response.status), response.read()
        except urllib.error.HTTPError as exc:
            try:
                raw = exc.read()
            except Exception:
                raw = b""
            return int(exc.code), raw

    def request(self, method: str, path: str, body: Optional[Mapping[str, Any]] = None,
                timeout: Optional[float] = None) -> ApiResult:
        """Call one allowlisted route and map transport failures to state."""
        route = policy.route_for(method, path)  # raises PolicyError
        method = route.method
        url = self.service + route.path
        headers: Dict[str, str] = {"Accept": "application/json"}
        # Deliberately no Origin header: this is a non-browser loopback client.
        data: Optional[bytes] = None
        if method != "GET" and body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        wait = float(timeout if timeout is not None else self.timeout)
        transport = self._transport or self._default_transport
        try:
            status, raw = transport(method, url, headers, data, wait)
        except urllib.error.HTTPError as exc:
            try:
                raw = exc.read()
            except Exception:
                raw = b""
            result = _unpack(int(exc.code), None, "")
            if raw:
                parsed, _err = _parse_json(raw)
                if parsed is not None:
                    result = _unpack(int(exc.code), parsed,
                                     raw.decode("utf-8", errors="replace"))
                else:
                    result.raw_text = raw.decode("utf-8", errors="replace")
            if result.status == 403 and not result.error:
                result.error = "forbidden"
            if result.status == 403 and "origin" in result.raw_text.lower():
                result.error = "origin_rejected"
            return result
        except (socket.timeout, TimeoutError) as exc:
            return ApiResult(status=0, data=None, ok=False, error="timeout",
                             disconnected=True, reason=str(exc))
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            code = "timeout" if isinstance(reason, (socket.timeout, TimeoutError)) else "unreachable"
            return ApiResult(status=0, data=None, ok=False, error=code,
                             disconnected=True, reason=str(reason))
        except (OSError, ValueError) as exc:
            return ApiResult(status=0, data=None, ok=False, error="unreachable",
                             disconnected=True, reason=str(exc))
        raw_bytes = raw if isinstance(raw, (bytes, bytearray)) else b""
        text = raw_bytes.decode("utf-8", errors="replace")
        parsed, parse_error = _parse_json(bytes(raw_bytes))
        if parse_error:
            result = ApiResult(status=int(status), ok=200 <= int(status) < 300,
                               error=parse_error, raw_text=text[:65536])
            if result.status == 403:
                result.error = ("origin_rejected" if "origin" in text.lower()
                                else "forbidden")
            return result
        result = _unpack(int(status), parsed, text[:65536])
        if result.status == 403:
            result.error = ("origin_rejected" if "origin" in text.lower()
                            else (result.error or "forbidden"))
        return result

    def get(self, path: str, timeout: Optional[float] = None) -> ApiResult:
        return self.request("GET", path, timeout=timeout)

    def post(self, path: str, body: Optional[Mapping[str, Any]] = None,
             timeout: Optional[float] = None) -> ApiResult:
        return self.request("POST", path, body=dict(body or {}), timeout=timeout)

    def open_sse(self, timeout: float = SSE_TIMEOUT) -> Any:
        """Open the allowlisted SSE endpoint for the background reader."""
        route = policy.route_for("GET", policy.SSE_PATH)
        url = self.service + route.path
        headers = {"Accept": "text/event-stream"}
        if self._sse_open is not None:
            return self._sse_open(url, headers, float(timeout))
        request = urllib.request.Request(url, method="GET")
        for name, value in headers.items():
            request.add_header(name, value)
        return self._opener.open(request, timeout=float(timeout))

    def close(self) -> None:
        """No persistent sockets are held by the default transport."""
        return None
