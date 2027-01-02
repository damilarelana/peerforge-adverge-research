"""SSE reader and bounded event ring for ``/api/v3/events``.

The service stream has no replay or history: after a reconnect the client must
re-read the contract/status endpoints to fill the gap instead of claiming it
saw missed frames. The event ring is bounded (10,000 frames by default), keeps
the newest frame when full, drops the oldest and exposes the dropped count so
the activity pane can show ``N events hidden (ring limit)``.

The parser is pure and incremental so wire-format tests need no socket.
"""
from __future__ import annotations

import json
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Deque, Dict, Iterable, List, Optional, Tuple

from adverge_tui import policy

EVENT_RING_CAPACITY = 10_000
HEARTBEAT_SECONDS = 15.0
STALE_AFTER_SECONDS = 45.0
RECONNECT_CAP_SECONDS = 30.0


@dataclass
class SSEFrame:
    event: str
    payload: Dict[str, Any]
    frame_id: Optional[str] = None
    received_at: float = 0.0
    raw_data: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"event": self.event, "payload": policy.redact_value(self.payload),
                "id": self.frame_id, "received_at": self.received_at}


class SSEParser:
    """Incremental SSE parser: feed lines, receive frames."""

    def __init__(self, now: Callable[[], float] = time.time) -> None:
        self._now = now
        self._event = ""
        self._data: List[str] = []
        self._id: Optional[str] = None
        self.last_heartbeat = now()
        self.last_line_at = now()

    def reset(self) -> None:
        self._event = ""
        self._data = []
        self._id = None

    def feed_line(self, raw: Any) -> Optional[SSEFrame]:
        if isinstance(raw, (bytes, bytearray)):
            line = bytes(raw).decode("utf-8", errors="replace")
        else:
            line = str(raw)
        line = line.rstrip("\r\n")
        now = self._now()
        self.last_line_at = now
        if line == "":
            return self._dispatch(now)
        if line.startswith(":"):
            # Comment frame / heartbeat.
            self.last_heartbeat = now
            return None
        if ":" in line:
            field_name, value = line.split(":", 1)
            if value.startswith(" "):
                value = value[1:]
        else:
            field_name, value = line, ""
        if field_name == "event":
            self._event = value
        elif field_name == "data":
            self._data.append(value)
        elif field_name == "id":
            self._id = value
        # Unknown SSE fields (retry) are ignored safely.
        return None

    def _dispatch(self, now: float) -> Optional[SSEFrame]:
        if not self._data and not self._event:
            self.reset()
            return None
        data_text = "\n".join(self._data)
        event = self._event or "message"
        payload: Dict[str, Any]
        try:
            parsed = json.loads(data_text) if data_text else {}
            if isinstance(parsed, dict):
                # The service wraps {event, payload}; both shapes are accepted.
                if "payload" in parsed and isinstance(parsed.get("payload"), dict):
                    payload = dict(parsed["payload"])
                else:
                    payload = parsed
                if not event or event == "message":
                    event = str(parsed.get("event") or event)
            else:
                payload = {"value": parsed}
        except (ValueError, TypeError):
            payload = {"raw": data_text[:2000]}
        frame = SSEFrame(event=event, payload=policy.redact_value(payload),
                         frame_id=self._id, received_at=now, raw_data=data_text)
        self.reset()
        return frame


class EventRing:
    """Bounded ring: newest kept, oldest dropped with an honest visible count."""

    def __init__(self, capacity: int = EVENT_RING_CAPACITY) -> None:
        self.capacity = max(1, int(capacity))
        self._frames: Deque[SSEFrame] = deque()
        self._lock = threading.Lock()
        self.dropped = 0

    def append(self, frame: SSEFrame) -> None:
        with self._lock:
            if len(self._frames) >= self.capacity:
                self._frames.popleft()
                self.dropped += 1
            self._frames.append(frame)

    def extend(self, frames: Iterable[SSEFrame]) -> None:
        for frame in frames:
            self.append(frame)

    def clear(self) -> None:
        with self._lock:
            self._frames.clear()

    def frames(self, limit: Optional[int] = None) -> List[SSEFrame]:
        with self._lock:
            rows = list(self._frames)
        if limit is not None and limit >= 0:
            return rows[-limit:] if limit else []
        return rows

    def __len__(self) -> int:
        with self._lock:
            return len(self._frames)

    @property
    def hidden(self) -> int:
        return self.dropped

    def hidden_marker(self) -> str:
        if not self.dropped:
            return ""
        return "%d events hidden (ring limit)" % self.dropped


