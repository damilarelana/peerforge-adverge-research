"""Security and action policy for the read/write TUI client.

The TUI is a fourth client over the existing local service. It never imports
engine modules, never writes task files, never sends process signals and never
calls a route outside the reviewed allowlist in the design plan. Everything a
screen may do is declared once here:

* the exact HTTP method and path;
* whether a confirmation is required (and its typed token word);
* whether the route carries a write-only secret.

The HTTP client refuses any route not present in ``ROUTES``. Loopback-only
service validation and origin policy live here too, so a misconfigured
``--service`` cannot turn the client into a remote-control tool for a console
that rejects cross-origin writes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple
from urllib.parse import urlsplit

DEFAULT_SERVICE = "http://127.0.0.1:8593"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
SSE_PATH = "/api/v3/events"

SECRET_KEYS = frozenset({
    "api_key", "key", "key_value", "token", "secret", "password",
    "content_b64", "poster_b64", "authorization",
})
_SECRET_TEXT_RE = re.compile(
    r"(?i)(bearer\s+[A-Za-z0-9._~+/=-]{8,}|sk-[A-Za-z0-9_-]{8,}|"
    r"(?:api[_-]?key|token|secret)\s*[:=]\s*[^\s,;]+)"
)


class PolicyError(ValueError):
    """A route, service URL or action the TUI policy refuses."""


@dataclass(frozen=True)
class Route:
    """One allowlisted service call."""

    method: str
    path: str
    confirmation: str = ""       # "", "confirm", or "word:<token>"
    secret_input: bool = False   # write-only key entry; never echoed
    kind: str = "read"           # read | write | stream

    @property
    def is_write(self) -> bool:
        return self.kind in ("write",)


def _route(method: str, path: str, confirmation: str = "", *,
           secret_input: bool = False, kind: Optional[str] = None) -> Route:
    if kind is None:
        kind = "read" if method == "GET" else "write"
    return Route(method=method, path=path, confirmation=confirmation,
                 secret_input=secret_input, kind=kind)


_ROUTE_LIST: Tuple[Route, ...] = (
    # ── read routes ──────────────────────────────────────────────────────
    _route("GET", SSE_PATH, kind="stream"),
    _route("GET", "/api/v3/run-contract"),
    _route("GET", "/api/v3/runtime/status"),
    _route("GET", "/api/v3/research/status"),
    _route("GET", "/api/v3/research/queue"),
    _route("GET", "/api/v3/research/facts"),
    _route("GET", "/api/v3/research/modes"),
    _route("GET", "/api/v3/runs/status"),
    _route("GET", "/api/v3/runs/swarm-map"),
    _route("GET", "/api/v3/observability/status"),
    _route("GET", "/api/v3/part311/status"),
    _route("GET", "/api/v3/part311/budget"),
    _route("GET", "/api/v3/integrity/status"),
    _route("GET", "/api/v3/architecture/status"),
    _route("GET", "/api/v3/calibration/report"),
    _route("GET", "/api/v3/lessons/stats"),
    _route("GET", "/api/v3/vitals"),
    _route("GET", "/api/v3/trace/timeline"),
    _route("GET", "/api/v3/settings/config"),
    _route("GET", "/api/v3/settings/workspace"),
    _route("GET", "/api/v3/providers/status"),
    _route("GET", "/api/v3/providers/routes"),
    _route("GET", "/api/v3/providers/discover"),
    _route("GET", "/api/v3/connections"),
    _route("GET", "/api/v3/agents/status"),
    _route("GET", "/api/v3/agent-plan"),
    _route("GET", "/api/v3/references/list"),
    _route("GET", "/api/v3/references/stats"),
    _route("GET", "/api/v3/references/patterns"),
    _route("GET", "/api/v3/references/duplicates"),
    _route("GET", "/api/v3/references/citation-graph"),
    # ── research workbench reads (POST bodies, no writes) ───────────────
    _route("POST", "/api/v3/research/status", kind="read"),
    _route("POST", "/api/v3/research/tree", kind="read"),
    _route("POST", "/api/v3/research/evidence", kind="read"),
    _route("POST", "/api/v3/research/report", kind="read"),
    _route("POST", "/api/v3/research/cards", kind="read"),
    _route("POST", "/api/v3/research/claim", kind="read"),
    _route("POST", "/api/v3/research/logs", kind="read"),
    _route("POST", "/api/v3/research/final-output", kind="read"),
    _route("POST", "/api/v3/research/reports", kind="read"),
    _route("POST", "/api/v3/research/assets", kind="read"),
    # ── research control writes (explicit confirmation) ─────────────────
    _route("POST", "/api/v3/research/plan", kind="preview"),  # preview only
    _route("POST", "/api/v3/research/ask", "word:run"),
    _route("POST", "/api/v3/research/apply", "word:apply"),
    _route("POST", "/api/v3/research/steer", "confirm"),
    _route("POST", "/api/v3/research/run-mode", "confirm"),
    _route("POST", "/api/v3/research/stop", "word:stop"),
    _route("POST", "/api/v3/research/export", "confirm"),
    _route("POST", "/api/v3/research/final-output-save", "confirm"),
    _route("POST", "/api/v3/research/final-output-review", "confirm"),
    _route("POST", "/api/v3/research/final-output-review-decision", "confirm"),
    _route("POST", "/api/v3/research/final-output-tex", "confirm"),
    _route("POST", "/api/v3/research/assets/ingest", "confirm"),
    _route("POST", "/api/v3/research/assets/capture", "confirm"),
    # ── settings / providers / workspace writes ─────────────────────────
    _route("POST", "/api/v3/settings/workspace/open", "confirm"),
    _route("POST", "/api/v3/settings/workspace/use-user", "confirm"),
    _route("POST", "/api/v3/providers/records", "confirm"),
    _route("POST", "/api/v3/providers/records/remove", "word:remove"),
    _route("POST", "/api/v3/providers/records/revert", "confirm"),
    _route("POST", "/api/v3/providers/records/promote", "confirm"),
    _route("POST", "/api/v3/providers/records/key", "confirm", secret_input=True),
    _route("POST", "/api/v3/providers/records/models", "confirm"),
    _route("POST", "/api/v3/providers/records/selection", "confirm"),
    _route("POST", "/api/v3/providers/discover", "confirm"),
    _route("POST", "/api/v3/providers/discover/use", "confirm"),
    _route("POST", "/api/v3/providers/routes/save", "confirm"),
    _route("POST", "/api/v3/providers/routes/remove", "word:remove"),
    # ── library destructive writes ──────────────────────────────────────
    _route("POST", "/api/v3/references/remove", "word:remove"),
    _route("POST", "/api/v3/references/trash", "word:trash"),
)

ROUTES: Dict[Tuple[str, str], Route] = {
    (route.method, route.path): route for route in _ROUTE_LIST
}
ALLOWED_ROUTES = frozenset(ROUTES)


def route_for(method: str, path: str) -> Route:
    """The allowlisted route, or ``PolicyError``.

    The path is compared exactly; query strings are refused because the service
    router does not parse them for these routes and task ids must travel in a
    body, never appended to a path.
    """
    method = str(method or "").upper()
    clean = str(path or "")
    if "?" in clean or "#" in clean:
        raise PolicyError("query strings are not allowed on TUI routes: %s" % clean)
    route = ROUTES.get((method, clean))
    if route is None:
        raise PolicyError("route is not allowlisted for the TUI: %s %s" % (method, clean))
    return route


def is_allowlisted(method: str, path: str) -> bool:
    try:
        route_for(method, path)
        return True
    except PolicyError:
        return False


def validate_service_url(service: str) -> str:
    """Return a loopback-only base URL, or raise ``PolicyError``.

    Loopback is not a preference here: the service rejects non-loopback Host /
    Origin policy and the TUI must never try to bypass it with a remote address.
    Credentials in the URL are refused so they cannot end up in the header log.
    """
    raw = str(service or "").strip()
    if not raw:
        raise PolicyError("service URL is required")
    parts = urlsplit(raw)
    if parts.scheme not in ("http", "https"):
        raise PolicyError("service URL must use http or https: %s" % raw)
    if parts.username or parts.password:
        raise PolicyError("service URL must not carry credentials")
    host = (parts.hostname or "").lower()
    if host not in LOOPBACK_HOSTS:
        raise PolicyError(
            "service URL must be loopback (%s), got %r"
            % (", ".join(sorted(LOOPBACK_HOSTS)), host or raw))
    if parts.path not in ("", "/"):
        raise PolicyError("service URL must not include a path: %s" % raw)
    if parts.query or parts.fragment:
        raise PolicyError("service URL must not include a query or fragment")
    try:
        port = parts.port
    except ValueError as exc:
        raise PolicyError("service URL has an invalid port: %s" % exc) from exc
    host_text = "[%s]" % host if ":" in host else host
    netloc = host_text if port is None else "%s:%d" % (host_text, port)
    return "%s://%s" % (parts.scheme, netloc)


def requires_confirmation(method: str, path: str) -> str:
    """``""`` for reads, otherwise the confirmation rule for the route."""
    route = route_for(method, path)
    if route.kind != "write":
        return ""
    return route.confirmation or "confirm"


def confirmation_satisfied(rule: str, typed: str) -> bool:
    """Whether a confirmation overlay's typed token satisfies the rule."""
    if not rule:
        return True
    if rule == "confirm":
        return str(typed or "").strip().lower() in ("y", "yes", "run", "ok")
    if rule.startswith("word:"):
        return str(typed or "").strip().lower() == rule.split(":", 1)[1].lower()
    return False


