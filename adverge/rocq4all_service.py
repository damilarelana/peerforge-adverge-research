"""Warm loopback broker for the system Rocq4All proof checker.

Rocq4All is the default kernel checker for exported Lean and Rocq proof
artifacts.  The checker itself is a one-shot native executable; this service
keeps it warm, publishes a stable health record and token, and caches repeated
checks of identical exports so re-verification during a review cycle does not
pay the checker startup again.

The service is stdlib-only.  It never reads or writes product repositories and
never accepts arbitrary file paths: callers send the export bytes or base64 in
a JSON request and the broker writes a temporary file inside its own state
directory.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

SCHEMA = "peerforge-rocq4all-service/1"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8796
DEFAULT_CHECKER = "/opt/rocq4all/bin/rocq4all-checker"
DEFAULT_MAX_INPUT = 32 * 1024 * 1024
ALLOWED_FLAGS = {
    "--sprop", "--prop", "--bisect", "--explain", "--incremental", "--ln",
    "--template-first",
}
DEFAULT_TOKEN_MODE = 0o600
VERDICTS = {0: "ACCEPT", 1: "REJECT", 2: "DECLINED", 3: "USAGE"}


def state_dir(env: Optional[dict] = None, home: Optional[Path] = None) -> Path:
    env = os.environ if env is None else env
    if env.get("PEERFORGE_ROCQ4ALL_STATE"):
        return Path(env["PEERFORGE_ROCQ4ALL_STATE"]).expanduser()
    base = env.get("XDG_STATE_HOME")
    if base:
        return Path(base).expanduser() / "peerforge-rocq4all"
    return (Path.home() if home is None else Path(home)) / ".local" / "state" / "peerforge-rocq4all"


def request_body_limit(max_input_bytes: int) -> int:
    """HTTP request limit: base64 expands input by 4/3 plus modest JSON overhead."""
    return max(1024 * 1024, (int(max_input_bytes) * 4 + 2) // 3 + 1024 * 1024)


def token_path(state: Optional[Path] = None) -> Path:
    if os.environ.get("PEERFORGE_ROCQ4ALL_TOKEN_FILE"):
        return Path(os.environ["PEERFORGE_ROCQ4ALL_TOKEN_FILE"]).expanduser()
    return (state or state_dir()) / "token"


def token_mode() -> int:
    raw = (os.environ.get("PEERFORGE_ROCQ4ALL_TOKEN_MODE") or "").strip()
    if raw:
        try:
            return int(raw, 8)
        except ValueError:
            pass
    return DEFAULT_TOKEN_MODE


def load_or_create_token(state: Optional[Path] = None) -> Tuple[str, Path]:
    path = token_path(state)
    explicit_token = bool(os.environ.get("PEERFORGE_ROCQ4ALL_TOKEN_FILE"))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o755 if explicit_token else 0o700)
    if not explicit_token:
        try:
            os.chmod(path.parent, 0o700)
        except OSError:
            pass
    if path.is_file():
        value = path.read_text(encoding="utf-8").strip()
        if value:
            try:
                os.chmod(path, token_mode())
            except OSError:
                pass
            return value, path
    value = secrets.token_urlsafe(32)
    path.write_text(value + "\n", encoding="utf-8")
    try:
        os.chmod(path, token_mode())
    except OSError:
        pass
    return value, path


class Broker:
    def __init__(self, checker: Optional[str] = None, state: Optional[Path] = None,
                 max_input_bytes: int = DEFAULT_MAX_INPUT, cache_size: int = 64):
        self.checker = Path(checker or os.environ.get("PEERFORGE_ROCQ4ALL_BIN") or DEFAULT_CHECKER)
        if not self.checker.is_file():
            found = shutil.which("rocq4all-checker")
            if found:
                self.checker = Path(found)
        self.state = Path(state or state_dir())
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.state, 0o700)
        except OSError:
            pass
        self.tmp = self.state / "tmp"
        self.tmp.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.token, self.token_file = load_or_create_token(self.state)
        self.max_input_bytes = int(max_input_bytes)
        self.cache_size = max(1, int(cache_size))
        self._cache: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self._lock = threading.Lock()
        self.requests = 0
        self.cache_hits = 0
        self.last_error = ""
        self.ready = False
        self.usage = ""
        self.warm_ms = -1.0
        self.checker_sha256 = ""
        self._warm()

    def _warm(self) -> None:
        started = time.monotonic()
        if not self.checker.is_file() or not os.access(self.checker, os.X_OK):
            self.ready = False
            self.last_error = f"checker not executable: {self.checker}"
            return
        try:
            self.checker_sha256 = hashlib.sha256(self.checker.read_bytes()).hexdigest()
            proc = subprocess.run([str(self.checker), "--help"], capture_output=True,
                                  text=True, timeout=15)
            text = (proc.stdout or "") + (proc.stderr or "")
            self.usage = text.strip().splitlines()[0][:240] if text.strip() else ""
            self.ready = proc.returncode in (0, 3) and "usage:" in text.lower()
            if not self.ready:
                self.last_error = f"checker probe exit {proc.returncode}: {text[:300]}"
        except Exception as exc:  # keep the service up with an honest health record
            self.ready = False
            self.last_error = f"checker probe failed: {exc}"
        finally:
            self.warm_ms = round((time.monotonic() - started) * 1000.0, 2)

    def health(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "schema": SCHEMA,
                "ready": bool(self.ready),
                "checker": "rocq4all",
                "checker_path": str(self.checker),
                "checker_sha256": self.checker_sha256,
                "usage": self.usage,
                "warm_ms": self.warm_ms,
                "requests": self.requests,
                "cache_hits": self.cache_hits,
                "cache_entries": len(self._cache),
                "max_input_bytes": self.max_input_bytes,
                "state_dir": str(self.state),
                "token_file": str(self.token_file),
                "last_error": self.last_error,
            }

    @staticmethod
    def _normalize_flags(dialect: str, flags: Iterable[str], explain: bool) -> list[str]:
        out: list[str] = []
        dialect = (dialect or "auto").strip().lower()
        if dialect == "lean":
            out.append("--lean")
        elif dialect == "rocq":
            out.append("--rocq")
        elif dialect not in ("", "auto"):
            raise ValueError("dialect must be auto, lean or rocq")
        for flag in flags or ():
            flag = str(flag).strip()
            if flag not in ALLOWED_FLAGS:
                raise ValueError(f"unsupported checker flag: {flag}")
            if flag not in out:
                out.append(flag)
        if explain and "--explain" not in out:
            out.append("--explain")
        return out

    def check(self, content: bytes, dialect: str = "auto", flags: Iterable[str] = (),
              timeout: float = 120.0, explain: bool = False) -> Dict[str, Any]:
        if not self.ready:
            return {"schema": SCHEMA, "verdict": "UNAVAILABLE", "exit": 127,
                    "accepted": False, "error": self.last_error or "checker unavailable"}
        if not isinstance(content, (bytes, bytearray)):
            raise TypeError("content must be bytes")
        if len(content) == 0:
            raise ValueError("empty input")
        if len(content) > self.max_input_bytes:
            raise ValueError(f"input exceeds {self.max_input_bytes} bytes")
        normalized = self._normalize_flags(dialect, flags, explain)
        timeout_s = max(1.0, min(300.0, float(timeout or 120.0)))
        digest = hashlib.sha256(content).hexdigest()
        key = f"{digest}|{' '.join(normalized)}|{timeout_s}"
        started = time.monotonic()
        with self._lock:
            self.requests += 1
            cached = self._cache.get(key)
            if cached is not None:
                self._cache.move_to_end(key)
                self.cache_hits += 1
                hit = dict(cached)
                hit["cached"] = True
                hit["elapsed_ms"] = round((time.monotonic() - started) * 1000.0, 2)
                return hit
        filename = ""
        try:
            with tempfile.NamedTemporaryFile(prefix="input-", suffix=".ndjson",
                                             dir=self.tmp, delete=False) as handle:
                handle.write(content)
                filename = handle.name
            proc = subprocess.run([str(self.checker), *normalized, filename],
                                  capture_output=True, timeout=timeout_s)
            exit_code = int(proc.returncode)
            stdout = (proc.stdout or b"").decode("utf-8", "replace")[-16384:]
            stderr = (proc.stderr or b"").decode("utf-8", "replace")[-16384:]
            verdict = VERDICTS.get(exit_code, "ERROR")
            result = {
                "schema": SCHEMA,
                "verdict": verdict,
                "exit": exit_code,
                "accepted": exit_code == 0,
                "dialect": dialect or "auto",
                "flags": normalized,
                "input_sha256": digest,
                "elapsed_ms": round((time.monotonic() - started) * 1000.0, 2),
                "cached": False,
                "stdout": stdout,
                "stderr": stderr,
            }
            if verdict in ("ACCEPT", "REJECT", "DECLINED"):
                with self._lock:
                    self._cache[key] = dict(result)
                    self._cache.move_to_end(key)
                    while len(self._cache) > self.cache_size:
                        self._cache.popitem(last=False)
            return result
        except subprocess.TimeoutExpired as exc:
            return {"schema": SCHEMA, "verdict": "TIMEOUT", "exit": 124, "accepted": False,
                    "elapsed_ms": round((time.monotonic() - started) * 1000.0, 2),
                    "cached": False, "error": f"checker timed out after {timeout_s}s",
                    "stdout": (exc.stdout or b"").decode("utf-8", "replace")[-4096:] if isinstance(exc.stdout, bytes) else (exc.stdout or ""),
                    "stderr": (exc.stderr or b"").decode("utf-8", "replace")[-4096:] if isinstance(exc.stderr, bytes) else (exc.stderr or "")}
        except Exception as exc:
            return {"schema": SCHEMA, "verdict": "ERROR", "exit": 2, "accepted": False,
                    "elapsed_ms": round((time.monotonic() - started) * 1000.0, 2),
                    "cached": False, "error": str(exc)}
        finally:
            if filename:
                try:
                    os.unlink(filename)
                except OSError:
                    pass


class Handler(BaseHTTPRequestHandler):
    server_version = "PeerForgeRocq4All/1"
    broker: Broker

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send(self, status: int, payload: Dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self) -> bool:
        expected = self.broker.token
        token = self.headers.get("X-Rocq4All-Token", "")
        if not token:
            auth = self.headers.get("Authorization", "")
            if auth.lower().startswith("bearer "):
                token = auth[7:].strip()
        return bool(token) and hmac.compare_digest(token, expected)

    def _send_health(self) -> None:
        payload = self.broker.health()
        payload["token_required"] = True
        supplied = bool(
            self.headers.get("X-Rocq4All-Token")
            or (self.headers.get("Authorization") or "").lower().startswith("bearer ")
        )
        payload["authorized"] = self._authorized() if supplied else None
        self._send(200, payload)

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path in ("/health", "/version", "/"):
            self._send_health()
        else:
            self._send(404, {"error": "not_found", "path": path})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path not in ("/check", "/v1/check"):
            self._send(404, {"error": "not_found", "path": path})
            return
        if not self._authorized():
            self._send(401, {"error": "unauthorized", "reason": "missing or invalid X-Rocq4All-Token"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        limit = request_body_limit(self.broker.max_input_bytes)
        if length <= 0 or length > limit:
            self._send(413 if length > limit else 400,
                       {"error": "bad_request", "reason": "Content-Length missing or too large"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception as exc:
            self._send(400, {"error": "bad_request", "reason": f"invalid JSON: {exc}"})
            return
        if not isinstance(payload, dict):
            self._send(400, {"error": "bad_request", "reason": "body must be an object"})
            return
        try:
            if payload.get("input_b64") is not None:
                content = base64.b64decode(str(payload["input_b64"]), validate=True)
            elif payload.get("input") is not None:
                content = str(payload["input"]).encode("utf-8")
            else:
                raise ValueError("input or input_b64 is required")
            result = self.broker.check(
                content,
                dialect=str(payload.get("dialect") or "auto"),
                flags=payload.get("flags") or (),
                timeout=payload.get("timeout", 120.0),
                explain=bool(payload.get("explain", False)),
            )
        except (ValueError, TypeError) as exc:
            self._send(400, {"error": "bad_request", "reason": str(exc)})
            return
        status = 200 if result.get("verdict") != "UNAVAILABLE" else 503
        self._send(status, result)


def serve(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, checker: Optional[str] = None,
          state: Optional[Path] = None, max_input_bytes: int = DEFAULT_MAX_INPUT) -> int:
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit("refusing non-loopback bind")
    broker = Broker(checker=checker, state=state, max_input_bytes=max_input_bytes)
    Handler.broker = broker

    class Server(ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True

    server = Server((host, port), Handler)
    actual_port = server.server_address[1]
    print(json.dumps({"status": "listening", "url": f"http://{host}:{actual_port}",
                      "ready": broker.ready, "checker": str(broker.checker),
                      "warm_ms": broker.warm_ms}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="PeerForge Rocq4All warm loopback service")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--checker", default=os.environ.get("PEERFORGE_ROCQ4ALL_BIN") or DEFAULT_CHECKER)
    parser.add_argument("--state-dir", default=None)
    parser.add_argument("--max-input-bytes", type=int,
                        default=int(os.environ.get("PEERFORGE_ROCQ4ALL_MAX_INPUT", DEFAULT_MAX_INPUT)))
    args = parser.parse_args(argv)
    return serve(args.host, args.port, args.checker, Path(args.state_dir) if args.state_dir else None,
                 args.max_input_bytes)


if __name__ == "__main__":
    raise SystemExit(main())
