"""Distributed-tracing primitives for the observability subsystem.

Absolute path:
    /opt/peerforge

Provides nested spans via a context manager, unique trace/span
identifiers, monotonic duration measurement (tolerant of broken wall
clocks), bounded JSONL export with drop-oldest semantics, and a
disabled-by-default-safe tracer that records nothing when disabled.

This module is self-contained and imports only the Python standard library.
"""

from __future__ import annotations

import collections
import json
import os
import secrets
import threading
import time

QUEUE_MAXSIZE_DEFAULT = 10000
MAX_CONCURRENT_AGENTS = 4


def _new_id(bits: int = 64) -> str:
    return format(secrets.randbits(bits), "x")


class Span:
    """A single timed unit of work; use as a context manager."""

    def __init__(self, tracer, name: str, trace_id: str, span_id: str, parent_id=None, attributes=None) -> None:
        self._tracer = tracer
        self.name = name
        self.trace_id = trace_id
        self.span_id = span_id
        self.parent_id = parent_id
        self.attributes = dict(attributes) if isinstance(attributes, dict) else {}
        self._start_mono = time.monotonic()
        self._start_wall = time.time()
        self._end_mono = None
        self._end_wall = None
        self._events: list[dict] = []
        self._finished = False

    def set_attribute(self, key: str, value) -> None:
        """Attach an attribute; non-string keys raise ValueError."""
        if not isinstance(key, str) or not key:
            raise ValueError("attribute key must be a non-empty string")
        if value is None:
            text = ""
        else:
            text = str(value)
        self.attributes[key] = text

    def add_event(self, name: str, attributes=None) -> None:
        """Record a timestamped event inside the span."""
        if not isinstance(name, str) or not name:
            raise ValueError("event name must be a non-empty string")
        payload = dict(attributes) if isinstance(attributes, dict) else {}
        self._events.append({"name": name, "ts": time.time(), "attributes": payload})

    @property
    def duration_seconds(self) -> float:
        """Elapsed seconds from the monotonic clock (never negative)."""
        end = self._end_mono if self._end_mono is not None else time.monotonic()
        duration = end - self._start_mono
        if duration < 0:
            return 0.0
        return duration

    def finish(self) -> dict:
        """Finish the span idempotently and return its exported record."""
        if self._finished:
            return self.to_record()
        self._end_mono = time.monotonic()
        self._end_wall = time.time()
        if self._end_mono < self._start_mono:
            self._end_mono = self._start_mono
        self._finished = True
        record = self.to_record()
        tracer = self._tracer
        if tracer is not None:
            tracer._record_finished(record)
        return record

    def to_record(self) -> dict:
        """Return the span as a JSON-serialisable dict."""
        end_mono = self._end_mono if self._end_mono is not None else time.monotonic()
        duration = end_mono - self._start_mono
        if duration < 0:
            duration = 0.0
        return {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "name": self.name,
            "start_wall": self._start_wall,
            "end_wall": self._end_wall,
            "duration_seconds": duration,
            "attributes": dict(self.attributes),
            "events": [dict(event) for event in self._events],
        }

    def __enter__(self) -> "Span":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        if exc_type is not None:
            self.set_attribute("error", str(exc_value) if exc_value is not None else exc_type.__name__)
        self.finish()
        tracer = self._tracer
        if tracer is not None:
            tracer._pop_span(self)
        return False


class _NoopSpan:
    """Disabled-tracer span: accepts the Span API but records nothing."""

    def __init__(self, name: str = "") -> None:
        self.name = name if isinstance(name, str) else ""
        self.trace_id = ""
        self.span_id = ""
        self.parent_id = None
        self.attributes: dict = {}

    def set_attribute(self, key: str, value) -> None:
        return None

    def add_event(self, name: str, attributes=None) -> None:
        return None

    @property
    def duration_seconds(self) -> float:
        return 0.0

    def finish(self) -> dict:
        return {}

    def to_record(self) -> dict:
        return {}

    def __enter__(self) -> "_NoopSpan":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        return False


