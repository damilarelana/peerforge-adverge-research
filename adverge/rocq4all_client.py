"""Client for the shared local Rocq4All warm checker service.

Rocq4All is the default kernel checker for exported Lean/Rocq proof artifacts.
The service is a local startup dependency on loopback 127.0.0.1:8796; there is
no silent direct-binary fallback. If the service or its token is unavailable,
callers receive ``Rocq4AllUnavailable`` so proof verification fails closed.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

SCHEMA = "peerforge-rocq4all-client/1"
DEFAULT_URL = "http://127.0.0.1:8796"
SERVICE_SCHEMA = "peerforge-rocq4all-service/1"


class Rocq4AllError(RuntimeError):
    """Base error for the local Rocq4All client."""


class Rocq4AllUnavailable(Rocq4AllError):
    """The default Rocq4All service is not ready or its token is missing."""


def service_url(env: Optional[dict] = None) -> str:
    env = os.environ if env is None else env
    return (env.get("PEERFORGE_ROCQ4ALL_URL") or DEFAULT_URL).rstrip("/")


def _state_dir(env: Optional[dict] = None, home: Optional[Path] = None) -> Path:
    env = os.environ if env is None else env
    if env.get("PEERFORGE_ROCQ4ALL_STATE"):
        return Path(env["PEERFORGE_ROCQ4ALL_STATE"]).expanduser()
    base = env.get("XDG_STATE_HOME")
    if base:
        return Path(base).expanduser() / "peerforge-rocq4all"
    return (Path.home() if home is None else Path(home)) / ".local" / "state" / "peerforge-rocq4all"


def token_candidates(env: Optional[dict] = None, home: Optional[Path] = None) -> Tuple[Path, ...]:
    env = os.environ if env is None else env
    out: list[Path] = []
    for key in ("PEERFORGE_ROCQ4ALL_TOKEN_FILE",):
        if env.get(key):
            out.append(Path(env[key]).expanduser())
    out.append(Path("/run/peerforge-rocq4all/token"))
    out.append(_state_dir(env, home) / "token")
    out.append(Path("/var/lib/peerforge-rocq4all/token"))
    return tuple(dict.fromkeys(out))


def resolve_token(env: Optional[dict] = None, home: Optional[Path] = None) -> Tuple[Optional[str], Optional[Path]]:
    env = os.environ if env is None else env
    inline = (env.get("PEERFORGE_ROCQ4ALL_TOKEN") or "").strip()
    if inline:
        return inline, None
    for path in token_candidates(env, home):
        try:
            if path.is_file():
                value = path.read_text(encoding="utf-8").strip()
                if value:
                    return value, path
        except OSError:
            continue
    return None, None


def _request(method: str, path: str, payload: Optional[Dict[str, Any]] = None,
             timeout: float = 5.0, auth: bool = False, token: Optional[str] = None) -> Dict[str, Any]:
    url = service_url() + path
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token is None and auth:
        token, _ = resolve_token()
    if auth and not token:
        raise Rocq4AllUnavailable("Rocq4All service token is missing; is peerforge-rocq4all.service running?")
    if token:
        headers["X-Rocq4All-Token"] = token
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8", "replace"))
        except Exception:
            detail = {"error": str(exc)}
        if exc.code in (401, 503):
            raise Rocq4AllUnavailable(detail.get("reason") or detail.get("error") or f"HTTP {exc.code}") from exc
        raise Rocq4AllError(detail.get("reason") or detail.get("error") or f"HTTP {exc.code}") from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise Rocq4AllUnavailable(f"Rocq4All service at {service_url()} is unreachable: {exc}") from exc
    try:
        body = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise Rocq4AllError(f"Rocq4All service returned invalid JSON: {exc}") from exc
    if not isinstance(body, dict):
        raise Rocq4AllError("Rocq4All service returned a non-object response")
    return body


def health(timeout: float = 2.0, token: Optional[str] = None) -> Dict[str, Any]:
    return _request("GET", "/health", timeout=timeout, token=token)


def status(timeout: float = 2.0) -> Dict[str, Any]:
    url = service_url()
    token, token_file = resolve_token()
    out: Dict[str, Any] = {
        "schema": SCHEMA, "url": url, "available": False, "ready": False,
        "token_present": bool(token), "token_file": str(token_file) if token_file else "",
        "reason": "", "health": {},
    }
    try:
        body = _request("GET", "/health", timeout=timeout, token=token)
    except (Rocq4AllUnavailable, Rocq4AllError) as exc:
        out["reason"] = str(exc)
        return out
    out["available"] = True
    out["health"] = body
    out["ready"] = bool(body.get("ready")) and bool(token)
    if body.get("schema") != SERVICE_SCHEMA:
        out["ready"] = False
        out["reason"] = f"unexpected service schema: {body.get('schema')!r}"
    elif not body.get("ready"):
        out["reason"] = str(body.get("last_error") or "checker not ready")
    elif not token:
        out["reason"] = "service token is missing"
    elif body.get("authorized") is False:
        out["ready"] = False
        out["reason"] = "service token was rejected"
    return out


def require_ready(timeout: float = 2.0) -> Dict[str, Any]:
    record = status(timeout=timeout)
    if not record.get("ready"):
        raise Rocq4AllUnavailable(record.get("reason") or "Rocq4All service is not ready")
    return record


def wait_ready(timeout: float = 10.0, interval: float = 0.2) -> Dict[str, Any]:
    """Wait for the startup dependency, then fail closed with the last reason."""
    deadline = time.monotonic() + max(0.1, float(timeout))
    last: Dict[str, Any] = {}
    while True:
        last = status(timeout=min(2.0, max(0.1, deadline - time.monotonic())))
        if last.get("ready"):
            return last
        if time.monotonic() >= deadline:
            raise Rocq4AllUnavailable(last.get("reason") or "Rocq4All service is not ready")
        time.sleep(max(0.02, float(interval)))


def check_bytes(content: bytes, *, dialect: str = "auto", flags: Iterable[str] = (),
                explain: bool = False, timeout: float = 120.0) -> Dict[str, Any]:
    import base64
    if not isinstance(content, (bytes, bytearray)):
        raise TypeError("content must be bytes")
    payload = {
        "input_b64": base64.b64encode(bytes(content)).decode("ascii"),
        "dialect": dialect, "flags": list(flags or ()), "explain": bool(explain),
        "timeout": float(timeout),
    }
    return _request("POST", "/check", payload=payload, timeout=float(timeout) + 5.0, auth=True)


def check_text(text: str, *, dialect: str = "auto", flags: Iterable[str] = (),
               explain: bool = False, timeout: float = 120.0) -> Dict[str, Any]:
    payload = {
        "input": text, "dialect": dialect, "flags": list(flags or ()),
        "explain": bool(explain), "timeout": float(timeout),
    }
    return _request("POST", "/check", payload=payload, timeout=float(timeout) + 5.0, auth=True)


def check_file(path: str | Path, *, dialect: str = "auto", flags: Iterable[str] = (),
               explain: bool = False, timeout: float = 120.0) -> Dict[str, Any]:
    p = Path(path)
    return check_bytes(p.read_bytes(), dialect=dialect, flags=flags, explain=explain, timeout=timeout)
