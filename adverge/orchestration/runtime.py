"""Live runtime surface for sub-agents and background units (Agent Management Science).

The phased/pattern/batch runners spawn work: phase agents, pattern step agents,
batch items. Until this module they were visible only as directories and call
records after the fact. The two reference harnesses solve this differently (see
``docs/research/harness-learnings.md``); this module adopts the smallest useful
part of both:

* :class:`ActivityRegistry` — one record per live unit (``subagent``, ``job``,
  ``phase``) with an owner, a label, a lifecycle state machine
  (``queued -> running -> stopping? -> completed|killed|failed``), timings, a
  bounded progress line, a bounded output ring, and a first-wins settlement.
* owner fencing: every read/stop/settle is scoped to the unit's owner, so one
  run cannot read, stop or settle another run's work;
* :class:`OutputRing` — bounded retention with absolute offsets and **lossy**
  reads: a reader below the retained window is told about the gap instead of
  receiving an error;
* :class:`Semaphore` — one bounded concurrency window per run, resizable in
  place, so phase/pattern/batch spawns share one bound;
* :func:`snapshot` / :meth:`ActivityRegistry.snapshot` — the payload a GUI needs
  to draw the quiet status strip: counts by kind/state plus one row per unit;
* the failure taxonomy ``E_RUNTIME_*``, routed by runners and their surfaces.

Design rules taken from the reference harnesses: fresh projections, never live
state; settlement is first-wins; a throwing producer force-fails only its record
(``orphaned``); registrations outlive nothing beyond their owner (we have no
parking/revival — the runs are short), and teardown cancels and awaits nothing
else. No plugin DI, no worker RPC, no second process.
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional

INTEGRAL = True

UNIT_KINDS = ("subagent", "job", "phase")
STATES = ("queued", "running", "stopping", "completed", "killed", "failed")

ERROR_CODES = (
    "E_RUNTIME_LIMIT_REACHED",
    "E_RUNTIME_NOT_FOUND",
    "E_RUNTIME_OWNER_GONE",
    "E_RUNTIME_FOREIGN_OWNER",
    "E_RUNTIME_CONTROLLER_UNAVAILABLE",
)

LIVE_DEFAULT_RETAIN = 256 * 1024
SETTLED_DEFAULT_RETAIN = 16 * 1024
DEFAULT_MAX_LIVE_UNITS = 64
DEFAULT_WORKERS = 4


class RuntimeError_(Exception):
    """A runtime-surface failure with a stable, routable code."""

    def __init__(self, message: str, code: str = "E_RUNTIME_CONTROLLER_UNAVAILABLE"):
        super().__init__(message)
        self.code = code if code in ERROR_CODES else "E_RUNTIME_CONTROLLER_UNAVAILABLE"


def _now() -> float:
    return time.monotonic()


def _short_id(kind: str) -> str:
    return "%s-%s" % (kind, uuid.uuid4().hex[:8])


class OutputRing:
    """One bounded output stream per unit: absolute offsets, lossy reads."""

    def __init__(self, retain: int = LIVE_DEFAULT_RETAIN,
                 settled_retain: int = SETTLED_DEFAULT_RETAIN) -> None:
        self._chunks: List[Dict[str, Any]] = []
        self._end = 0
        self._start = 0
        self.retain = max(1024, int(retain))
        self.settled_retain = max(0, int(settled_retain))
        self._lock = threading.Lock()

    def append(self, text: Any, channel: str = "stdout") -> int:
        value = str(text or "")
        with self._lock:
            at = self._end
            self._chunks.append({"at": at, "text": value, "channel": channel})
            self._end += len(value.encode("utf-8"))
            self._trim(self.retain)
            return at

    def _trim(self, cap: int) -> None:
        while self._chunks and (self._end - self._start) > cap:
            dropped = self._chunks.pop(0)
            self._start = dropped["at"] + len(dropped["text"].encode("utf-8"))

    def read(self, from_offset: int = 0) -> Dict[str, Any]:
        with self._lock:
            wanted = max(0, int(from_offset))
            gap = wanted < self._start
            pieces = [chunk["text"] for chunk in self._chunks
                      if chunk["at"] + len(chunk["text"].encode("utf-8")) > wanted]
            return {"from": wanted, "gap_before": gap,
                    "start": self._start, "end": self._end,
                    "text": "".join(pieces)}

    def settle(self) -> None:
        with self._lock:
            self._trim(self.settled_retain)


@dataclass
class Unit:
    """One live unit as the runner sees it (never handed out directly)."""

    id: str
    kind: str
    owner: str
    label: str
    state: str = "queued"
    created_at: float = field(default_factory=_now)
    started_at: Optional[float] = None
    ended_at: Optional[float] = None
    progress: str = ""
    error: str = ""
    detail: str = ""
    ring: OutputRing = field(default_factory=OutputRing)

    def elapsed(self, now: Optional[float] = None) -> float:
        end = self.ended_at if self.ended_at is not None else (now or _now())
        start = self.started_at if self.started_at is not None else self.created_at
        return round(max(0.0, end - start), 3)


def _project(unit: Unit, now: Optional[float] = None) -> Dict[str, Any]:
    """A fresh projection — never the live record."""
    return {
        "id": unit.id,
        "kind": unit.kind,
        "owner": unit.owner,
        "label": unit.label,
        "state": unit.state,
        "progress": unit.progress,
        "elapsed_s": unit.elapsed(now),
        "error": unit.error,
        "detail": unit.detail,
    }


class Semaphore:
    """A bounded concurrency window, resizable in place between acquisitions."""

    def __init__(self, workers: int = DEFAULT_WORKERS) -> None:
        self._workers = max(1, int(workers))
        self._live = 0
        self._cond = threading.Condition()

    @property
    def workers(self) -> int:
        return self._workers

    def resize(self, workers: int) -> None:
        with self._cond:
            self._workers = max(1, int(workers))
            self._cond.notify_all()

    def acquire(self, timeout: Optional[float] = None) -> bool:
        deadline = None if timeout is None else _now() + timeout
        with self._cond:
            while self._live >= self._workers:
                remaining = None if deadline is None else deadline - _now()
                if remaining is not None and remaining <= 0:
                    return False
                self._cond.wait(remaining)
            self._live += 1
            return True

    def release(self) -> None:
        with self._cond:
            if self._live > 0:
                self._live -= 1
            self._cond.notify()

    @property
    def live(self) -> int:
        return self._live


class UnitHandle:
    """The runner-side handle: progress, output, and settle-once semantics."""

    def __init__(self, registry: "ActivityRegistry", unit: Unit,
                 semaphore: Optional[Semaphore] = None) -> None:
        self.registry = registry
        self.unit = unit
        self.semaphore = semaphore
        self._settled = False

    # ── producer side ────────────────────────────────────────────────────
    def progress(self, line: Any) -> "UnitHandle":
        self.registry._set_progress(self.unit, line)
        return self

    def append_output(self, text: Any, channel: str = "stdout") -> "UnitHandle":
        self.unit.ring.append(text, channel)
        return self

    def detail(self, value: Any) -> "UnitHandle":
        self.unit.detail = str(value or "")
        return self

    def settle(self, status: str = "completed", error: str = "",
               result: str = "") -> Dict[str, Any]:
        return self.registry.settle(self.unit, status, error=error, result=result)

    def kill(self, reason: str = "killed by operator") -> Dict[str, Any]:
        return self.settle("killed", error=reason)

    # ── context manager: exceptions force-fail this record only ──────────
    def __enter__(self) -> "UnitHandle":
        self.registry._start(self.unit)
        if self.semaphore is not None:
            self.semaphore.acquire()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        try:
            if self.semaphore is not None:
                self.semaphore.release()
        finally:
            if exc_type is None:
                if self.unit.state in ("queued", "running", "stopping"):
                    self.settle("completed")
            else:
                self.settle("failed", error="%s: %s" % (exc_type.__name__, exc),
                            result="orphaned")
        return False


class ActivityRegistry:
    """One run's live units: activity states, fencing, settlement, snapshot."""

    def __init__(self, owner: str, *, max_live: int = DEFAULT_MAX_LIVE_UNITS,
                 workers: int = DEFAULT_WORKERS,
                 events_path: Optional[Path | str] = None,
                 on_update: Optional[Callable[[Dict[str, Any]], None]] = None,
                 clock: Callable[[], float] = _now) -> None:
        self.owner = str(owner or "run")
        self.max_live = max(1, int(max_live))
        self.semaphore = Semaphore(workers)
        self.events_path = Path(events_path) if events_path else None
        self.on_update = on_update
        self._clock = clock
        self._units: Dict[str, Unit] = {}
        self._order: List[str] = []
        self._lock = threading.Lock()

    # ── creation ─────────────────────────────────────────────────────────
    def unit(self, kind: str, label: Any, *, owner: Optional[str] = None,
             semaphore: Optional[Semaphore] = None) -> UnitHandle:
        if kind not in UNIT_KINDS:
            raise RuntimeError_("unknown unit kind: %s" % kind,
                                "E_RUNTIME_CONTROLLER_UNAVAILABLE")
        with self._lock:
            live = sum(1 for unit in self._units.values()
                       if unit.state in ("queued", "running", "stopping"))
            if live >= self.max_live:
                raise RuntimeError_(
                    "runtime live-unit limit reached (%d)" % self.max_live,
                    "E_RUNTIME_LIMIT_REACHED")
            unit = Unit(id=_short_id(kind), kind=kind,
                        owner=str(owner or self.owner),
                        label=str(label or kind))
            self._units[unit.id] = unit
            self._order.append(unit.id)
        handle = UnitHandle(self, unit, semaphore or self.semaphore)
        self._emit("unit_created", unit)
        return handle

    # ── fenced reads ─────────────────────────────────────────────────────
    def _unit(self, unit_id: Any, owner: Optional[str] = None) -> Unit:
        unit = self._units.get(str(unit_id))
        if unit is None:
            raise RuntimeError_("no such unit: %s" % unit_id, "E_RUNTIME_NOT_FOUND")
        caller = str(owner or self.owner)
        if unit.owner != caller:
            raise RuntimeError_("unit %s belongs to another owner" % unit_id,
                                "E_RUNTIME_FOREIGN_OWNER")
        return unit

    def get(self, unit_id: Any, owner: Optional[str] = None) -> Dict[str, Any]:
        unit = self._unit(unit_id, owner)
        return _project(unit, self._clock())

    def read(self, unit_id: Any, from_offset: int = 0, *,
             owner: Optional[str] = None) -> Dict[str, Any]:
        return self._unit(unit_id, owner).ring.read(from_offset)

    # ── state transitions ────────────────────────────────────────────────
    def _start(self, unit: Unit) -> None:
        if unit.state != "queued":
            return
        unit.state = "running"
        unit.started_at = self._clock()
        self._emit("unit_started", unit)

    def _set_progress(self, unit: Unit, line: Any) -> None:
        value = str(line or "")
        unit.progress = value[:300]
        self._emit("unit_progress", unit)

    def settle(self, unit: Unit, status: str, *, error: str = "",
               result: str = "") -> Dict[str, Any]:
        """First-wins settlement: one terminal record, one event delivery."""
        with self._lock:
            if unit.state in ("completed", "killed", "failed"):
                return _project(unit, self._clock())
            unit.state = status if status in STATES else "failed"
            unit.ended_at = self._clock()
            unit.error = str(error or "")
            unit.detail = str(result or "")[:2000]
            unit.ring.settle()
        self._emit("unit_settled", unit)
        return _project(unit, self._clock())

    def cancel(self, unit_id: Any, *, owner: Optional[str] = None,
               reason: str = "cancelled") -> Dict[str, Any]:
        unit = self._unit(unit_id, owner)
        if unit.state in ("queued", "running"):
            unit.state = "stopping"
            self._emit("unit_stopping", unit)
        return self.settle(unit, "killed", error=reason)

    def teardown(self, owner: Optional[str] = None) -> int:
        """Kill every live unit of this owner; waiters are not needed (no join)."""
        caller = str(owner or self.owner)
        killed = 0
        for unit_id in list(self._order):
            unit = self._units.get(unit_id)
            if unit is None or unit.owner != caller:
                continue
            if unit.state in ("queued", "running", "stopping"):
                self.settle(unit, "killed", error="teardown")
                killed += 1
        return killed

    # ── the GUI/model payload ────────────────────────────────────────────
    def snapshot(self) -> Dict[str, Any]:
        now = self._clock()
        counts: Dict[str, Dict[str, int]] = {}
        rows: List[Dict[str, Any]] = []
        for unit_id in list(self._order):
            unit = self._units.get(unit_id)
            if unit is None:
                continue
            counts.setdefault(unit.kind, {})
            counts[unit.kind][unit.state] = counts[unit.kind].get(
                unit.state, 0) + 1
            rows.append(_project(unit, now))
        live = sum(1 for row in rows
                   if row["state"] in ("queued", "running", "stopping"))
        return {"owner": self.owner, "counts": counts,
                "live": live, "units": rows}

    def status_line(self) -> str:
        """The quiet surface: ``3 sub-agents · 1 background job``."""
        snap = self.snapshot()
        parts = []
        for kind, word in (("subagent", "sub-agent"), ("job", "background job"),
                           ("phase", "phase")):
            live = sum(count for state, count in
                       snap["counts"].get(kind, {}).items()
                       if state in ("queued", "running", "stopping"))
            if live:
                parts.append("%d %s%s" % (live, word, "" if live == 1 else "s"))
        return " · ".join(parts) if parts else "idle"

    # ── events ───────────────────────────────────────────────────────────
    def _emit(self, event: str, unit: Unit) -> None:
        if self.events_path is not None:
            try:
                self.events_path.parent.mkdir(parents=True, exist_ok=True)
                with self.events_path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(
                        {"event": event, "at": self._clock(), **_project(unit)},
                        sort_keys=True) + "\n")
            except OSError:
                pass
        if self.on_update is not None:
            try:
                self.on_update(self.snapshot())
            except Exception:  # noqa: BLE001 - a listener must not fail the run
                pass