class LineRing:
    """Bounded transcript/line ring (2,000 lines) with a visible dropped count."""

    def __init__(self, capacity: int = 2_000) -> None:
        self.capacity = max(1, int(capacity))
        self._lines: Deque[str] = deque()
        self.dropped = 0

    def append(self, line: Any) -> None:
        if len(self._lines) >= self.capacity:
            self._lines.popleft()
            self.dropped += 1
        self._lines.append(str(line))

    def extend(self, lines: Iterable[Any]) -> None:
        for line in lines:
            self.append(line)

    def clear(self) -> None:
        self._lines.clear()
        self.dropped = 0

    def lines(self) -> List[str]:
        return list(self._lines)

    @property
    def hidden(self) -> int:
        return self.dropped

    def hidden_marker(self) -> str:
        if not self.dropped:
            return ""
        return "%d lines hidden (ring limit)" % self.dropped

    def __len__(self) -> int:
        return len(self._lines)


def backoff_delay(attempt: int, cap: float = RECONNECT_CAP_SECONDS) -> float:
    """Exponential reconnect backoff, capped at ``cap`` seconds."""
    return float(min(float(cap), 2.0 ** max(0, int(attempt))))


class SSEClient:
    """Background SSE reader with reconnect, staleness and gap callbacks.

    The reader is optional and never stops a run. ``on_reconnect`` is called
    after a reconnect so the caller can refresh the contract/status reads that
    fill the replay gap.
    """

    def __init__(self, http_client: Any, ring: Optional[EventRing] = None,
                 on_frame: Optional[Callable[[SSEFrame], None]] = None,
                 on_reconnect: Optional[Callable[[], None]] = None,
                 on_state: Optional[Callable[[str], None]] = None,
                 stale_after: float = STALE_AFTER_SECONDS,
                 cap: float = RECONNECT_CAP_SECONDS,
                 now: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.http = http_client
        self.ring = ring if ring is not None else EventRing()
        self.on_frame = on_frame
        self.on_reconnect = on_reconnect
        self.on_state = on_state
        self.stale_after = float(stale_after)
        self.cap = float(cap)
        self._now = now
        self._sleep = sleep
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.connected = False
        self.stale = False
        self.reconnects = 0
        self.last_heartbeat = now()
        self.last_error = ""

    @property
    def dropped_frames(self) -> int:
        return self.ring.dropped

    def _set_state(self, state: str) -> None:
        if self.on_state is not None:
            try:
                self.on_state(state)
            except Exception:
                pass

    def read_stream(self, stream: Any) -> int:
        """Read one connection until EOF/stop; detect >45 s heartbeat silence.

        Only SSE comment frames (the service's ``: ping`` heartbeat) reset the
        heartbeat clock. A stream that delivers events but no heartbeat for
        longer than ``stale_after`` is marked stale so the UI can show it and
        reconnect; the ring keeps whatever frames were already recorded.
        """
        parser = SSEParser(now=time.time)
        count = 0
        now = self._now
        last_heartbeat = now()
        self.last_heartbeat = last_heartbeat
        self.stale = False
        try:
            iterator = iter(stream)
            for raw in iterator:
                if self._stop.is_set():
                    break
                line = (bytes(raw).decode("utf-8", errors="replace")
                        if isinstance(raw, (bytes, bytearray)) else str(raw))
                if line.lstrip().startswith(":"):
                    last_heartbeat = now()
                    self.last_heartbeat = last_heartbeat
                frame = parser.feed_line(raw)
                if frame is not None:
                    self.ring.append(frame)
                    count += 1
                    if self.on_frame is not None:
                        self.on_frame(frame)
                if now() - last_heartbeat > self.stale_after:
                    self.stale = True
                    self.connected = False
                    self._set_state("stale")
                    break
        finally:
            close = getattr(stream, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass
        return count

    def run_once(self, timeout: float = 30.0) -> int:
        """Open one stream and read it. Useful for tests and manual polling."""
        stream = self.http.open_sse(timeout=timeout)
        self.connected = True
        self.stale = False
        self.last_error = ""
        self._set_state("connected")
        try:
            return self.read_stream(stream)
        except Exception as exc:  # noqa: BLE001 - a stream failure is state
            self.last_error = "%s: %s" % (type(exc).__name__, exc)
            self.connected = False
            self._set_state("disconnected")
            return 0

    def _loop(self) -> None:
        attempt = 0
        first = True
        while not self._stop.is_set():
            if not first:
                self.reconnects += 1
                if self.on_reconnect is not None:
                    try:
                        self.on_reconnect()
                    except Exception:
                        pass
            first = False
            self.run_once()
            if self._stop.is_set():
                break
            delay = backoff_delay(attempt, self.cap)
            attempt = min(attempt + 1, 16)
            self._set_state("reconnecting")
            self._stop.wait(delay)

    def start(self) -> "SSEClient":
        if self._thread is not None and self._thread.is_alive():
            return self
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="adverge-tui-sse",
                                        daemon=True)
        self._thread.start()
        return self

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        self._thread = None

    def snapshot_state(self) -> Dict[str, Any]:
        return {
            "connected": self.connected,
            "stale": self.stale,
            "reconnects": self.reconnects,
            "dropped_frames": self.dropped_frames,
            "ring_hidden": self.ring.hidden,
            "ring_hidden_marker": self.ring.hidden_marker(),
            "last_error": self.last_error,
        }
