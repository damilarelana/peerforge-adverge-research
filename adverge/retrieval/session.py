# adverge/retrieval/session.py
import contextlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from .progress import STAGE_IDS
from adverge.storage import atomic as _atomic
from adverge.storage import generations as _generations
from adverge.storage import index as _storage_index
from adverge.storage import leases as _leases


STATUSES = ("planning", "searching", "acquiring", "assessing",
            "binding", "reporting", "halted", "completed")
HALT_REASONS = ("budget", "timeout", "corrupt_session", "locked",
                "blind_spot", "no_viable_path", "operator_stop",
                "internal_error", "auto_kill")

# A lock whose owner is gone must not lock the task for ever. The pid check
# below is exact when the lock carries a pid; the age cap covers a lock that
# cannot be parsed (an older build, a truncated write, a different host).
LOCK_STALE_SECONDS = 3600


# The task root has exactly one implementation, in the module PART 333 builds
# (`adverge/observability/run_record.py`). Retrieval, the CLI and the route
# import it at call time rather than resolving a second root of their own: two
# resolvers would eventually disagree about which run a panel is showing.
def tasks_root(start: Optional[Path] = None) -> Path:
    """The nearest `tasks/` directory, walking up from `start` (cwd default).

    Documented because three callers depend on it and the document previously
    referenced the name without specifying it:

        def find_tasks_root(start=None):
            here = Path(start or Path.cwd()).resolve()
            for candidate in (here, *here.parents):
                if (candidate / "tasks").is_dir():
                    return candidate / "tasks"
            return here / "tasks"

    The packaged service sets `WorkingDirectory=/var/lib/peerforge`, so the
    state directory is the ancestor that answers. A tree with no `tasks/` yet
    answers `<cwd>/tasks`, which the first write creates.
    """
    from adverge.observability.run_record import find_tasks_root

    return find_tasks_root(start)


class RequestAccountant:
    def __init__(self, max_requests: int, max_fetches: int, max_usd: float):
        self.max_requests = max_requests
        self.max_fetches = max_fetches
        self.max_usd = max_usd
        self.requests = 0
        self.fetches = 0
        self.usd = 0.0
        self.charged = 0.0
        # PART 393: a slot set aside for the synthesis call. `before_request`
        # treats it as already spent, so the retrieval loop halts one request
        # before the hard ceiling and the reserved call still fits. The reserve
        # is consumed when the synthesis call happens and released when it does
        # not, so it is a scheduling device, not a second ledger.
        self._reserved_requests = 0
        self._reserved_usd = 0.0
        # PART 355: spend per adapter. `source` is optional so every existing caller
        # keeps working; a call that names no source is counted in the totals only,
        # because inventing a bucket called "unknown" would be a sixth adapter.
        self.sources: Dict[str, Dict[str, float]] = {}
        self._lock = threading.Lock()

    def before_request(self, cost_usd: float = 0.0, source: Optional[str] = None) -> bool:
        """Reserve a request slot BEFORE issue; False if a ceiling would cross.

        The reservation is charged and refunded when the request fails, so the
        ledger bills only successful calls while the ceiling is still checked
        before the request leaves the process (INV-5751). A reserved synthesis
        slot is treated as spent by retrieval (INV-6409).
        """
        with self._lock:
            if self.requests + 1 + self._reserved_requests > self.max_requests:
                return False
            if self.usd + cost_usd + self._reserved_usd > self.max_usd:
                return False
            self.requests += 1
            self.usd += cost_usd
            self.charged += cost_usd
            if source:
                bucket = self.sources.setdefault(source, {"requests": 0, "usd": 0.0})
                bucket["requests"] += 1
                bucket["usd"] = round(bucket["usd"] + cost_usd, 6)
            return True

    def before_fetch(self, cost_usd: float = 0.0) -> bool:
        with self._lock:
            if self.fetches + 1 > self.max_fetches:
                return False
            if self.usd + cost_usd + self._reserved_usd > self.max_usd:
                return False
            self.fetches += 1
            self.usd += cost_usd
            self.charged += cost_usd
            return True

    def reserve(self, requests: int = 1, usd: float = 0.0,
                strict: bool = False) -> Dict[str, float]:
        """Set aside capacity for a call outside the retrieval loop.

        Returns the amount actually reserved; zero when the ceiling has no free
        request or dollar for it. A request reserve is clamped to the remaining
        request budget so a tiny budget degrades to no reserve instead of an
        overcommit.
        """
        want_requests = max(0, int(requests))
        want_usd = max(0.0, float(usd))
        with self._lock:
            free_requests = max(
                0, self.max_requests - self.requests - self._reserved_requests)
            free_usd = max(0.0, self.max_usd - self.usd - self._reserved_usd)
            if strict and (want_requests > free_requests
                           or want_usd > free_usd):
                # A caller that must fit a hard ceiling reserves all or
                # nothing, so it can refuse before the call instead of
                # overrunning it.
                return {"requests": 0, "usd": 0.0}
            take_requests = min(want_requests, free_requests)
            take_usd = min(want_usd, free_usd)
            if take_requests <= 0 and take_usd <= 0.0:
                return {"requests": 0, "usd": 0.0}
            self._reserved_requests += take_requests
            self._reserved_usd = round(self._reserved_usd + take_usd, 9)
            return {"requests": take_requests, "usd": take_usd}

    def consume_reserve(self, reserve: Mapping[str, float],
                        actual_usd: Optional[float] = None) -> float:
        """Charge the reserved capacity, plus any measured overage.

        Returns the overage (actual minus reserved) so the caller can publish
        it. A provider that bills more than the arithmetic reserve is recorded,
        not hidden; the ledger may exceed the ceiling by that measured amount,
        which is the honest outcome of a call that already happened.
        """
        requests = max(0, int(float(reserve.get("requests") or 0)))
        reserved = max(0.0, float(reserve.get("usd") or 0.0))
        actual = max(0.0, float(actual_usd)) if actual_usd is not None else reserved
        charged = max(reserved, actual)
        overage = round(max(0.0, actual - reserved), 9)
        with self._lock:
            self._reserved_requests = max(0, self._reserved_requests - requests)
            self._reserved_usd = round(
                max(0.0, self._reserved_usd - reserved), 9)
            self.requests += requests
            self.usd = round(self.usd + charged, 9)
            self.charged = round(self.charged + charged, 9)
        return overage

    def release_reserve(self, reserve: Mapping[str, float]) -> None:
        """Give back reserved capacity because the call did not happen."""
        requests = max(0, int(float(reserve.get("requests") or 0)))
        usd = max(0.0, float(reserve.get("usd") or 0.0))
        with self._lock:
            self._reserved_requests = max(0, self._reserved_requests - requests)
            self._reserved_usd = round(
                max(0.0, self._reserved_usd - usd), 9)

    def refund(self, cost_usd: float) -> None:
        """Give back a reservation whose request did not succeed."""
        if not cost_usd:
            return
        with self._lock:
            self.usd = round(max(0.0, self.usd - cost_usd), 9)
            self.charged = round(max(0.0, self.charged - cost_usd), 9)

    def snapshot(self) -> Dict:
        with self._lock:
            return {"requests": self.requests, "fetches": self.fetches,
                    "usd": round(self.usd, 6),
                    "reserved_requests": self._reserved_requests,
                    "reserved_usd": round(self._reserved_usd, 6),
                    "sources": {name: dict(value) for name, value in sorted(self.sources.items())}}


