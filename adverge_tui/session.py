"""Persisted TUI session journal and state lifecycle.

The research TUI is a client of the service: exact task and run records stay
owned by the service. This module persists only terminal UX state (current
destination, attached task id, composer draft, permission mode, fullscreen) and
an append-only event journal under the product's existing user state root
(``$ADVERGE_STATE_DIR`` or ``$XDG_STATE_HOME/peerforge/adverge-research``).
No task files, no repository files and no secret input are ever written.

File writes go exclusively through the shared primitives' atomic helpers and
``EventJournal`` so a crash mid-write leaves either the old or the new file,
never a truncated one. Damaged journal records are counted on replay rather
than hidden.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional

from adverge_tui import policy, primitives

SESSION_SCHEMA = "peerforge-tui-session/1"
DEFAULT_MAX_EVENTS = 2000

_STATE_KEYS = (
    "destination", "attach_run", "selected_mode", "permission_mode", "draft", "filter_text", "fullscreen", "selected",
)


def default_session_root() -> Path:
    """The TUI session root under the product's user state directory."""
    override = os.environ.get("PEERFORGE_TUI_STATE_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    state = os.environ.get("ADVERGE_STATE_DIR", "").strip()
    if state:
        return Path(state).expanduser() / "tui"
    xdg = os.environ.get("XDG_STATE_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "state"
    return base / "peerforge" / "adverge-research" / "tui"


def _dict(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def sanitize_state(state: Mapping[str, Any]) -> Dict[str, Any]:
    """Keep only known UX fields; redact secret-shaped strings."""
    out: Dict[str, Any] = {}
    if not isinstance(state, Mapping):
        return out
    for key in _STATE_KEYS:
        if key not in state:
            continue
        value = state.get(key)
        if key in ("draft", "filter_text", "attach_run", "selected_mode"):
            value = policy.redact_text(value)[:4000] if value is not None else ""
        elif key == "selected":
            try:
                value = max(0, int(value))
            except (TypeError, ValueError):
                value = 0
        elif key == "fullscreen":
            value = bool(value)
        elif key == "destination":
            value = str(value or "research")
        elif key == "permission_mode":
            value = str(value or "confirm")
            if value not in primitives.PERMISSION_MODES:
                value = "confirm"
        out[key] = value
    return out


def _new_session_id(now: float) -> str:
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
    return "%s-%d" % (stamp, os.getpid())


class SessionStore:
    """One journaled TUI session (persisted on disk or in-memory)."""

    def __init__(self, root: Optional[Any] = None, *,
                 session_id: Optional[str] = None,
                 persist: bool = True,
                 max_events: int = DEFAULT_MAX_EVENTS,
                 clock: Callable[[], float] = time.time,
                 new_session: bool = False) -> None:
        self.persist = bool(persist and root is not None)
        self.root = Path(root).expanduser() if root is not None else Path(".")
        self.max_events = max(16, int(max_events))
        self.clock = clock
        self.resumed = False
        self.damaged_records = 0
        self.state_damaged = False
        self.dropped_events = 0
        self.events: List[Dict[str, Any]] = []
        self.state: Dict[str, Any] = {}
        self._permissions: List[str] = []
        self.current_path = self.root / "current.json"
        self.permissions_path = self.root / "permissions.json"

        current_id = self.current_session_id() if self.persist else None
        chosen = session_id
        if chosen is None:
            if (not new_session and current_id
                    and self._session_dir(current_id).exists()):
                chosen = current_id
                self.resumed = True
            else:
                chosen = self._unique_session_id()
        elif not new_session and self.persist:
            session_dir = self._session_dir(chosen)
            if session_dir.exists() and ((session_dir / "events.jsonl").exists()
                                         or (session_dir / "state.json").exists()):
                self.resumed = True
        self.session_id = str(chosen)
        self.session_dir = self._session_dir(self.session_id)
        self.journal = primitives.EventJournal(self.session_dir / "events.jsonl")
        self.state_path = self.session_dir / "state.json"
        self._permissions = self.load_permissions()
        if self.persist and self.resumed:
            self._load_from_disk()

    # ── paths / raw reads -------------------------------------------------
    def _session_dir(self, session_id: str) -> Path:
        return self.root / "sessions" / str(session_id)

    def _unique_session_id(self) -> str:
        base = _new_session_id(self.clock())
        candidate = base
        suffix = 1
        while self.persist and self._session_dir(candidate).exists():
            suffix += 1
            candidate = "%s-%d" % (base, suffix)
        return candidate

    @staticmethod
    def _read_json(path: Path) -> Optional[Any]:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def current_session_id(self) -> Optional[str]:
        if not self.persist:
            return self.session_id if hasattr(self, "session_id") else None
        data = self._read_json(self.current_path)
        if isinstance(data, dict) and data.get("session_id"):
            return str(data["session_id"])
        return None

    def _load_permissions(self) -> List[str]:
        if not self.persist:
            return list(self._permissions)
        data = self._read_json(self.permissions_path)
        rows = data.get("always_grants") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return []
        return sorted({str(row) for row in rows if isinstance(row, str) and row})

    def list_sessions(self) -> List[str]:
        if not self.persist:
            return [self.session_id]
        sessions_dir = self.root / "sessions"
        try:
            names = [entry.name for entry in sessions_dir.iterdir() if entry.is_dir()]
        except OSError:
            return [self.session_id]
        return sorted(names)

    # ── disk state --------------------------------------------------------
    def _load_from_disk(self) -> None:
        events, skipped = self.journal.read()
        self.events = events
        self.damaged_records = skipped
        self.state = {}
        payload = self._read_json(self.state_path) if self.state_path.exists() else None
        if isinstance(payload, dict):
            raw_state = payload.get("state")
            if isinstance(raw_state, dict):
                self.state = sanitize_state(raw_state)
                try:
                    self.dropped_events = int(payload.get("dropped_events") or 0)
                except (TypeError, ValueError):
                    self.dropped_events = 0
        elif self.state_path.exists():
            self.state_damaged = True
        if not self.state:
            for event in reversed(self.events):
                if event.get("type") == "checkpoint" and isinstance(event.get("state"), dict):
                    self.state = sanitize_state(event["state"])
                    break
        self._permissions = self.load_permissions()

    def _write_state_file(self) -> None:
        if not self.persist:
            return
        primitives.atomic_write_json(self.state_path, {
            "schema": SESSION_SCHEMA,
            "session_id": self.session_id,
            "updated_at": self.clock(),
            "state": sanitize_state(self.state),
            "event_count": len(self.events),
            "damaged_records": self.damaged_records,
            "dropped_events": self.dropped_events,
        })

    def _write_current(self) -> None:
        if not self.persist:
            return
        primitives.atomic_write_json(self.current_path, {
            "schema": SESSION_SCHEMA,
            "session_id": self.session_id,
            "updated_at": self.clock(),
        })

    def save_permissions(self, always_grants: Iterable[str]) -> None:
        cleaned = sorted({str(item) for item in always_grants
                          if isinstance(item, str) and item})
        self._permissions = cleaned
        if not self.persist:
            return
        primitives.atomic_write_json(self.permissions_path, {
            "schema": SESSION_SCHEMA,
            "always_grants": cleaned,
            "updated_at": self.clock(),
        })

    def load_permissions(self) -> List[str]:
        return self._load_permissions()

    def reload(self) -> Dict[str, Any]:
        if self.persist:
            self._load_from_disk()
            self.resumed = True
        return self.resume_info()

    # ── journal -----------------------------------------------------------
    def record(self, event_type: str, **fields: Any) -> Dict[str, Any]:
        row: Dict[str, Any] = {
            "type": str(event_type),
            "session_id": self.session_id,
            "ts": self.clock(),
        }
        for key, value in fields.items():
            row[str(key)] = policy.redact_value(value)
        if self.persist:
            self.journal.append(row)
        self.events.append(row)
        if len(self.events) > self.max_events:
            drop = len(self.events) - self.max_events
            self.events = self.events[drop:]
            self.dropped_events += drop
            if self.persist:
                self.journal.rewrite(self.events)
        return row

    def checkpoint(self, state: Mapping[str, Any], *, note: str = "") -> Dict[str, Any]:
        clean = sanitize_state(state)
        self.state = clean
        row = self.record("checkpoint", state=clean, note=policy.redact_text(note)[:200])
        if self.persist:
            self._write_state_file()
            self._write_current()
        return row

    def resume_info(self) -> Dict[str, Any]:
        checkpoints = sum(1 for row in self.events
                          if row.get("type") == "checkpoint")
        return {
            "session_id": self.session_id,
            "root": str(self.root),
            "state": dict(self.state),
            "events": len(self.events),
            "checkpoints": checkpoints,
            "damaged_records": self.damaged_records,
            "state_damaged": self.state_damaged,
            "dropped_events": self.dropped_events,
            "resumed": self.resumed,
            "permission_grants": len(self._permissions),
        }

    def recent_events(self, limit: int = 8) -> List[Dict[str, Any]]:
        return list(self.events[-max(0, int(limit)):])

    # ── lifecycle ---------------------------------------------------------
    def fork(self, new_id: Optional[str] = None,
             *, clock: Optional[Callable[[], float]] = None) -> "SessionStore":
        target_id = new_id or self._unique_session_id()
        old_id = self.session_id
        target = SessionStore(self.root if self.persist else None,
                              session_id=target_id, persist=self.persist,
                              max_events=self.max_events,
                              clock=clock or self.clock, new_session=True)
        target.events = [dict(row) for row in self.events]
        target.state = dict(self.state)
        target.damaged_records = self.damaged_records
        target.dropped_events = self.dropped_events
        target._permissions = list(self._permissions)
        if self.persist:
            self.journal.fork_to(target.journal.path)
        target.resumed = True
        target.record("session_forked", parent_session_id=old_id)
        if self.persist:
            target._write_state_file()
            target._write_current()
        return target

    def rewind(self) -> Dict[str, Any]:
        events = list(self.events)
        if self.persist:
            disk_events, skipped = self.journal.read()
            if disk_events or skipped:
                events = disk_events
            self.damaged_records = max(self.damaged_records, skipped)
        checkpoint_index = None
        for index in range(len(events) - 1, -1, -1):
            if events[index].get("type") == "checkpoint":
                checkpoint_index = index
                break
        if checkpoint_index is None:
            keep: List[Dict[str, Any]] = []
            for index, event in enumerate(events):
                if event.get("type") == "session_started":
                    keep = events[:index + 1]
                    break
            restored = {}
        else:
            keep = events[:checkpoint_index + 1]
            raw_state = events[checkpoint_index].get("state")
            restored = sanitize_state(raw_state) if isinstance(raw_state, Mapping) else dict(self.state)
        dropped = len(events) - len(keep)
        self.events = [dict(row) for row in keep]
        self.state = restored
        if self.persist:
            self.journal.rewrite(self.events)
        self.record("session_rewound", dropped_events=dropped,
                    checkpoint_index=checkpoint_index,
                    damaged_records=self.damaged_records)
        if self.persist:
            self._write_state_file()
            self._write_current()
        return {
            "state": dict(restored),
            "dropped_events": dropped,
            "kept_events": len(keep),
            "checkpoint_index": checkpoint_index,
            "damaged_records": self.damaged_records,
        }

    def rollover(self, new_id: Optional[str] = None) -> "SessionStore":
        target_id = new_id or self._unique_session_id()
        old_id = self.session_id
        target = SessionStore(self.root if self.persist else None,
                              session_id=target_id, persist=self.persist,
                              max_events=self.max_events,
                              clock=self.clock, new_session=True)
        target.record("session_cleared", previous_session_id=old_id)
        target.state = {}
        if self.persist:
            target._write_state_file()
            target._write_current()
        return target

    def clear(self) -> "SessionStore":
        return self.rollover()

    def open_session(self, session_id: Optional[str] = None) -> "SessionStore":
        if not self.persist:
            self.resumed = True
            return self
        target = session_id or self.current_session_id() or self.session_id
        if target == self.session_id:
            self.reload()
            return self
        return SessionStore(self.root, session_id=target, persist=True,
                            max_events=self.max_events, clock=self.clock)
