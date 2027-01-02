#!/usr/bin/env python3
"""A thin MCP surface for the research session (PART 373).

This is JSON-RPC 2.0, not a second API. Every tool calls the same handler the
console calls, so a change to a route cannot leave MCP behind. The surface is
deliberately small and deliberately boring:

* Eight tools, each returning a documented object. No tool returns the raw
  session file: `research_context` is bounded and paginated; `research_sources`
  is a list of four fields per source.
* Read-only except `research_run` and `research_stop`, which are the two verbs
  the plan allows to mutate.
* The server is loopback-only and the router's origin rule still applies. A
  local process is the trust boundary this build has; the MCP surface does not
  invent an authentication scheme the rest of the console does not use, and it
  says so in its `initialize` result.
* One process-wide rate limiter (5 calls/s, burst 10). A runaway client is
  refused with a JSON-RPC error, not allowed to spend a run's budget.

Three transports carry the same handler set (GAP-UI-10), so a host that cannot
POST JSON still reaches these tools:

* **HTTP** — `POST /mcp`, one JSON-RPC message in, one JSON answer out.
* **SSE** — `GET /mcp/sse` is the stream's discovery handshake (`event:
  endpoint`, then heartbeats); `POST /mcp/sse` answers one exchange as an
  `event: message` frame and closes. `sse_frame`/`mcp_sse_stream` are pure, so
  the wire format is tested without a socket.
* **stdio** — `gui/backend/mcp_stdio.py` reads one JSON-RPC message per line
  from stdin and writes one answer per line to stdout, for hosts that spawn a
  process instead of calling a URL (any MCP stdio host). A notification
  (a message with no `id` whose method begins `notifications/`) is consumed
  silently, as JSON-RPC requires.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

try:  # script invocation
    from research_routes import _ok, _tasks_dir, _read_json
    from research_ux_routes import (h_research_evidence, h_research_export,
                                    h_research_report, h_research_tree)
    from ask_routes import h_research_ask, h_research_stop
except ImportError:  # package invocation
    from gui.backend.research_routes import _ok, _tasks_dir, _read_json
    from gui.backend.research_ux_routes import (h_research_evidence,
                                                h_research_export,
                                                h_research_report,
                                                h_research_tree)
    from gui.backend.ask_routes import h_research_ask, h_research_stop

# The packaged version, imported rather than typed: a literal here went stale
# once already (the `initialize` result claimed a version the tree did not ship).
from adverge.retrieval.version import VERSION as PACKAGE_VERSION

MAX_RESPONSE_BYTES = 1024 * 1024
MAX_CONTEXT_CHARS = 12000
TOOL_NAMES = ("research_run", "research_status", "research_sources",
              "research_evidence", "research_context", "research_report",
              "research_tree", "research_stop")


class _Limiter:
    def __init__(self, rps: float = 5.0, burst: float = 10.0):
        self.rps = float(rps)
        self.capacity = float(burst)
        self.tokens = float(burst)
        self.last = time.monotonic()
        self.lock = threading.Lock()

    def take(self) -> bool:
        with self.lock:
            now = time.monotonic()
            self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rps)
            self.last = now
            if self.tokens >= 1.0:
                self.tokens -= 1.0
                return True
            return False


_LIMITER = _Limiter()


def _error(req_id, code: int, message: str, data=None) -> tuple:
    payload = {"jsonrpc": "2.0", "id": req_id,
               "error": {"code": code, "message": message}}
    if data is not None:
        payload["error"]["data"] = data
    return 200, payload


def _result(req_id, result) -> tuple:
    return 200, {"jsonrpc": "2.0", "id": req_id, "result": result}


def _bounded(payload):
    """Make a response fit 1 MB. Lists are truncated by tail, with a count."""
    raw = json.dumps(payload)
    if len(raw.encode("utf-8")) <= MAX_RESPONSE_BYTES:
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("items"), list):
        items = payload["items"]
        keep = items[:max(1, len(items) // 2)]
        return _bounded(dict(payload, items=keep, truncated=True,
                             total=len(items)))
    return {"truncated": True,
            "note": "response exceeded 1 MB; ask for a narrower tool or page",
            "preview": raw[:4096]}


def _task_dir(task_id: str):
    if not task_id:
        return None
    path = _tasks_dir() / str(task_id)
    return path if path.is_dir() else None


def _state(task_dir) -> dict:
    return _read_json(Path(task_dir) / "research_session.json") or {}


def _sources(task_dir, offset: int = 0, limit: int = 50) -> dict:
    state = _state(task_dir)
    records = [r for r in (state.get("records") or []) if isinstance(r, dict)]
    rows = []
    for rec in records[offset:offset + limit]:
        rows.append({"source_id": rec.get("id"),
                     "title": rec.get("title"),
                     "url": rec.get("url") or rec.get("source_url") or "",
                     "verdict": rec.get("verdict"),
                     "evidence_level": rec.get("evidence_level"),
                     "retracted": rec.get("retracted")})
    return {"task_id": task_dir.name, "items": rows,
            "offset": offset, "next_offset": offset + len(rows)
            if offset + len(rows) < len(records) else None,
            "total": len(records)}


def _context(task_dir, source_id: str, start: int = 0,
             max_chars: int = MAX_CONTEXT_CHARS) -> dict:
    state = _state(task_dir)
    record = next((r for r in (state.get("records") or [])
                   if isinstance(r, dict) and str(r.get("id")) == str(source_id)), None)
    if record is None:
        return {"error": "unknown_source", "source_id": source_id}
    text = str(record.get("text") or "")
    if not text and isinstance(record.get("sections"), dict):
        text = "\n\n".join(str(v) for v in record["sections"].values())
    start = max(0, int(start or 0))
    max_chars = max(1, min(int(max_chars or MAX_CONTEXT_CHARS), MAX_CONTEXT_CHARS))
    chunk = text[start:start + max_chars]
    next_start = start + len(chunk) if start + len(chunk) < len(text) else None
    return {"source_id": source_id, "content": chunk,
            "content_length": len(text), "returned_chars": len(chunk),
            "next_start": next_start, "is_truncated": next_start is not None,
            "title": record.get("title"), "url": record.get("url"),
            "authority": record.get("authority")}


def _call_tool(name: str, args: dict) -> tuple:
    args = args if isinstance(args, dict) else {}
    if name == "research_run":
        question = str(args.get("question") or "").strip()
        if not question:
            return 400, {"error": "question is required"}
        status, reply = h_research_ask({
            "task": question,
            "mode": args.get("mode") or "swarm_convergence",
            "category": args.get("category") or "general",
            "source_types": args.get("source_types"),
            "depth": args.get("depth"),
            "output_format": args.get("output_format"),
            "run_mode": args.get("run_mode") or "background",
        })
        return status, reply
    if name == "research_status":
        try:
            from research_routes import h_research_status
        except ImportError:  # pragma: no cover
            from gui.backend.research_routes import h_research_status
        task_id = str(args.get("task_id") or "")
        status, reply = h_research_status({"task_id": task_id} if task_id else None)
        if status != 200:
            return status, {"error": "unknown_task", "task_id": task_id}
        payload = (reply or {}).get("payload") or reply or {}
        return 200, {
            "task_id": payload.get("session"),
            "phase": payload.get("phase"),
            "round": payload.get("round"),
            "records": payload.get("records"),
            "refutation": payload.get("refutation"),
            "run_mode": payload.get("run_mode"),
            "plan_version": payload.get("plan_version"),
            "source_types": payload.get("source_types"),
            "report_counts": payload.get("report_counts"),
        }
    if name == "research_sources":
        task_dir = _task_dir(str(args.get("task_id") or ""))
        if task_dir is None:
            return 404, {"error": "unknown_task"}
        return 200, _sources(task_dir, int(args.get("offset") or 0),
                             int(args.get("limit") or 50))
    if name == "research_evidence":
        task_dir = _task_dir(str(args.get("task_id") or ""))
        if task_dir is None:
            return 404, {"error": "unknown_task"}
        if args.get("claim_id"):
            from adverge.retrieval.report import find_claim
            claim = find_claim(task_dir, str(args["claim_id"]))
            return (200, {"claim": claim}) if claim else (404, {"error": "unknown_claim"})
        status, reply = h_research_evidence({"task_id": task_dir.name,
                                             "node_id": args.get("node_id")})
        return status, reply.get("payload", reply) if isinstance(reply, dict) else reply
    if name == "research_context":
        task_dir = _task_dir(str(args.get("task_id") or ""))
        if task_dir is None:
            return 404, {"error": "unknown_task"}
        return 200, _context(task_dir, str(args.get("source_id") or ""),
                             int(args.get("start") or 0),
                             int(args.get("max_chars") or MAX_CONTEXT_CHARS))
    if name == "research_report":
        task_dir = _task_dir(str(args.get("task_id") or ""))
        if task_dir is None:
            return 404, {"error": "unknown_task"}
        from adverge.retrieval.report import ensure_report
        ensure_report(task_dir)
        status, reply = h_research_report({"task_id": task_dir.name})
        if status != 200:
            return status, {"error": "no_report"}
        report = (reply.get("payload") or {}).get("report") or {}
        return 200, {"task_id": task_dir.name,
                     "report_markdown": report.get("markdown", ""),
                     "claim_source_map": report.get("claim_source_map", []),
                     "counts": report.get("counts", {})}
    if name == "research_tree":
        task_dir = _task_dir(str(args.get("task_id") or ""))
        if task_dir is None:
            return 404, {"error": "unknown_task"}
        status, reply = h_research_tree({"task_id": task_dir.name})
        return status, (reply.get("payload") if isinstance(reply, dict) else reply)
    if name == "research_stop":
        task_id = str(args.get("task_id") or "")
        status, reply = h_research_stop({"task_id": task_id})
        if isinstance(reply, dict) and "payload" in reply:
            return status, reply["payload"]
        return status, reply
    return 404, {"error": "unknown_tool", "tool": name}


def _schema() -> list:
    def row(name, description, props, required=()):
        return {"name": name, "description": description,
                "inputSchema": {"type": "object", "properties": props,
                                "required": list(required)}}
    return [
        row("research_run", "Start a research run. Returns its task id; the run is asynchronous.",
            {"question": {"type": "string"},
             "mode": {"type": "string"},
             "source_types": {"type": "array", "items": {"type": "string"}},
             "depth": {"type": "string", "enum": ["standard", "deep"]},
             "output_format": {"type": "string", "enum": ["prose", "table", "both"]},
             "run_mode": {"type": "string", "enum": ["live", "background", "auto_kill"]}},
            ["question"]),
        row("research_status", "Phase and counts for one run, or the newest run.",
            {"task_id": {"type": "string"}}),
        row("research_sources", "The retrieved sources, paginated.",
            {"task_id": {"type": "string"}, "offset": {"type": "integer"},
             "limit": {"type": "integer"}}, ["task_id"]),
        row("research_evidence", "Evidence for a node or a claim.",
            {"task_id": {"type": "string"}, "node_id": {"type": "string"},
             "claim_id": {"type": "string"}}, ["task_id"]),
        row("research_context", "A bounded, paginated chunk of one source.",
            {"task_id": {"type": "string"}, "source_id": {"type": "string"},
             "start": {"type": "integer"}, "max_chars": {"type": "integer"}},
            ["task_id", "source_id"]),
        row("research_report", "The report and its claim-source map.",
            {"task_id": {"type": "string"}}, ["task_id"]),
        row("research_tree", "The run's question → round → source tree.",
            {"task_id": {"type": "string"}}, ["task_id"]),
        row("research_stop", "Request a cooperative stop.",
            {"task_id": {"type": "string"}}, ["task_id"]),
    ]


def h_mcp(body):
    if not _LIMITER.take():
        return _error(None, -32000, "rate_limited")
    if not isinstance(body, dict):
        return _error(None, -32600, "Invalid Request")
    req_id = body.get("id")
    if body.get("jsonrpc") != "2.0":
        return _error(req_id, -32600, "Invalid Request")
    method = str(body.get("method") or "")
    params = body.get("params") or {}
    if method == "initialize":
        return _result(req_id, {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "peerforge-adverge-research", "version": PACKAGE_VERSION},
            "instructions": ("Loopback research console. Tools read the same artifacts "
                             "the console reads; only research_run and research_stop "
                             "change state. This server has no separate authentication: "
                             "the router's loopback-only origin rule is the boundary."),
        })
    if method == "tools/list":
        return _result(req_id, {"tools": _schema()})
    if method == "tools/call":
        name = str((params or {}).get("name") or "")
        if name not in TOOL_NAMES:
            return _error(req_id, -32601, "Unknown tool", {"tool": name})
        status, payload = _call_tool(name, (params or {}).get("arguments") or {})
        text = json.dumps(_bounded(payload), ensure_ascii=False)
        if status >= 400 and isinstance(payload, dict) and "error" in payload:
            return _error(req_id, -32000, str(payload.get("error")),
                          {"status": status, "detail": payload})
        return _result(req_id, {"content": [{"type": "text", "text": text}],
                                "isError": False})
    return _error(req_id, -32601, "Method not found", {"method": method})


# ── SSE transport (GAP-UI-10) ──────────────────────────────────────────────
# The stream is the same JSON-RPC answer, framed instead of returned as a JSON
# body. `GET` is the discovery handshake every SSE host expects first; `POST`
# is the one-exchange form ("streamable HTTP"), where the answer is the message
# frame and the connection closes after it.
SSE_PATH = "/mcp/sse"
SSE_ENDPOINT = "/mcp/sse"


def sse_frame(payload) -> str:
    """One SSE frame carrying a JSON-RPC message. Pure, so it is tested without
    a socket. The blank line is part of the SSE format, not decoration."""
    return ("event: message\ndata: "
            + json.dumps(payload, ensure_ascii=False) + "\n\n")


def mcp_sse_stream(body) -> str:
    """Answer one JSON-RPC message as a `text/event-stream` body.

    The rate limiter, the schema, the error codes and the tools are exactly the
    HTTP path's: this function is a transport wrapper over `h_mcp`, never a
    second handler. A malformed body still gets a JSON-RPC error frame.
    """
    try:
        _status, payload = h_mcp(body)
    except Exception as exc:  # noqa: BLE001 - a transport never dies on one message
        _status, payload = _error(None, -32603, "Internal error",
                                  {"detail": type(exc).__name__})
    return sse_frame(payload)


def h_mcp_sse(body):
    """The `POST /mcp/sse` route entry point.

    The router's contract is `(status, payload)`; the SSE body is written by the
    transport in `main.py` (which must send `Content-Type: text/event-stream`
    instead of JSON). This handler is the JSON-RPC answer the transport frames,
    kept here so a route test can call the exchange without a socket.
    """
    return h_mcp(body)


ROUTES_EXTENSION = {
    "mcp": {"method": "POST", "path": "/mcp", "handler": h_mcp},
    "mcp/sse": {"method": "POST", "path": SSE_PATH, "handler": h_mcp_sse},
}