class SessionLocked(RuntimeError):
    """Raised when another live run holds this task's lock. Nothing is written."""


def lock_is_live(lock_path, stale_seconds: float = LOCK_STALE_SECONDS) -> bool:
    """Whether a run currently owns this lock.

    The lease module owns the single rule (pid, heartbeat/lease age, legacy
    lock files).  Existing callers keep this wrapper so every surface asks
    the same question before it queues or reports an active run.
    """
    return _leases.lock_is_live(lock_path, stale_seconds)


def _round_ids(row: Dict[str, Any]) -> List[object]:
    """The raw entries of one round (identities or legacy full rows)."""
    return list(row.get("records") or [])


def resolve_round_records(state: Dict[str, Any],
                          row: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Resolve a round's entries against ``state["records"]`` (PART 487).

    Backward-compatible by construction: a full row passes through, an identity
    is looked up in the canonical set, and an identity that no longer exists
    becomes a stub naming the id. Callers keep their index order.
    """
    canonical: Dict[str, Dict[str, Any]] = {}
    for record in state.get("records") or []:
        if isinstance(record, dict) and record.get("id"):
            canonical[str(record["id"])] = record
    out: List[Dict[str, Any]] = []
    for entry in _round_ids(row):
        if isinstance(entry, dict):
            out.append(entry)
        else:
            rid = str(entry)
            out.append(canonical.get(rid) or {"id": rid,
                                              "record_missing": True})
    return out


class ResearchSession:
    """A research run is a file. Locked per task_id. Atomic write."""

    def __init__(self, task_id: str, task_dir: Path, max_requests: int,
                 max_fetches: int, max_usd: float, resume: bool = False,
                 lock_stale_seconds: float = LOCK_STALE_SECONDS):
        self.task_id = task_id
        self.task_dir = Path(task_dir)
        self.task_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.task_dir / "research_session.json"
        self.lock_path = self.task_dir / "research.lock"
        self.lock_stale_seconds = float(lock_stale_seconds)
        self._lock_fd = None
        self._lease = None
        if (self.task_dir / ".generations").is_dir():
            with contextlib.suppress(Exception):
                _generations.recover(self.task_dir)
        self.accountant = RequestAccountant(max_requests, max_fetches, max_usd)
        self._acquire_lock()
        existing = self._read() if resume else None
        if resume and self.path.exists() and existing is None:
            # Never silently restart over a corrupt session: keep the bytes as
            # evidence, write a halted/corrupt_session state, and let the
            # caller report it (E28).
            backup = self.path.with_suffix(".corrupt")
            try:
                self.path.replace(backup)
            except OSError:
                pass
            self.state = {
                "task_id": task_id, "question": "", "category": "general",
                "sub_questions": [], "phase": "halted",
                "run_state": "halted",
                "halted_reason": "corrupt_session", "stage": "prompt",
                "budget": self.accountant.snapshot(),
                "magero_phase": "blind", "blind_spot_warning": None,
                "blind_spot_message": None, "saturated_round": None,
                "observatory": "pending", "refutation": "not_run",
                "convergence_blocked": True,
                "started_at": time.time(), "updated_at": time.time(),
            }
            self.state["run_state"] = "halted"
            self._write()
            if self._lease is not None:
                self._lease.set_state("halted")
            return
        if isinstance(existing, dict):
            self.state = existing
            budget = existing.get("budget") or {}
            self.accountant.requests = int(budget.get("requests", 0))
            self.accountant.fetches = int(budget.get("fetches", 0))
            self.accountant.usd = float(budget.get("usd", 0.0))
            self.state.setdefault("sub_questions", [])
            self.state.setdefault("refutation", "not_run")
            self.state.setdefault("convergence_blocked",
                                  self.state.get("refutation") == "not_run")
            self.state.setdefault("saturated_round", None)
            self.state.setdefault("observatory", "pending")
            self.state.setdefault("blind_spot_warning", None)
            self.state.setdefault("magero_phase", "blind")
            self.state.setdefault("plan", None)
            self.state.setdefault("plan_version", None)
            self.state.setdefault("source_types", None)
            self.state.setdefault("run_mode", "live")
            self.state.setdefault("output_format", "prose")
            self.state.setdefault("depth", "standard")
            self.state.setdefault("interventions", [])
            self.state.setdefault("stage", "prompt")
            # Resuming a halted run clears the halt but keeps what completed.
            if self.state.get("phase") == "halted":
                self.state["phase"] = "planning"
            self.state["halted_reason"] = None
        else:
            self.state = {
                "task_id": task_id, "question": "", "category": "general",
                "pico": "absent",
                "sub_questions": [], "phase": "planning", "halted_reason": None,
                "stage": "prompt",
                "budget": self.accountant.snapshot(),
                "magero_phase": "blind", "blind_spot_warning": None,
                "blind_spot_message": None,
                "saturated_round": None, "observatory": "pending",
                "refutation": "not_run", "convergence_blocked": True,
                "fetch_done": False,
                # PART 373: the six facts the request record carries, and the
                # steering history. They are part of the session so a resumed
                # run enforces the same filters and a reader can tell which
                # answer produced a report.
                "plan": None, "plan_version": None,
                "source_types": None, "run_mode": "live",
                "output_format": "prose", "depth": "standard",
                "interventions": [],
                "started_at": time.time(), "updated_at": time.time(),
            }
        self.state["run_state"] = _leases.state_for_phase(self.state.get("phase"))
        self._write()
        if self._lease is not None:
            self._lease.set_state(self.state["run_state"])
            self._lease.start_heartbeat()
        with contextlib.suppress(Exception):
            _storage_index.record_task_state(self.task_dir, self.state)

    def _read(self):
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def _lock_is_stale(self) -> bool:
        """True when the lock's owner is gone or the lock is older than the cap."""
        return not lock_is_live(self.lock_path, self.lock_stale_seconds)

    def _acquire_lock(self) -> None:
        lease = _leases.RunLease(
            self.lock_path, self.task_id,
            ttl_seconds=self.lock_stale_seconds, state="running")
        try:
            lease.acquire()
        except _leases.LeaseHeld:
            raise SessionLocked(f"task {self.task_id} is already locked") from None
        self._lease = lease
        lease.start_heartbeat()

    def _write(self) -> None:
        self.state["updated_at"] = time.time()
        self.state["budget"] = self.accountant.snapshot()
        _atomic.atomic_write_text(self.path, json.dumps(self.state, indent=2))
        if self._lease is not None and self._lease.active:
            self._lease.touch(self.state.get("run_state")
                              or _leases.state_for_phase(self.state.get("phase")))

    def save(self) -> None:
        """Persist a change the caller made to `state` directly."""
        self._write()

    def set_phase(self, phase: str, reason: Optional[str] = None) -> None:
        if phase not in STATUSES:
            raise ValueError(f"unknown phase: {phase}")
        if phase == "halted" and reason not in HALT_REASONS:
            raise ValueError(f"unknown halt reason: {reason}")
        self.state["phase"] = phase
        self.state["halted_reason"] = reason if phase == "halted" else None
        self.state["run_state"] = _leases.state_for_phase(phase)
        if self._lease is not None:
            self._lease.set_state(self.state["run_state"])
        self._write()
        with contextlib.suppress(Exception):
            _storage_index.record_task_state(self.task_dir, self.state)

    def set_run_state(self, state: str) -> None:
        """Set the explicit run state (queued/running/committing/...)."""
        self.state["run_state"] = _leases.validate_state(state)
        if self._lease is not None:
            self._lease.set_state(self.state["run_state"])
        self._write()

    def set_stage(self, stage: str) -> None:
        """Record the pipeline stage the loop is in (PART 385).

        Stage is deliberately separate from phase: `searching`, `acquiring` and
        `assessing` are phases, while the operator's spine names the work the
        phase is doing. A reader that had to infer the stage from the phase
        could not tell acquisition from search, or either from the citation
        read. The value is written in the same atomic save as every other fact.
        """
        if stage not in STAGE_IDS:
            raise ValueError(f"unknown stage: {stage}")
        self.state["stage"] = stage
        self._write()

    def record_round(self, sub_index: int, round_num: int, queries: List[str],
                     records: List, contradicts: bool = False,
                     status: str = "complete") -> None:
        """Append one completed round to one sub-question and persist it."""
        from dataclasses import asdict

        subs = self.state.setdefault("sub_questions", [])
        while len(subs) <= sub_index:
            subs.append({"id": "q%d" % len(subs), "question": "",
                         "rounds": [], "claims": []})
        # PART 487: a round stores record *identities*, not a second copy of the
        # record. `state["records"]` is the canonical, identity-merged set; the
        # round keeps which of them it found, so the JSON stops storing the same
        # payload twice. A record without an id keeps its row (no data loss).
        ids: List[object] = []
        for record in records:
            rid = getattr(record, "id", None)
            if rid is None and isinstance(record, dict):
                rid = record.get("id")
            if rid:
                ids.append(str(rid))
            else:
                ids.append(asdict(record) if hasattr(record, "__dataclass_fields__")
                           else dict(record))
        subs[sub_index].setdefault("rounds", []).append({
            "round": int(round_num),
            "status": status,
            "queries": list(queries),
            "records": ids,
            "record_count": len(ids),
            "contradicts": bool(contradicts),
        })
        self._write()

    def round_records(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Resolve one round's record entries against the canonical record set.

        A new round stores identities (PART 487); an older round stored full
        rows. Both resolve here, and an identity whose record was merged away
        resolves to a named stub rather than disappearing silently.
        """
        return resolve_round_records(self.state, row)

    def record_claims(self, claims: List[Dict]) -> None:
        """Store the bound claims once per run, for verify and the Observatory."""
        subs = self.state.setdefault("sub_questions", [])
        if not subs:
            subs.append({"id": "q0", "question": self.state.get("question", ""),
                         "rounds": [], "claims": []})
        subs[0]["claims"] = [dict(c) for c in claims]
        self._write()

    def resume_from_last_complete(self) -> Optional[int]:
        """Return the last complete round index, or None if the file is corrupt."""
        data = self._read()
        if data is None:
            self.set_phase("halted", "corrupt_session")
            return None
        self.state = data
        budget = data.get("budget") or {}
        self.accountant.requests = int(budget.get("requests", 0))
        self.accountant.fetches = int(budget.get("fetches", 0))
        self.accountant.usd = float(budget.get("usd", 0.0))
        last = None
        for sub in self.state.get("sub_questions", []):
            for rd in sub.get("rounds", []):
                if rd.get("status") == "complete":
                    last = max(last or 0, rd.get("round", 0))
        return last

    def stop_requested(self) -> bool:
        """True when an operator asked this run to stop.

        `peerforge research stop <task_id>` writes `research_stop.json` beside
        the session; the round loop checks between rounds and halts with
        `operator_stop`, so a stop is a clean, resumable halt, not a killed
        process.
        """
        return (self.task_dir / "research_stop.json").exists()

    def close(self) -> None:
        if self._lease is not None:
            self._lease.release()
            self._lease = None
        elif self._lock_fd is not None:
            try:
                os.close(self._lock_fd)
            finally:
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(self.lock_path)
                self._lock_fd = None
