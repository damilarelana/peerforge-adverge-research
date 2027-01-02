"""Warm loopback SpecDeck service (contract ``adverge-specdeck-service/1``).

SpecDeck's upstream MCP server is a stdio child.  This broker keeps one
initialized child warm and exposes a small authenticated loopback HTTP surface
so the research workflow and the console can use SpecDeck without paying a
Node/Python cold start for every tool call.  External MCP harnesses may still
use ``/usr/bin/specdeck-mcp`` directly; both paths share the same pinned
runtime under ``/opt/specdeck``.

Safety boundaries:
* the HTTP server binds loopback only;
* ``POST /call`` and ``POST /refresh`` require ``X-SpecDeck-Token``;
* the token is a local capability, never a provider key and never returned by
  status/health endpoints;
* health/tool listing never reads spectra or calls a model; a tool call runs
  only when an explicit request arrives;
* tool arguments/results are not logged.
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import secrets
import select
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional
from urllib.parse import urlsplit

SCHEMA = "adverge-specdeck-service/1"
DEFAULT_PORT = 8797
DEFAULT_ROOT = Path("/opt/specdeck")
MAX_BODY_BYTES = 1024 * 1024


class MCPError(RuntimeError):
    """The stdio MCP child failed or returned a JSON-RPC error."""


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _service_env(root: Path, state: Path, environ: Mapping[str, str]) -> Dict[str, str]:
    env = dict(environ)
    env.update({
        "SPECDECK_SYSTEM_ROOT": str(root),
        "SPECDECK_NODE_HOME": str(root / "node"),
        "SPECDECK_SCIENCE_HOME": str(root / "science"),
        "SPECDECK_LIBRARY_HOME": str(state / "library"),
        "SPECDECK_STATE_HOME": str(state / "reports"),
        "SPECDECK_MCP_HOME": str(state / "mcp-runtimes"),
        "SPECDECK_HOST": "generic",
        "HOME": str(state),
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    env.setdefault("PEERFORGE_SPEC_DECK_ROOT", str(root))
    return env


class MCPProcess:
    """One long-lived, initialized stdio MCP child with serialized calls."""

    def __init__(self, command: List[str], env: Mapping[str, str]):
        self.command = [str(part) for part in command]
        self.env = dict(env)
        self.proc: Optional[subprocess.Popen] = None
        self.server: Dict[str, Any] = {}
        self.tools: List[Dict[str, Any]] = []
        self.last_error = ""
        self._request_id = 0
        self._lock = threading.RLock()
        self._stderr_lines: List[str] = []
        self._stderr_thread: Optional[threading.Thread] = None

    def ready(self) -> bool:
        return bool(self.proc is not None and self.proc.poll() is None and self.tools)

    def _command_ready(self) -> bool:
        if not self.command:
            return False
        executable = Path(self.command[0])
        if executable.is_absolute():
            return executable.is_file() and os.access(executable, os.X_OK)
        return bool(shutil.which(self.command[0]))

    def _drain_stderr(self, proc: subprocess.Popen) -> None:
        assert proc.stderr is not None
        try:
            for line in proc.stderr:
                self._stderr_lines.append(line.rstrip()[:500])
                keep = self._stderr_lines[-20:]
                self._stderr_lines[:] = keep
        except (OSError, ValueError):
            return

    def _read_response(self, proc: subprocess.Popen, request_id: int,
                       timeout: float) -> Dict[str, Any]:
        assert proc.stdout is not None
        deadline = time.monotonic() + max(0.1, timeout)
        while time.monotonic() < deadline:
            remaining = max(0.0, deadline - time.monotonic())
            ready, _, _ = select.select([proc.stdout], [], [], remaining)
            if not ready:
                break
            line = proc.stdout.readline()
            if not line:
                break
            try:
                payload = json.loads(line)
            except ValueError:
                continue
            if not isinstance(payload, dict):
                continue
            if payload.get("id") == request_id:
                return payload
        raise MCPError("MCP response timed out or stream closed")

    def _terminate_locked(self) -> None:
        proc = self.proc
        self.proc = None
        self.server = {}
        self.tools = []
        if proc is None:
            return
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            try:
                proc.kill()
                proc.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                pass
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            try:
                stream.close()
            except (AttributeError, OSError):
                pass

    def _start_locked(self) -> None:
        self._terminate_locked()
        self.last_error = ""
        self._stderr_lines = []
        if not self._command_ready():
            raise MCPError("SpecDeck MCP command is not installed: %s"
                           % (self.command[0] if self.command else "<missing>"))
        try:
            proc = subprocess.Popen(
                self.command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                env=self.env,
                cwd="/",
            )
        except OSError as exc:
            raise MCPError("%s: %s" % (type(exc).__name__, exc)) from exc
        self.proc = proc
        self._stderr_thread = threading.Thread(target=self._drain_stderr, args=(proc,),
                                               daemon=True)
        self._stderr_thread.start()
        try:
            assert proc.stdin is not None
            self._request_id = 1
            proc.stdin.write(json.dumps({
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "peerforge-specdeck-service", "version": "1"},
                },
            }, separators=(",", ":")) + "\n")
            proc.stdin.flush()
            initialized = self._read_response(proc, 1, 60.0)
            if initialized.get("error") and "result" not in initialized:
                raise MCPError("MCP initialize error: %s" % initialized.get("error"))
            self.server = dict((initialized.get("result") or {}).get("serverInfo") or {})
            proc.stdin.write(json.dumps({
                "jsonrpc": "2.0", "method": "notifications/initialized", "params": {},
            }, separators=(",", ":")) + "\n")
            proc.stdin.flush()
            self._request_id = 2
            proc.stdin.write(json.dumps({
                "jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {},
            }, separators=(",", ":")) + "\n")
            proc.stdin.flush()
            listing = self._read_response(proc, 2, 90.0)
            if listing.get("error"):
                raise MCPError("MCP tools/list error: %s" % listing.get("error"))
            rows = (listing.get("result") or {}).get("tools") or []
            tools: List[Dict[str, Any]] = []
            for row in rows:
                if isinstance(row, Mapping) and row.get("name"):
                    tools.append({"name": str(row["name"]),
                                  "description": str(row.get("description") or "")[:240]})
            if not tools:
                raise MCPError("MCP server returned no tools")
            self.tools = tools
        except Exception as exc:
            self.last_error = str(exc)
            self._terminate_locked()
            if isinstance(exc, MCPError):
                raise
            raise MCPError("%s: %s" % (type(exc).__name__, exc)) from exc

    def start(self) -> bool:
        with self._lock:
            try:
                self._start_locked()
                return True
            except MCPError as exc:
                self.last_error = str(exc)
                return False

    def refresh(self) -> bool:
        with self._lock:
            return self.start()

    def list_tools(self) -> List[Dict[str, Any]]:
        with self._lock:
            if not self.ready() and not self.start():
                raise MCPError(self.last_error or "SpecDeck MCP is not ready")
            return [dict(row) for row in self.tools]

    def call(self, tool: str, arguments: Mapping[str, Any], *, timeout: float = 60.0) -> Any:
        name = str(tool or "").strip()
        if not name:
            raise ValueError("tool name is required")
        with self._lock:
            if not self.ready() and not self.start():
                raise MCPError(self.last_error or "SpecDeck MCP is not ready")
            if name not in {row["name"] for row in self.tools}:
                raise KeyError(name)
            assert self.proc is not None and self.proc.stdin is not None
            self._request_id += 1
            request_id = self._request_id
            self.proc.stdin.write(json.dumps({
                "jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                "params": {"name": name, "arguments": dict(arguments)},
            }, separators=(",", ":")) + "\n")
            self.proc.stdin.flush()
            try:
                reply = self._read_response(self.proc, request_id, timeout)
            except MCPError:
                self.last_error = "MCP call failed; child will be restarted on the next request"
                self._terminate_locked()
                raise
            if reply.get("error"):
                raise MCPError(str(reply.get("error")))
            return reply.get("result")

    def close(self) -> None:
        with self._lock:
            self._terminate_locked()


class Broker:
    """State and long-lived MCP child behind the local HTTP service."""

    def __init__(self, *, root: Path | str | None = None,
                 state_dir: Path | str | None = None,
                 token_file: Path | str | None = None,
                 token: Optional[str] = None,
                 port: int = 0,
                 mcp_command: Optional[List[str]] = None,
                 environ: Optional[Mapping[str, str]] = None):
        base_env = dict(os.environ if environ is None else environ)
        self.root = Path(root or base_env.get("SPECDECK_SYSTEM_ROOT")
                         or base_env.get("PEERFORGE_SPEC_DECK_ROOT") or DEFAULT_ROOT)
        self.state = Path(state_dir or base_env.get("SPECDECK_SERVICE_STATE")
                          or Path.home() / ".local" / "state" / "peerforge-specdeck")
        self.state.mkdir(parents=True, exist_ok=True)
        self.env = _service_env(self.root, self.state, base_env)
        if mcp_command:
            command = [str(part) for part in mcp_command]
        else:
            explicit = str(self.env.get("PEERFORGE_SPEC_DECK_MCP", "") or "").strip()
            if explicit:
                command = [explicit]
            else:
                for candidate in (Path("/usr/bin/specdeck-mcp"),
                                  Path("/usr/local/bin/specdeck-mcp"),
                                  self.root / "bin" / "specdeck-mcp"):
                    if candidate.is_file():
                        command = [str(candidate)]
                        break
                else:
                    command = [str(self.root / "bin" / "specdeck-mcp")]
        self.mcp = MCPProcess(command, self.env)
        if token:
            self.token = str(token)
            self.token_path = Path(token_file) if token_file else self.state / "token"
        else:
            chosen = token_file or self.env.get("PEERFORGE_SPEC_DECK_TOKEN_FILE")
            if chosen:
                self.token_path = Path(chosen).expanduser()
            elif Path("/run/peerforge-specdeck").is_dir() and os.access("/run/peerforge-specdeck", os.W_OK):
                self.token_path = Path("/run/peerforge-specdeck/token")
            else:
                self.token_path = self.state / "token"
            self.token = secrets.token_urlsafe(32)
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.token_path.with_name(self.token_path.name + ".tmp-" + secrets.token_hex(4))
        temporary.write_text(self.token + "\n", encoding="utf-8")
        os.chmod(temporary, 0o644)
        os.replace(temporary, self.token_path)
        self.port = int(port)
        self.started_at = _now()
        self.calls = 0
        self._lock = threading.RLock()

    def warm(self) -> Dict[str, Any]:
        self.mcp.start()
        return self.health()

    def health(self) -> Dict[str, Any]:
        from adverge import specdeck

        try:
            install = specdeck.status(self.env, home=self.state, root=self.root,
                                      include_service=False)
        except Exception as exc:  # noqa: BLE001 - health must stay renderable
            install = {"installed": False, "ready": False,
                       "reason": "status probe failed: %s" % exc}
        with self._lock:
            mcp_ready = self.mcp.ready()
            server = {key: self.mcp.server.get(key)
                      for key in ("name", "title", "version")
                      if self.mcp.server.get(key)}
            return {
                "schema": SCHEMA,
                "service": "specdeck",
                "ready": bool(mcp_ready),
                "mcp_ready": mcp_ready,
                "installed": bool(install.get("installed")),
                "version": install.get("version"),
                "commit": install.get("commit"),
                "root": str(self.root),
                "state": str(self.state),
                "library_root": str(self.state / "library"),
                "reports_root": str(self.state / "reports"),
                "mcp_command": list(self.mcp.command),
                "server": server,
                "tools": len(self.mcp.tools),
                "calls": self.calls,
                "last_error": self.mcp.last_error or str(install.get("reason") or ""),
                "started_at": self.started_at,
                "checked_at": _now(),
            }

    def tools(self) -> List[Dict[str, Any]]:
        return self.mcp.list_tools()

    def call(self, tool: str, arguments: Mapping[str, Any], *, timeout: float = 60.0) -> Any:
        result = self.mcp.call(tool, arguments, timeout=timeout)
        with self._lock:
            self.calls += 1
        return result

    def refresh(self) -> Dict[str, Any]:
        self.mcp.refresh()
        return self.health()

    def close(self) -> None:
        self.mcp.close()


class Handler(BaseHTTPRequestHandler):
    server_version = "PeerForgeSpecDeck/1"
    broker: Broker

    def log_message(self, fmt: str, *args: Any) -> None:  # silence routine HTTP logs
        return

    def _send(self, status: int, payload: Mapping[str, Any]) -> None:
        body = json.dumps(payload, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        supplied = self.headers.get("X-SpecDeck-Token", "")
        return hmac.compare_digest(str(supplied), self.broker.token)

    def _body(self) -> Dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return {}
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError("request body is too large")
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, OSError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def do_GET(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        if path in ("/health", "/status"):
            return self._send(200, self.broker.health())
        if path == "/tools":
            if not self._authorized():
                return self._send(401, {"error": "missing or invalid X-SpecDeck-Token"})
            try:
                tools = self.broker.tools()
            except MCPError as exc:
                return self._send(503, {"ok": False, "error": str(exc)})
            return self._send(200, {"ok": True, "tools": tools})
        return self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if not self._authorized():
            return self._send(401, {"error": "missing or invalid X-SpecDeck-Token"})
        path = urlsplit(self.path).path
        try:
            body = self._body()
        except ValueError as exc:
            return self._send(413, {"error": str(exc)})
        if path == "/refresh":
            return self._send(200, self.broker.refresh())
        if path == "/call":
            tool = str(body.get("tool") or "").strip()
            arguments = body.get("arguments") or {}
            if not tool:
                return self._send(400, {"error": "tool is required"})
            if not isinstance(arguments, Mapping):
                return self._send(400, {"error": "arguments must be a JSON object"})
            try:
                timeout = max(0.2, min(600.0, float(body.get("timeout", 60.0))))
            except (TypeError, ValueError):
                return self._send(400, {"error": "timeout must be a number"})
            try:
                result = self.broker.call(tool, arguments, timeout=timeout)
            except KeyError:
                return self._send(404, {"error": "unknown tool: %s" % tool})
            except TimeoutError:
                return self._send(504, {"error": "SpecDeck tool timed out"})
            except (MCPError, ValueError, OSError) as exc:
                return self._send(502, {"error": str(exc)})
            return self._send(200, {"ok": True, "tool": tool, "result": result})
        return self._send(404, {"error": "not found"})


def make_server(broker: Broker, port: int = 0) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"broker": broker})
    server = ThreadingHTTPServer(("127.0.0.1", int(port)), handler)
    broker.port = server.server_address[1]
    return server


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Warm loopback SpecDeck service")
    parser.add_argument("--port", type=int, default=int(os.environ.get("SPECDECK_SERVICE_PORT", DEFAULT_PORT)))
    parser.add_argument("--root", default=None)
    parser.add_argument("--state", default=None)
    parser.add_argument("--token-file", default=None)
    args = parser.parse_args(argv)
    broker = Broker(root=args.root, state_dir=args.state, token_file=args.token_file,
                    port=args.port)
    # Warm eagerly so the first workflow call does not pay Node/Python startup.
    broker.warm()
    server = make_server(broker, args.port)
    print("peerforge-specdeck: http://127.0.0.1:%d (token %s)"
          % (broker.port, broker.token_path), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        broker.close()
        server.server_close()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
