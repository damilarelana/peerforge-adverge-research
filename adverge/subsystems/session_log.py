#!/usr/bin/env python3
"""Append-only session log with a bounded in-memory cache.

The historical `_cache` annotation had no initializer. This version initialises
it, bounds it, and keeps the log file as the durable source of truth. Corrupt
lines fail closed with their line numbers instead of silently dropping history.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class SessionEvent:
    event_id: str
    type: str
    timestamp: str
    payload: Dict[str, Any]
    session_id: str
    sequence: int


@dataclass
class Message:
    role: str
    content: str
    timestamp: str
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_call_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class SessionLog:
    """Append-only log; `derive_messages()` is the context projection."""

    def __init__(self, session_id: str, log_path: Path, max_cache: int = 10_000):
        self.session_id = session_id
        self.log_path = Path(log_path)
        self._cache: List[SessionEvent] = []
        self._max_cache = max(1, int(max_cache))
        self._sequence_counter = 0
        self._lock = threading.Lock()
        self._load_existing()

    def _load_existing(self) -> None:
        if not self.log_path.exists():
            return
        corrupt: List[int] = []
        try:
            with self.log_path.open("r", encoding="utf-8") as handle:
                for number, line in enumerate(handle, 1):
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except ValueError:
                        corrupt.append(number)
                        continue
                    if data.get("session_id") != self.session_id:
                        continue
                    event = SessionEvent(**data)
                    self._cache.append(event)
                    self._sequence_counter = max(
                        self._sequence_counter, event.sequence + 1
                    )
        except OSError as exc:
            raise RuntimeError(f"E-LOG-READ: {self.log_path}: {exc}") from exc
        if corrupt:
            raise RuntimeError(f"E-LOG-CORRUPT: {self.log_path} bad lines {corrupt}")

    def append(self, event_type: str, payload: Dict[str, Any]) -> SessionEvent:
        with self._lock:
            digest = hashlib.sha256(
                f"{self.session_id}:{self._sequence_counter}:{event_type}".encode()
            ).hexdigest()[:10]
            event = SessionEvent(
                event_id=f"evt-{digest}",
                type=event_type,
                timestamp=datetime.now(timezone.utc).isoformat(),
                payload=dict(payload),
                session_id=self.session_id,
                sequence=self._sequence_counter,
            )
            self._sequence_counter += 1
            self._cache.append(event)
            if len(self._cache) > self._max_cache:
                # Memory only; the file keeps every event.
                del self._cache[: self._max_cache // 5]
            self._persist(event)
            return event

    def _persist(self, event: SessionEvent) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event.__dict__, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def events_since(self, sequence: int = 0) -> List[SessionEvent]:
        """Cached events with sequence >= ``sequence`` (bounded cache caveat)."""
        return [event for event in self._cache if event.sequence >= sequence]

    def count(self) -> int:
        """Next sequence number (also the number of appended events)."""
        return self._sequence_counter

    def iter_events(self):
        """Iterate the cached events in append order."""
        return iter(list(self._cache))

    def compact(self, keep_last: int = 1_000) -> int:
        """Atomically rewrite the log with the last ``keep_last`` events.

        The sequence counter is preserved, so a later append cannot reuse an id.
        Corrupt lines fail closed, as in ``_load_existing``.
        """
        keep_last = max(0, int(keep_last))
        with self._lock:
            if not self.log_path.exists():
                return 0
            events: List[SessionEvent] = []
            corrupt: List[int] = []
            with self.log_path.open("r", encoding="utf-8") as handle:
                for number, line in enumerate(handle, 1):
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except ValueError:
                        corrupt.append(number)
                        continue
                    if data.get("session_id") == self.session_id:
                        events.append(SessionEvent(**data))
            if corrupt:
                raise RuntimeError(f"E-LOG-CORRUPT: {self.log_path} bad lines {corrupt}")
            kept = events[-keep_last:] if keep_last else []
            fd, tmp = tempfile.mkstemp(
                prefix=self.log_path.name + ".", suffix=".tmp",
                dir=str(self.log_path.parent),
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    for event in kept:
                        handle.write(json.dumps(event.__dict__, sort_keys=True) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp, self.log_path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
            self._cache = kept
            if kept:
                self._sequence_counter = max(
                    self._sequence_counter, max(e.sequence for e in kept) + 1
                )
            return len(kept)

    def derive_messages(self, start_sequence: int = 0) -> List[Message]:
        messages: List[Message] = []
        for event in self._cache:
            if event.sequence < start_sequence:
                continue
            if event.type == "message":
                messages.append(
                    Message(
                        role=event.payload.get("role", "user"),
                        content=event.payload.get("content", ""),
                        timestamp=event.timestamp,
                        tool_calls=event.payload.get("tool_calls"),
                        tool_call_id=event.payload.get("tool_call_id"),
                        metadata=event.payload.get("metadata", {}),
                    )
                )
            elif event.type == "tool_call":
                messages.append(
                    Message(
                        role="assistant",
                        content="",
                        timestamp=event.timestamp,
                        tool_calls=[
                            {
                                "id": event.payload.get("id", f"call_{event.event_id}"),
                                "name": event.payload.get("name", "unknown_tool"),
                                "arguments": event.payload.get("arguments", {}),
                            }
                        ],
                        metadata={"type": "tool_call", "event_id": event.event_id},
                    )
                )
            elif event.type == "tool_result":
                messages.append(
                    Message(
                        role="tool",
                        content=event.payload.get("content", ""),
                        timestamp=event.timestamp,
                        tool_call_id=event.payload.get("tool_call_id"),
                        metadata={"type": "tool_result", "event_id": event.event_id},
                    )
                )
        return messages
