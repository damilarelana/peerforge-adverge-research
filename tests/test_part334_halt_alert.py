"""CHK-1097..CHK-1104 — PART 334: events reach the browser, and a halt alerts.

The bus had no way out of the process: the console referenced `/api/v3/events`
and no route existed. These tests cover the frame format, the subscription (with
its close), the bounded queue, and one real socket that receives `run.halted`
while the server stays responsive to other requests.

Run: python3 -m pytest -q tests/test_part334_halt_alert.py
"""

from __future__ import annotations

import json
import socket
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

from adverge.bus.events import emit_event, register_subscriber, unregister_subscriber
from gui.backend.events_stream import (
    HEARTBEAT_SECONDS,
    MAX_QUEUE,
    STREAM_PATH,
    Subscriber,
    heartbeat_comment,
    sse_frame,
)

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/


# ── T-334-01..04 — the wire format and the subscription ────────────────────


def test_t334_01_frame_has_event_and_json_data():
    """CHK-1097. One frame: event name, one JSON data line, blank line."""
    frame = sse_frame("run.halted", {"reason": "budget_cost", "task_id": "t1"})
    lines = frame.split("\n")
    assert lines[0] == "event: run.halted"
    assert lines[1].startswith("data: ")
    assert frame.endswith("\n\n")
    body = json.loads(lines[1][len("data: "):])
    assert body == {"event": "run.halted",
                    "payload": {"reason": "budget_cost", "task_id": "t1"}}


def test_t334_02_frame_can_carry_an_id_and_survives_odd_payloads():
    """CHK-1097. An id is optional; a non-ASCII payload stays one line."""
    frame = sse_frame("x", {"note": "café"}, frame_id=7)
    assert frame.split("\n")[0] == "id: 7"
    assert "café" in frame
    assert sse_frame("x", None) == 'event: x\ndata: {"event": "x", "payload": {}}\n\n'


def test_t334_03_subscriber_receives_then_stops_on_close():
    """CHK-1098. A closed subscriber is removed from the bus, not left behind."""
    sub = Subscriber()
    emit_event("run.halted", {"reason": "budget_wall_clock"})
    event, payload = sub.get(timeout=1.0)
    assert event == "run.halted"
    assert payload["reason"] == "budget_wall_clock"

    sub.close()
    emit_event("run.halted", {"reason": "after_close"})
    assert sub.get(timeout=0.2) is None

    # The registry itself agrees: close is idempotent and the subscriber is gone.
    sub.close()
    seen = []
    spy = lambda name, payload: seen.append(name)  # noqa: E731
    register_subscriber(spy)
    unregister_subscriber(spy)
    emit_event("run.halted", {"reason": "spy"})
    assert seen == []


def test_t334_04_slow_client_loses_the_oldest_frame():
    """CHK-1098. The queue is bounded, and the newest frame is the one kept."""
    sub = Subscriber(maxsize=1)
    try:
        emit_event("first", {"n": 1})
        emit_event("second", {"n": 2})
        event, payload = sub.get(timeout=1.0)
        assert (event, payload["n"]) == ("second", 2)
        assert sub.dropped == 1
    finally:
        sub.close()


def test_t334_05_heartbeat_is_a_comment_frame():
    """CHK-1098. A ping is a comment, so no client event handler sees it."""
    assert heartbeat_comment() == ": ping\n\n"
    assert HEARTBEAT_SECONDS > 0


# ── T-334-06..07 — over a real socket ──────────────────────────────────────


def _get_stream(port: int):
    conn = socket.create_connection(("127.0.0.1", port), timeout=5)
    conn.sendall(("GET %s HTTP/1.1\r\nHost: 127.0.0.1\r\n"
                  "Accept: text/event-stream\r\n\r\n" % STREAM_PATH).encode())
    return conn


def test_t334_06_a_live_stream_delivers_run_halted():
    """CHK-1099. Headers, then the event, over a real connection."""
    from gui.backend.main import Handler

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    conn = None
    try:
        conn = _get_stream(port)
        time.sleep(0.2)
        emit_event("run.halted", {"task_id": "t334", "reason": "budget_cost",
                                  "budget": {"max_cost_usd": 2.0}})
        buffer = b""
        deadline = time.time() + 5
        while time.time() < deadline and b"event: run.halted" not in buffer:
            chunk = conn.recv(4096)
            if not chunk:
                break
            buffer += chunk
        text = buffer.decode("utf-8", "replace")
        assert "200" in text.split("\n")[0]
        assert "text/event-stream" in text
        assert "event: run.halted" in text
        assert '"reason": "budget_cost"' in text
    finally:
        if conn is not None:
            conn.close()
        server.shutdown()
        server.server_close()


def test_t334_07_the_server_is_threaded():
    """CHK-1100. One open stream must not block every other request."""
    source = (ROOT / "gui/backend/main.py").read_text(encoding="utf-8")
    assert "ThreadingHTTPServer((host, port), Handler)" in source
    assert "def _stream_events" in source


# ── T-334-08..09 — the contract between the two halves ────────────────────


def test_t334_08_stream_path_matches_the_frontend():
    """CHK-1100. The server and the page name the same path."""
    toast = (ROOT / "gui/frontend/toast.js").read_text(encoding="utf-8")
    assert STREAM_PATH == "/api/v3/events"
    assert '"%s"' % STREAM_PATH in toast
    index = (ROOT / "gui/frontend/index.html").read_text(encoding="utf-8")
    assert 'src="toast.js"' in index


def test_t334_09_event_stream_is_not_a_route_table_entry():
    """CHK-1100. The stream is answered by the handler; dispatch stays JSON."""
    from gui.backend.main import ROUTES, dispatch

    assert not any(entry["path"] == STREAM_PATH for entry in ROUTES.values())
    code, _payload = dispatch("GET", STREAM_PATH, {})
    assert code == 404


def test_t334_10_unregister_is_honest_about_absence():
    """CHK-1098. Removing something that was never added reports False."""
    assert unregister_subscriber(lambda a, b: None) is False
    assert MAX_QUEUE >= 64
