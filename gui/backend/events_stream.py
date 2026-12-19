#!/usr/bin/env python3
"""Server-sent events for the console (PART 334 §334.2).

The bus (`adverge/bus/events.py`) already carries every engine event, and until
PART 334 nothing outside the process could hear them: the frontend referenced
`/api/v3/events` and no route existed, so a halted run was only visible by
reloading a page that polled.

This module is the bridge, kept deliberately small:

* `sse_frame()` is pure — event name, JSON body, one blank line — so the wire
  format is testable without a socket;
* `Subscriber` registers a bounded queue on the bus, drops the oldest frame when
  a slow client falls behind, and **unregisters on close** so a disconnected tab
  cannot leak a listener into a long-running server;
* the handler is in `main.py`; this module never touches a socket.

Frames carry both the SSE event name and the same `{event, payload}` object in
`data`, so a client that listens generically and a client that uses
`addEventListener("run.halted")` both work.
"""

from __future__ import annotations

import json
import queue
from typing import Any, Dict, Tuple

from adverge.bus.events import register_subscriber, unregister_subscriber

STREAM_PATH = "/api/v3/events"
MAX_QUEUE = 256
HEARTBEAT_SECONDS = 15.0


def sse_frame(event: str, payload: Dict[str, Any], frame_id: Any = None) -> str:
    """One SSE frame. Ends with a blank line, as the format requires."""
    body = json.dumps({"event": str(event), "payload": payload or {}},
                      sort_keys=True, ensure_ascii=False)
    lines = []
    if frame_id is not None:
        lines.append("id: %s" % frame_id)
    lines.append("event: %s" % str(event))
    lines.append("data: %s" % body)
    return "\n".join(lines) + "\n\n"


def heartbeat_comment() -> str:
    """A comment frame. Keeps proxies from closing an idle stream."""
    return ": ping\n\n"


class Subscriber:
    """A bounded bus subscription with an explicit close."""

    def __init__(self, maxsize: int = MAX_QUEUE) -> None:
        self.queue: "queue.Queue[Tuple[str, Dict[str, Any]]]" = queue.Queue(maxsize)
        self.dropped = 0
        self._push = self._make_push()
        register_subscriber(self._push)

    def _make_push(self):
        def _push(event: str, payload: Dict[str, Any]) -> None:
            try:
                self.queue.put_nowait((str(event), dict(payload or {})))
            except queue.Full:
                # A slow client loses the oldest frame, never the newest: the
                # newest is the one that says the run stopped.
                try:
                    self.queue.get_nowait()
                    self.dropped += 1
                except queue.Empty:
                    pass
                try:
                    self.queue.put_nowait((str(event), dict(payload or {})))
                except queue.Full:
                    self.dropped += 1
        return _push

    def get(self, timeout: float):
        """The next frame, or None on timeout."""
        try:
            return self.queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self) -> None:
        unregister_subscriber(self._push)

    def __enter__(self) -> "Subscriber":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()
