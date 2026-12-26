"""Bounded shared blackboard for swarm coordination.

This is the coordination primitive from the swarm-scaling notes: agents
publish ``announce`` / ``assign`` / ``notes`` / ``subtasks`` / ``landed``
messages to one shared channel, keep per-agent cursors, and cooperate through
expiring leases rather than direct peer-to-peer transcripts.  It is deliberately
bounded and stdlib-only so every harness can ship the same file.

The blackboard does not execute agents, spawn harnesses or mutate task files.
Callers publish and read through this object; a control entry (``pause`` /
``stop`` / ``resume``) is data for an engine's phase boundary, never a secret
side effect.  Full asynchronous mid-run preemption belongs to the engine that
polls the board, not to this storage primitive.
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

DEFAULT_LOG_CAP = 2000
DEFAULT_LEASE_SECONDS = 300.0
KINDS = ("announce", "assign", "notes", "subtasks", "landed", "control")


class BlackboardError(ValueError):
    """An invalid blackboard operation."""


class Blackboard:
    """Thread-safe bounded message board with cursors and leases."""

    def __init__(self, run_id: str = "", path: Optional[Any] = None,
                 log_cap: int = DEFAULT_LOG_CAP) -> None:
        if not isinstance(log_cap, int) or log_cap < 1:
            raise BlackboardError("log_cap must be a positive int")
        self.run_id = str(run_id or "")
        self.path = Path(path) if path is not None else None
        self.log_cap = int(log_cap)
        self._lock = threading.Lock()
        self._seq = 0
        self._dropped = 0
        self._messages: collections.deque[Dict[str, Any]] = collections.deque()
        self._cursors: Dict[str, int] = {}
        self._leases: Dict[str, Dict[str, Any]] = {}
        self._controls: Dict[str, Dict[str, Any]] = {}

    def post(self, kind: str, src: str, payload: Optional[Mapping[str, Any]] = None,
             *, dst: str = "", correlation_id: str = "", trace_id: str = "",
             ttl: float = 0.0, evidence: Any = None) -> Dict[str, Any]:
        """Append one contracted message and return a deep copy."""
        if kind not in KINDS:
            raise BlackboardError("unknown blackboard kind %r" % (kind,))
        actor = str(src or "")
        if not actor:
            raise BlackboardError("src is required")
        message = {
            "seq": 0,
            "run_id": self.run_id,
            "kind": kind,
            "src": actor,
            "dst": str(dst or ""),
            "payload": copy.deepcopy(dict(payload or {})),
            "correlation_id": str(correlation_id or ""),
            "trace_id": str(trace_id or ""),
            "ttl": float(ttl or 0.0),
            "evidence": copy.deepcopy(evidence),
            "ts": time.time(),
        }
        with self._lock:
            self._seq += 1
            message["seq"] = self._seq
            if len(self._messages) >= self.log_cap:
                self._messages.popleft()
                self._dropped += 1
            self._messages.append(message)
            return copy.deepcopy(message)

    def read(self, agent: str, *, after_seq: Optional[int] = None,
             kinds: Optional[Iterable[str]] = None, limit: int = 64,
             advance: bool = True) -> List[Dict[str, Any]]:
        """Read earliest unseen messages visible to ``agent`` and advance cursor.

        Visibility is broadcast (``dst == ""``) or addressed to the agent.
        Reading is bounded; paging with the returned cursor cannot skip events.
        """
        who = str(agent or "")
        if not who:
            raise BlackboardError("agent is required")
        cap = max(0, int(limit or 0))
        with self._lock:
            floor = self._cursors.get(who, 0) if after_seq is None else int(after_seq)
            wanted = {str(kind) for kind in kinds} if kinds is not None else None
            rows = [copy.deepcopy(row) for row in self._messages
                    if int(row["seq"]) > floor
                    and (row.get("dst") in ("", who))
                    and (wanted is None or row.get("kind") in wanted)]
            selected = rows[:cap]
            if advance and selected:
                self._cursors[who] = max(self._cursors.get(who, 0),
                                         int(selected[-1]["seq"]))
            return selected

    def cursor(self, agent: str) -> int:
        with self._lock:
            return int(self._cursors.get(str(agent or ""), 0))

    def claim(self, agent: str, item: str, *, seconds: float = DEFAULT_LEASE_SECONDS,
              now: Optional[float] = None) -> Dict[str, Any]:
        """Acquire or renew an expiring lease for one work item."""
        actor = str(agent or "")
        key = str(item or "")
        if not actor or not key:
            raise BlackboardError("agent and item are required")
        clock = time.time() if now is None else float(now)
        lease_seconds = max(0.1, float(seconds or DEFAULT_LEASE_SECONDS))
        with self._lock:
            current = self._leases.get(key)
            if current and current.get("owner") != actor and float(current.get("expires", 0)) > clock:
                return {"ok": False, "owner": current.get("owner"), "expires": current.get("expires")}
            lease = {"item": key, "owner": actor, "expires": clock + lease_seconds}
            self._leases[key] = lease
            return {"ok": True, **lease}

    def release(self, agent: str, item: str) -> bool:
        actor = str(agent or "")
        key = str(item or "")
        with self._lock:
            current = self._leases.get(key)
            if not current or current.get("owner") != actor:
                return False
            self._leases.pop(key, None)
            return True

    def leases(self, *, now: Optional[float] = None) -> Dict[str, Any]:
        clock = time.time() if now is None else float(now)
        with self._lock:
            return {key: copy.deepcopy(value) for key, value in self._leases.items()
                    if float(value.get("expires", 0)) > clock}

    def control(self, actor: str, action: str, *, target: str = "",
                reason: str = "") -> Dict[str, Any]:
        """Record a cooperative control directive (pause/stop/resume)."""
        verb = str(action or "").strip().lower()
        if verb not in ("pause", "stop", "resume"):
            raise BlackboardError("control action must be pause, stop or resume")
        who = str(actor or "")
        dst = str(target or "")
        message = self.post("control", who, {"action": verb, "reason": str(reason or "")},
                            dst=dst)
        with self._lock:
            if verb == "resume":
                self._controls.pop(dst or "*", None)
            else:
                self._controls[dst or "*"] = {"action": verb, "reason": str(reason or ""),
                                              "ts": message["ts"], "actor": who}
        return message

    def state_for(self, agent: str) -> str:
        """Current cooperative control state for an agent: run/pause/stop."""
        who = str(agent or "")
        with self._lock:
            for key in (who, "*"):
                row = self._controls.get(key)
                if row and row.get("action") in ("pause", "stop"):
                    return str(row["action"])
        return "run"

    def messages(self, *, kinds: Optional[Iterable[str]] = None,
                 limit: Optional[int] = None) -> List[Dict[str, Any]]:
        wanted = {str(kind) for kind in kinds} if kinds is not None else None
        with self._lock:
            rows = [copy.deepcopy(row) for row in self._messages
                    if wanted is None or row.get("kind") in wanted]
            if limit is not None:
                rows = rows[-max(0, int(limit)):]
            return rows

    def summary(self) -> Dict[str, Any]:
        with self._lock:
            counts: Dict[str, int] = {}
            for row in self._messages:
                key = str(row.get("kind"))
                counts[key] = counts.get(key, 0) + 1
            return {"run_id": self.run_id, "seq": self._seq,
                    "retained": len(self._messages), "dropped": self._dropped,
                    "kinds": dict(sorted(counts.items())),
                    "cursors": dict(sorted(self._cursors.items())),
                    "leases": list(sorted(self._leases))}

    def to_dict(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "run_id": self.run_id,
                "seq": self._seq,
                "dropped": self._dropped,
                "log_cap": self.log_cap,
                "messages": [copy.deepcopy(row) for row in self._messages],
                "cursors": dict(sorted(self._cursors.items())),
                "leases": copy.deepcopy(self._leases),
                "controls": copy.deepcopy(self._controls),
            }

    def save(self, path: Optional[Any] = None) -> Dict[str, Any]:
        """Atomically persist the board snapshot (mode 0o600)."""
        target = Path(path) if path is not None else self.path
        if target is None:
            return {"saved": False, "path": "", "error": "no path"}
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.to_dict(), indent=2, sort_keys=True,
                                 default=str) + "\n"
            fd, tmp = tempfile.mkstemp(dir=str(target.parent),
                                       prefix=".blackboard-", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(payload)
                os.chmod(tmp, 0o600)
                os.replace(tmp, target)
            except BaseException:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise
        except OSError as exc:
            return {"saved": False, "path": str(target), "error": str(exc)}
        return {"saved": True, "path": str(target), "messages": len(self._messages)}

    @classmethod
    def load(cls, path: Any, *, run_id: str = "") -> "Blackboard":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        board = cls(run_id or str(data.get("run_id") or ""), path=path,
                    log_cap=int(data.get("log_cap") or DEFAULT_LOG_CAP))
        board._seq = int(data.get("seq") or 0)
        board._dropped = int(data.get("dropped") or 0)
        board._messages.extend(copy.deepcopy(data.get("messages") or []))
        board._cursors.update({str(k): int(v)
                               for k, v in (data.get("cursors") or {}).items()})
        board._leases.update(copy.deepcopy(data.get("leases") or {}))
        board._controls.update(copy.deepcopy(data.get("controls") or {}))
        return board


__all__ = ["Blackboard", "BlackboardError", "DEFAULT_LEASE_SECONDS",
           "DEFAULT_LOG_CAP", "KINDS"]