class Tracer:
    """Creates nested spans and buffers finished records for JSONL export."""

    def __init__(self, service_name: str = "adverge", enabled: bool = False, queue_maxsize: int = QUEUE_MAXSIZE_DEFAULT) -> None:
        if not isinstance(service_name, str) or not service_name:
            raise ValueError("service_name must be a non-empty string")
        if not isinstance(queue_maxsize, int) or queue_maxsize < 1:
            raise ValueError("queue_maxsize must be a positive int")
        self._service_name = service_name
        self._enabled = bool(enabled)
        self._queue_maxsize = int(queue_maxsize)
        self._lock = threading.RLock()
        self._local = threading.local()
        self._queue: collections.deque[dict] = collections.deque()
        self._dropped_count = 0

    @property
    def enabled(self) -> bool:
        """Whether the tracer records spans."""
        with self._lock:
            return self._enabled

    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable span recording at runtime."""
        with self._lock:
            self._enabled = bool(enabled)

    def _stack(self) -> list:
        stack = getattr(self._local, "stack", None)
        if stack is None:
            stack = []
            self._local.stack = stack
        return stack

    def _pop_span(self, span: Span) -> None:
        stack = getattr(self._local, "stack", None)
        if not stack:
            return
        if stack and stack[-1] is span:
            stack.pop()
            return
        try:
            stack.remove(span)
        except ValueError:
            return None

    def start_span(self, name: str, attributes=None, parent=None):
        """Start a span; returns a no-op span when disabled or name invalid."""
        with self._lock:
            enabled = self._enabled
        if not enabled:
            return _NoopSpan(name if isinstance(name, str) else "")
        if not isinstance(name, str) or not name:
            raise ValueError("span name must be a non-empty string")
        stack = self._stack()
        if parent is not None and isinstance(parent, Span):
            trace_id = parent.trace_id
            parent_id = parent.span_id
        elif stack:
            trace_id = stack[-1].trace_id
            parent_id = stack[-1].span_id
        else:
            trace_id = _new_id(128)
            parent_id = None
        span = Span(
            tracer=self,
            name=name,
            trace_id=trace_id,
            span_id=_new_id(64),
            parent_id=parent_id,
            attributes=attributes,
        )
        stack.append(span)
        return span

    def _record_finished(self, record: dict) -> None:
        with self._lock:
            if not self._enabled:
                return
            if len(self._queue) >= self._queue_maxsize:
                self._queue.popleft()
                self._dropped_count += 1
            envelope = dict(record)
            envelope["service"] = self._service_name
            envelope["export_ts"] = time.time()
            self._queue.append(envelope)

    def active_span(self):
        """Return the innermost active span, or None when the stack is empty."""
        stack = getattr(self._local, "stack", None)
        if not stack:
            return None
        return stack[-1]

    def export(self, path: str | None = None) -> dict:
        """Write buffered span records to JSONL; returns a status dict.

        When ``path`` is None the buffered records are returned without
        clearing the queue. Missing parent directories are created.
        """
        with self._lock:
            records = list(self._queue)
        if path is None:
            return {"flushed": 0, "path": None, "records": records, "dropped_count": self.dropped_count}
        if not isinstance(path, str) or not path:
            raise ValueError("path must be a non-empty string")
        parent = os.path.dirname(os.path.abspath(path))
        try:
            os.makedirs(parent, exist_ok=True)
            with open(path, "a", encoding="utf-8") as handle:
                for record in records:
                    handle.write(json.dumps(record, sort_keys=True, default=str) + "\n")
        except OSError as exc:
            return {"flushed": 0, "path": path, "error": str(exc), "dropped_count": self.dropped_count}
        with self._lock:
            for _ in records:
                if self._queue:
                    self._queue.popleft()
        return {"flushed": len(records), "path": path, "dropped_count": self.dropped_count}

    def load(self, path: str) -> dict:
        """Read span records from JSONL; corrupt lines skipped and counted."""
        loaded = 0
        skipped = 0
        if not isinstance(path, str) or not path:
            raise ValueError("path must be a non-empty string")
        if not os.path.exists(path):
            return {"loaded": 0, "skipped": 0, "missing": True, "path": path}
        try:
            with open(path, "r", encoding="utf-8") as handle:
                lines = handle.readlines()
        except OSError as exc:
            return {"loaded": 0, "skipped": 0, "missing": False, "path": path, "error": str(exc)}
        records = []
        for line in lines:
            text = line.strip()
            if not text:
                continue
            try:
                record = json.loads(text)
            except (json.JSONDecodeError, ValueError):
                skipped += 1
                continue
            if not isinstance(record, dict):
                skipped += 1
                continue
            records.append(record)
            loaded += 1
        with self._lock:
            for record in records:
                if len(self._queue) >= self._queue_maxsize:
                    self._queue.popleft()
                    self._dropped_count += 1
                self._queue.append(record)
        return {"loaded": loaded, "skipped": skipped, "missing": False, "path": path}

    def clear(self) -> None:
        """Discard buffered records and reset the drop counter."""
        with self._lock:
            self._queue.clear()
            self._dropped_count = 0

    @property
    def dropped_count(self) -> int:
        """Number of span records dropped via drop-oldest overflow."""
        with self._lock:
            return self._dropped_count

    @property
    def queue_size(self) -> int:
        """Current number of buffered span records."""
        with self._lock:
            return len(self._queue)


_TRACER_LOCK = threading.RLock()
_TRACER: Tracer | None = None


def get_tracer() -> Tracer:
    """Return the process-wide tracer (disabled by default; safe no-op)."""
    global _TRACER
    with _TRACER_LOCK:
        if _TRACER is None:
            _TRACER = Tracer(enabled=False)
        return _TRACER


def reset_for_tests(enabled: bool = False) -> Tracer:
    """Replace the process-wide tracer; returns the fresh instance."""
    global _TRACER
    with _TRACER_LOCK:
        _TRACER = Tracer(enabled=bool(enabled))
        return _TRACER
