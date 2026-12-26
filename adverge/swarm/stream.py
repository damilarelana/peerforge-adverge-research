"""Run-scoped shared swarm stream: every phase event on one ordered channel.

A swarm topology needs more than a graph: concurrent agents and the observer
must read one ordered, durable record of what happened.  This module is that
channel.  It is deliberately smaller than the full ``Blackboard`` and
thread-safe by construction (one lock around publish/snapshot), so parallel
phases can publish drafts, critiques, revisions, votes and decisions while a
reader takes a consistent snapshot.

Bounded: at most ``log_cap`` events are retained (drop-oldest, with a counter),
so an unbounded run cannot grow memory or the JSON snapshot without limit.
Nothing here executes a subscriber; readers poll, read the snapshot, or use
``read_since`` with a per-agent cursor, which is what makes concurrent
publishing and bounded shared-stream coordination safe.

Stdlib-only and deterministic in ordering (monotonic sequence number), so the
same file ships byte-identical in every harness.
"""
from __future__ import annotations

import collections
import copy
import json
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

DEFAULT_LOG_CAP = 10000

EVENT_DRAFT = "draft"
EVENT_CRITIQUE = "critique"
EVENT_REVISE = "revise"
EVENT_VERIFY = "verify"
EVENT_VOTE = "vote"
EVENT_DECISION = "decision"
EVENT_TOPOLOGY = "topology"
EVENT_STAGE = "stage"

EVENT_KINDS = (
    EVENT_DRAFT,
    EVENT_CRITIQUE,
    EVENT_REVISE,
    EVENT_VERIFY,
    EVENT_VOTE,
    EVENT_DECISION,
    EVENT_TOPOLOGY,
    EVENT_STAGE,
)