# One replay per event log, so the poll that reads it costs the appended bytes
# and not the whole history. Bounded: a session touches a few runs, not every
# run it has ever seen.
_EVENT_REPLAY: Dict[str, Dict[str, Any]] = {}
_EVENT_REPLAY_LOCK = threading.Lock()
_EVENT_REPLAY_MAX = 32
_EVENT_READ_BYTES = 256 * 1024


def _replay_line(line: bytes, units: Dict[str, Dict[str, Any]],
                 order: List[str]) -> None:
    """Apply one complete ``events.jsonl`` line; a bad line is skipped."""
    try:
        row = json.loads(line.decode("utf-8", errors="replace"))
    except (ValueError, TypeError):
        return
    if not isinstance(row, dict):
        return
    unit_id = str(row.get("id") or "")
    if not unit_id:
        return
    if unit_id not in units:
        order.append(unit_id)
    units[unit_id] = {
        "id": unit_id,
        "kind": str(row.get("kind") or ""),
        "owner": str(row.get("owner") or ""),
        "label": str(row.get("label") or ""),
        "state": str(row.get("state") or "queued"),
        "progress": str(row.get("progress") or ""),
        "elapsed_s": float(row.get("elapsed_s") or 0.0),
        "error": str(row.get("error") or ""),
        "detail": str(row.get("detail") or ""),
    }


