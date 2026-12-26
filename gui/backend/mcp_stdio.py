#!/usr/bin/env python3
"""MCP over stdio for the research session (GAP-UI-10, PART 373's MCP surface).

A desktop MCP host spawns this file as a child process and speaks JSON-RPC 2.0
over its pipes: one message per line on stdin, one answer per line on stdout.
This module is transport only. Every method and every tool is answered by
`mcp_routes.h_mcp`, the same handler `POST /mcp` uses, so the stdio host sees the
eight tools the HTTP host sees and a change to a tool cannot leave one of them
behind.

Three wire rules, all of them JSON-RPC's rather than this file's invention:

* A **request** (a message with an `id`) always gets exactly one line back, even
  when the answer is an error (`-32700` parse error, `-32600` invalid request,
  `-32601` unknown method). A host that reads silence for a bad frame hangs.
* A **notification** (no `id`, method begins `notifications/`) gets no answer at
  all. `initialize` is a request; the `notifications/initialized` that MCP hosts
  send after it must be consumed silently, because replying to a notification is
  a protocol error.
* **stdout is the wire.** Nothing else may print to it: a banner or a debug line
  corrupts the stream for every later message. Diagnostics go to stderr.

Run it directly (the script's directory is on `sys.path`):

    python3 gui/backend/mcp_stdio.py

or as a module from the repository root:

    python3 -m gui.backend.mcp_stdio
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

# The process must be able to import `adverge` (for the packaged version in the
# `initialize` result) from whichever directory the host chooses as cwd.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:  # script invocation: gui/backend is on sys.path
    from mcp_routes import h_mcp
except ImportError:  # package invocation: `python3 -m gui.backend.mcp_stdio`
    from gui.backend.mcp_routes import h_mcp

PARSE_ERROR = -32700
INVALID_REQUEST = -32600


def _error(req_id, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id,
            "error": {"code": code, "message": message}}


def _is_notification(message: Dict[str, Any]) -> bool:
    return ("id" not in message
            and str(message.get("method") or "").startswith("notifications/"))


def handle_message(message: Any) -> Optional[Dict[str, Any]]:
    """One decoded JSON-RPC message -> one answer, or None for a notification.

    A JSON-RPC batch (an array) is answered with an array, as the spec requires
    for requests; a batch of only notifications yields `None`. Anything that is
    not an object is an Invalid Request, never a crash.
    """
    if isinstance(message, list):
        answers = [handle_message(entry) for entry in message]
        kept = [answer for answer in answers if answer is not None]
        return kept or None
    if not isinstance(message, dict):
        return _error(None, INVALID_REQUEST, "Invalid Request")
    if _is_notification(message):
        return None
    status, payload = h_mcp(message)
    # `h_mcp` already returns the JSON-RPC envelope for every input; the status
    # is transport metadata (200 for a well-formed call, including tool errors).
    del status
    return payload if isinstance(payload, dict) else _error(
        message.get("id"), INVALID_REQUEST, "Invalid Request")


def handle_line(line: str) -> Optional[Dict[str, Any]]:
    """One input line -> one answer. A blank line is ignored; bad JSON is a
    `-32700` Parse error with a null id, which is what a host can act on."""
    text = (line or "").strip()
    if not text:
        return None
    try:
        message = json.loads(text)
    except ValueError:
        return _error(None, PARSE_ERROR, "Parse error")
    return handle_message(message)


def serve(stdin=None, stdout=None) -> int:
    """The read-line -> handler -> write-line loop. Returns the answers written.

    Injectable streams make the round-trip testable without a pipe: the same
    function the process runs is the function the test drives with `StringIO`.
    A writer that fails (the host closed) ends the loop rather than raising into
    the process; stdout flushes per answer so a host never waits on a buffer.
    """
    reader = stdin if stdin is not None else sys.stdin
    writer = stdout if stdout is not None else sys.stdout
    written = 0
    for line in reader:
        answer = handle_line(line)
        if answer is None:
            continue
        try:
            writer.write(json.dumps(answer, ensure_ascii=False) + "\n")
            writer.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            break
        written += 1
    return written


def main(argv=None) -> int:
    del argv
    try:
        serve()
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