class SwarmStream:
    """One run's ordered, thread-safe event channel."""

    def __init__(self, run_id: str = "", task_dir: Optional[Any] = None,
                 log_cap: int = DEFAULT_LOG_CAP, enabled: bool = True) -> None:
        if not isinstance(log_cap, int) or log_cap < 1:
            raise ValueError("log_cap must be a positive int")
        self.run_id = str(run_id or "")
        self.task_dir = Path(task_dir) if task_dir is not None else None
        self.enabled = bool(enabled)
        self._log_cap = int(log_cap)
        self._lock = threading.Lock()
        self._events: collections.deque[Dict[str, Any]] = collections.deque()
        self._dropped = 0
        self._seq = 0

    def publish(self, kind: str, actor: str, data: Optional[Mapping[str, Any]] = None,
                *, target: str = "", round_index: int = 0) -> Dict[str, Any]:
        """Append one event atomically; returns a deep copy of the record."""
        if not isinstance(kind, str) or not kind:
            raise ValueError("kind must be a non-empty string")
        actor_name = str(actor or "")
        target_name = str(target or "")
        payload = copy.deepcopy(dict(data or {}))
        with self._lock:
            if not self.enabled:
                return {"seq": 0, "run_id": self.run_id, "kind": kind,
                        "actor": actor_name, "target": target_name,
                        "round": int(round_index), "ts": time.time(),
                        "data": payload, "recorded": False}
            self._seq += 1
            record = {
                "seq": self._seq,
                "run_id": self.run_id,
                "kind": kind,
                "actor": actor_name,
                "target": target_name,
                "round": int(round_index),
                "ts": time.time(),
                "data": payload,
                "recorded": True,
            }
            if len(self._events) >= self._log_cap:
                self._events.popleft()
                self._dropped += 1
            self._events.append(record)
            return copy.deepcopy(record)

    def events(self, kind: Optional[str] = None, *, actor: Optional[str] = None,
               target: Optional[str] = None, round_index: Optional[int] = None,
               after_seq: int = 0) -> List[Dict[str, Any]]:
        """Newest-last matching events, copied under the lock."""
        with self._lock:
            rows = [copy.deepcopy(row) for row in self._events]
        out: List[Dict[str, Any]] = []
        for row in rows:
            if int(row.get("seq") or 0) <= int(after_seq or 0):
                continue
            if kind is not None and row.get("kind") != kind:
                continue
            if actor is not None and row.get("actor") != str(actor):
                continue
            if target is not None and row.get("target") != str(target):
                continue
            if round_index is not None and int(row.get("round") or 0) != int(round_index):
                continue
            out.append(row)
        return out

    def latest(self, kind: str, *, actor: Optional[str] = None,
               target: Optional[str] = None) -> Optional[Dict[str, Any]]:
        rows = self.events(kind, actor=actor, target=target)
        return rows[-1] if rows else None

    def read_since(self, after_seq: int = 0, *, kinds: Optional[Iterable[str]] = None,
                   actor: Optional[str] = None, limit: int = 64) -> List[Dict[str, Any]]:
        """Bounded cursor read for an agent using the stream as a shared board.

        Returns at most ``limit`` earliest unseen events with ``seq > after_seq``
        in ascending order.  The caller stores the last returned ``seq`` as its
        cursor; paging cannot skip events between calls.
        """
        try:
            cap = int(limit)
        except (TypeError, ValueError):
            cap = 64
        if cap <= 0:
            return []
        wanted = {str(kind) for kind in kinds} if kinds is not None else None
        floor = int(after_seq or 0)
        with self._lock:
            rows = [copy.deepcopy(row) for row in self._events
                    if int(row.get("seq") or 0) > floor
                    and (wanted is None or row.get("kind") in wanted)
                    and (actor is None or row.get("actor") == str(actor))]
        return rows[:cap]

    @property
    def seq(self) -> int:
        with self._lock:
            return self._seq

    @property
    def dropped_count(self) -> int:
        with self._lock:
            return self._dropped

    def summary(self) -> Dict[str, Any]:
        with self._lock:
            counts: Dict[str, int] = {}
            actors: set = set()
            for row in self._events:
                kind = str(row.get("kind") or "")
                counts[kind] = counts.get(kind, 0) + 1
                if row.get("actor"):
                    actors.add(str(row["actor"]))
            return {
                "run_id": self.run_id,
                "events": self._seq,
                "retained": len(self._events),
                "dropped": self._dropped,
                "kinds": dict(sorted(counts.items())),
                "actors": sorted(actors),
            }

    def to_dict(self) -> Dict[str, Any]:
        with self._lock:
            events = [copy.deepcopy(row) for row in self._events]
            seq = self._seq
            dropped = self._dropped
        return {"run_id": self.run_id, "seq": seq, "dropped_count": dropped,
                "log_cap": self._log_cap, "events": events}

    def save(self, path: Optional[Any] = None) -> Dict[str, Any]:
        """Atomically persist the stream snapshot (mode 0o600)."""
        target = Path(path) if path is not None else (
            self.task_dir / "swarm_stream.json" if self.task_dir is not None else None)
        if target is None:
            return {"saved": False, "path": "", "error": "no path or task_dir"}
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.to_dict(), indent=2, sort_keys=True,
                                 default=str) + "\n"
            descriptor, tmp_path = tempfile.mkstemp(
                dir=str(target.parent), prefix=".swarm-stream-", suffix=".tmp")
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                    handle.write(payload)
                os.chmod(tmp_path, 0o600)
                os.replace(tmp_path, target)
            except BaseException:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
                raise
            with _suppress_os_error():
                os.chmod(target, 0o600)
        except OSError as exc:
            return {"saved": False, "path": str(target), "error": str(exc)}
        return {"saved": True, "path": str(target), "events": self.seq}


class _suppress_os_error:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return exc_type is not None and issubclass(exc_type, OSError)


__all__ = [
    "DEFAULT_LOG_CAP",
    "EVENT_CRITIQUE",
    "EVENT_DECISION",
    "EVENT_DRAFT",
    "EVENT_KINDS",
    "EVENT_REVISE",
    "EVENT_STAGE",
    "EVENT_TOPOLOGY",
    "EVENT_VERIFY",
    "EVENT_VOTE",
    "SwarmStream",
]
