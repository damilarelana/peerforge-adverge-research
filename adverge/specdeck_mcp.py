"""Stdio MCP bridge for the warm SpecDeck service.

``/usr/bin/specdeck-mcp`` is the generic command every MCP-capable harness
launches.  When the packaged warm service is running, this bridge forwards MCP
``tools/list`` and ``tools/call`` over the authenticated loopback service so the
harness, the console and the CLI all read and write the same service-owned
library/report store.  When the service is unavailable, the shell dispatcher
falls back to the direct upstream stdio server.
"""
from __future__ import annotations

import json
import sys
from typing import Any, Dict, Mapping

from adverge import specdeck


def _emit(payload: Mapping[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _error(request_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id,
            "error": {"code": code, "message": message}}


def handle_message(message: Mapping[str, Any]) -> Dict[str, Any] | None:
    """Translate one MCP JSON-RPC message through the warm service.

    Notifications (no id) return None.  The bridge implements the tools surface
    the service exposes; unknown methods return JSON-RPC -32601 rather than a
    fabricated result.
    """
    if not isinstance(message, Mapping):
        return None
    method = str(message.get("method") or "")
    request_id = message.get("id")
    params = message.get("params")
    params = params if isinstance(params, Mapping) else {}
    if not method or method.startswith("notifications/"):
        return None
    if method == "initialize":
        protocol = str(params.get("protocolVersion") or "2024-11-05")
        return {"jsonrpc": "2.0", "id": request_id,
                "result": {
                    "protocolVersion": protocol,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "specdeck-service", "version": "0.1.0"},
                }}
    if method in ("ping", "shutdown"):
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        listed = specdeck.service_tools()
        if not listed.get("ok"):
            return _error(request_id, -32000,
                          str(listed.get("error") or "SpecDeck service unavailable"))
        return {"jsonrpc": "2.0", "id": request_id,
                "result": {"tools": list(listed.get("tools") or [])}}
    if method == "tools/call":
        name = str(params.get("name") or "").strip()
        arguments = params.get("arguments")
        if not name:
            return _error(request_id, -32602, "tool name is required")
        if not isinstance(arguments, Mapping):
            arguments = {}
        called = specdeck.service_call(name, dict(arguments))
        if not called.get("ok"):
            return {"jsonrpc": "2.0", "id": request_id,
                    "result": {"content": [{"type": "text",
                                             "text": str(called.get("error") or "tool failed")}],
                               "isError": True}}
        result = called.get("result")
        if not isinstance(result, Mapping):
            result = {"content": [{"type": "text", "text": json.dumps(result)}]}
        return {"jsonrpc": "2.0", "id": request_id, "result": dict(result)}
    return _error(request_id, -32601, "method not found: %s" % method)


def main() -> int:
    for line in sys.stdin:
        text = line.strip()
        if not text:
            continue
        try:
            message = json.loads(text)
        except ValueError:
            continue
        reply = handle_message(message)
        if reply is not None:
            _emit(reply)
    return 0


if __name__ == "__main__":  # pragma: no cover - stdio entry point
    raise SystemExit(main())