def _replay_catch_up(path: Path) -> Dict[str, Any]:
    """The cached state for ``path``, having read only bytes appended since.

    A replaced file (new inode) or a shrunk file resets the state, so rotation
    and truncation keep the old whole-file semantics. Caller holds the lock.
    """
    key = str(path)
    state = _EVENT_REPLAY.get(key)
    if state is None:
        if len(_EVENT_REPLAY) >= _EVENT_REPLAY_MAX:
            _EVENT_REPLAY.pop(next(iter(_EVENT_REPLAY)))
        state = {"identity": None, "offset": 0, "partial": b"",
                 "units": {}, "order": []}
        _EVENT_REPLAY[key] = state
    try:
        info = path.stat()
    except OSError:
        state.update(identity=None, offset=0, partial=b"", units={}, order=[])
        return state
    identity = (info.st_dev, info.st_ino)
    if state["identity"] != identity or info.st_size < state["offset"]:
        state.update(identity=identity, offset=0, partial=b"", units={},
                     order=[])
    if info.st_size <= state["offset"]:
        return state
    try:
        with path.open("rb") as handle:
            handle.seek(state["offset"])
            while True:
                chunk = handle.read(_EVENT_READ_BYTES)
                if not chunk:
                    break
                buffer = state["partial"] + chunk
                start = 0
                while True:
                    end = buffer.find(b"\n", start)
                    if end < 0:
                        break
                    _replay_line(buffer[start:end], state["units"],
                                 state["order"])
                    start = end + 1
                # A half-written last line waits for its newline; the old
                # whole-file read would have skipped it as malformed.
                state["partial"] = buffer[start:]
                state["offset"] = handle.tell()
    except OSError:
        return state
    return state