def is_secret_route(method: str, path: str) -> bool:
    return route_for(method, path).secret_input


def _redact_secret_text(text: str) -> str:
    return _SECRET_TEXT_RE.sub("[redacted]", str(text))


def redact_value(value: Any) -> Any:
    """Recursively redact secret-shaped keys and credential-shaped strings."""
    if isinstance(value, Mapping):
        out: Dict[str, Any] = {}
        for key, item in value.items():
            name = str(key)
            if name.lower() in SECRET_KEYS:
                out[name] = "[redacted]"
            else:
                out[name] = redact_value(item)
        return out
    if isinstance(value, (list, tuple)):
        return [redact_value(item) for item in value]
    if isinstance(value, str):
        return _redact_secret_text(value)
    return value


def redact_text(text: Any) -> str:
    """Scrub credential shapes from a log line or activity message."""
    return _redact_secret_text(str(text or ""))


def public_route_table() -> List[Dict[str, Any]]:
    """A sorted, display-friendly copy of the allowlist (for guide/tests)."""
    rows = []
    for route in sorted(_ROUTE_LIST, key=lambda item: (item.path, item.method)):
        rows.append({
            "method": route.method,
            "path": route.path,
            "confirmation": route.confirmation,
            "secret_input": route.secret_input,
            "kind": route.kind,
        })
    return rows


def allowlisted_paths() -> Iterable[str]:
    return sorted({route.path for route in _ROUTE_LIST})