def snapshot_from_events(events_path: Path | str) -> Dict[str, Any]:
    """Rebuild the ``snapshot()`` payload from an ``events.jsonl`` log.

    The GUIs poll this when a run happens in another process: the file is the
    only shared state, so it must be enough. Last state per unit wins; a
    malformed line is skipped (an event log must never break a status surface);
    an absent file is an empty snapshot.

    Each log is replayed once: a later call reads only the bytes appended since,
    so a long run costs its new events, not its whole history.
    """
    path = Path(events_path) if events_path else None
    if path is None:
        return {"owner": "", "counts": {}, "live": 0, "units": []}
    if not path.is_file():
        with _EVENT_REPLAY_LOCK:
            _EVENT_REPLAY.pop(str(path), None)
        return {"owner": "", "counts": {}, "live": 0, "units": []}
    with _EVENT_REPLAY_LOCK:
        state = _replay_catch_up(path)
        rows = [dict(state["units"][unit_id]) for unit_id in state["order"]]
    counts: Dict[str, Dict[str, int]] = {}
    for row in rows:
        counts.setdefault(row["kind"], {})
        counts[row["kind"]][row["state"]] = counts[row["kind"]].get(
            row["state"], 0) + 1
    live = sum(1 for row in rows
               if row["state"] in ("queued", "running", "stopping"))
    return {"owner": rows[0]["owner"] if rows else "", "counts": counts,
            "live": live, "units": rows}


def status_line_from_events(events_path: Path | str) -> str:
    """The quiet surface, replayed from a run's event log."""
    snap = snapshot_from_events(events_path)
    parts = []
    for kind, word in (("subagent", "sub-agent"), ("job", "background job"),
                       ("phase", "phase")):
        live = sum(count for state, count in
                   snap["counts"].get(kind, {}).items()
                   if state in ("queued", "running", "stopping"))
        if live:
            parts.append("%d %s%s" % (live, word, "" if live == 1 else "s"))
    return " · ".join(parts) if parts else "idle"


def snapshot_from(registry: Optional[ActivityRegistry]) -> Dict[str, Any]:
    """A safe snapshot for a result payload (an absent registry is not an error)."""
    return registry.snapshot() if registry is not None else {
        "owner": "", "counts": {}, "live": 0, "units": []}
