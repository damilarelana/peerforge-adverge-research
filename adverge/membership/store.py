#!/usr/bin/env python3
"""Run-scoped membership: states, tombstones, append-only events (PART 317 §317.6).

Membership answers *whether* a cell may run; the matrix answers *where* it runs
and *whether the operator configured it at all*. The two are stored separately so
neither can silently overwrite the other: clearing an assignment must not
resurrect a withdrawal, and a withdrawal must not lose the binding.

Files, relative to the task directory:

    membership.json                 current state, rewritten atomically
    ledger/agent_membership.jsonl   append-only transition history, one line each
    ledger/membership_decisions.jsonl  operator continue/pause/abort decisions

Durable, repository-relative (created only when first used):

    adverge/membership/withdrawals.json   operator stop decisions that outlive a task

State vocabulary is exhaustive and closed: `active`, `quarantined`, `withdrawn`,
`failed`, `paused`, `draining`. Only the methods here can write a state, so no
caller can invent one. `draining` is the graceful-removal state: not schedulable,
not yet gone, so an in-flight phase may finish before `finalize_drains()` turns it
into `withdrawn`.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

STATE_ACTIVE = "active"
STATE_QUARANTINED = "quarantined"
STATE_WITHDRAWN = "withdrawn"
STATE_FAILED = "failed"
STATE_PAUSED = "paused"
STATE_DRAINING = "draining"
ALL_STATES = (STATE_ACTIVE, STATE_QUARANTINED, STATE_WITHDRAWN, STATE_FAILED,
              STATE_PAUSED, STATE_DRAINING)

SCOPE_RUN = "run"
SCOPE_GLOBAL = "global"

WITHDRAWALS_PATH = Path("adverge") / "membership" / "withdrawals.json"


def _atomic_json(path: Path, payload: Mapping[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".%s-" % path.name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _append_jsonl(path: Path, record: Mapping[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(dict(record), sort_keys=True) + "\n")


# ── durable withdrawals ────────────────────────────────────────────────────
def load_withdrawals(path: Optional[Path] = None) -> Dict[str, dict]:
    """Operator withdrawals keyed by harness. A missing or broken file is empty.

    A deliberate stop must survive a new task id and a restart, so it lives here
    rather than only in a run's membership file.
    """
    target = Path(path) if path is not None else WITHDRAWALS_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_withdrawal(harness: str, reason: str,
                    scope: str = SCOPE_GLOBAL,
                    path: Optional[Path] = None,
                    clock=None) -> dict:
    """Persist one withdrawal and return the record that was written."""
    data = load_withdrawals(path)
    record = {"reason": str(reason), "scope": str(scope),
              "decided_at": (clock or time.time)()}
    data[str(harness)] = record
    _atomic_json(Path(path) if path is not None else WITHDRAWALS_PATH, data)
    return record


def clear_withdrawal(harness: str, path: Optional[Path] = None) -> bool:
    """Clear one durable withdrawal. False when there was nothing to clear."""
    data = load_withdrawals(path)
    key = str(harness)
    if key not in data:
        return False
    del data[key]
    _atomic_json(Path(path) if path is not None else WITHDRAWALS_PATH, data)
    return True


# ── members ────────────────────────────────────────────────────────────────
@dataclass
class Member:
    """One cell's run-scoped state. `revision` is the matrix revision it froze at."""

    harness: str
    llm: Optional[str] = None
    state: str = STATE_ACTIVE
    cause: str = ""
    axis: str = ""
    phase: str = ""
    round: int = 0
    decided_by: str = "system"
    decided_at: float = 0.0
    failovers: int = 0
    substitutions: int = 0
    revision: int = 0

    @property
    def blocked(self) -> bool:
        return self.state != STATE_ACTIVE

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class MembershipStore:
    """The single writer for one task's membership file."""

    def __init__(self, task_dir: Path, task_id: str, clock=None):
        self.task_dir = Path(task_dir)
        self.task_id = str(task_id)
        self._clock = clock or time.time
        self._path = self.task_dir / "membership.json"
        self._events = self.task_dir / "ledger" / "agent_membership.jsonl"
        self._decisions = self.task_dir / "ledger" / "membership_decisions.jsonl"
        self._members: Dict[str, Member] = {}
        self.frozen = False
        self.revision = 0

    # -- persistence -------------------------------------------------------
    def load(self) -> "MembershipStore":
        """Read the file if it exists. A malformed file is an empty pool, not a crash."""
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return self
        if not isinstance(data, dict):
            return self
        self.frozen = bool(data.get("frozen", False))
        self.revision = int(data.get("revision") or 0)
        for row in data.get("members") or []:
            try:
                member = Member(**dict(row))
            except TypeError:
                continue
            self._members[member.harness] = member
        return self

    def save(self) -> None:
        payload = {
            "task_id": self.task_id,
            "frozen": self.frozen,
            "revision": self.revision,
            "updated_at": self._clock(),
            "members": [self._members[h].to_dict() for h in sorted(self._members)],
        }
        _atomic_json(self._path, payload)

    def _event(self, name: str, member: Member, extra: Optional[dict] = None) -> dict:
        record = {
            "ts": self._clock(),
            "task_id": self.task_id,
            "event": name,
            "harness": member.harness,
            "llm": member.llm,
            "state": member.state,
            "cause": member.cause,
            "axis": member.axis,
            "phase": member.phase,
            "round": member.round,
            "decided_by": member.decided_by,
            "revision": member.revision,
        }
        if extra:
            record.update(extra)
        _append_jsonl(self._events, record)
        return record

    # -- freeze ------------------------------------------------------------
    def freeze(self, cells: List[Mapping[str, Any]], revision: int = 0,
               withdrawals: Optional[Mapping[str, Mapping[str, Any]]] = None) -> List[str]:
        """Snapshot the effective pool at dispatch. Idempotent.

        `cells` is a list of `{harness, llm}` rows — normally the eligible rows of
        `MatrixState.effective(...)`. A durable withdrawal seeds the member as
        already withdrawn, carrying the recorded reason, so a stop decided before
        this run existed is honoured without touching configuration.
        """
        if self.frozen:
            return sorted(self._members)
        durable = withdrawals if withdrawals is not None else {}
        for row in cells:
            harness = str(row.get("harness") or "")
            if not harness:
                continue
            prior = durable.get(harness) or {}
            self._members[harness] = Member(
                harness=harness,
                llm=row.get("llm"),
                state=STATE_WITHDRAWN if prior else STATE_ACTIVE,
                cause=str(prior.get("reason", "dispatch")),
                decided_by="operator" if prior else "system",
                decided_at=self._clock(),
                revision=int(revision),
            )
        self.frozen = True
        self.revision = int(revision)
        self.save()
        for harness in sorted(self._members):
            self._event("membership.frozen", self._members[harness])
        return sorted(self._members)

    def _require_frozen(self) -> None:
        if not self.frozen:
            raise RuntimeError("membership is not frozen; call freeze() at dispatch")

    # -- transitions -------------------------------------------------------
    def withdraw(self, harness: str, cause: str, scope: str = SCOPE_RUN,
                 mode: str = "drain", decided_by: str = "user") -> Member:
        """Remove a cell. `drain` marks it and lets the current phase finish.

        `mode="now"` writes `withdrawn` immediately; the caller is then
        responsible for terminating any in-flight process group, which is why the
        default is the graceful form.
        """
        if mode not in ("drain", "now"):
            raise ValueError("withdraw mode must be 'drain' or 'now'")
        self._require_frozen()
        member = self._members[str(harness)]
        member.state = STATE_DRAINING if mode == "drain" else STATE_WITHDRAWN
        member.cause = str(cause)
        member.decided_by = decided_by
        member.decided_at = self._clock()
        self.save()
        self._event("membership.draining" if mode == "drain" else "membership.withdrawn",
                    member, {"scope": scope})
        return member

    def finalize_drains(self) -> List[str]:
        """Turn every `draining` member into `withdrawn` at a phase boundary.

        Called by the round boundary, after the phases that were already running
        have returned. Returns the harness ids that finished draining.
        """
        self._require_frozen()
        done: List[str] = []
        for harness in sorted(self._members):
            member = self._members[harness]
            if member.state == STATE_DRAINING:
                member.state = STATE_WITHDRAWN
                member.cause = member.cause or "drained"
                member.decided_at = self._clock()
                done.append(harness)
                self._event("membership.withdrawn", member, {"scope": SCOPE_RUN})
        if done:
            self.save()
        return done

    def restore(self, harness: str, decided_by: str = "user") -> Member:
        """Clear a run-scoped stop. The durable record is cleared by the caller."""
        self._require_frozen()
        member = self._members[str(harness)]
        member.state = STATE_ACTIVE
        member.cause = "restored"
        member.axis = ""
        member.decided_by = decided_by
        member.decided_at = self._clock()
        self.save()
        self._event("membership.restored", member)
        return member

    def mark_failed(self, harness: str, code: str, axis: str, phase: str,
                    round_num: int) -> Member:
        self._require_frozen()
        member = self._members[str(harness)]
        member.state = STATE_FAILED
        member.cause = str(code)
        member.axis = str(axis)
        member.phase = str(phase)
        member.round = int(round_num)
        member.decided_by = "system"
        member.decided_at = self._clock()
        self.save()
        self._event("membership.failed", member)
        return member

    def quarantine(self, harness: str, code: str) -> Member:
        """LLM-axis stop. Identity and binding survive, so recovery is automatic."""
        self._require_frozen()
        member = self._members[str(harness)]
        member.state = STATE_QUARANTINED
        member.cause = str(code)
        member.axis = "llm"
        member.decided_by = "system"
        member.decided_at = self._clock()
        self.save()
        self._event("membership.quarantined", member)
        return member

    def pause_all(self, cause: str = "operator_pause") -> List[Member]:
        """Hold the pool. Only `active` members are paused; a tombstone stays a tombstone."""
        self._require_frozen()
        for harness in sorted(self._members):
            member = self._members[harness]
            if member.state == STATE_ACTIVE:
                member.state = STATE_PAUSED
                member.cause = str(cause)
                member.decided_by = "user"
                member.decided_at = self._clock()
                self._event("membership.paused", member)
        self.save()
        return self.members()

    def resume_all(self) -> List[Member]:
        """Release a hold. `withdrawn` and `failed` are not revived by a resume."""
        self._require_frozen()
        for harness in sorted(self._members):
            member = self._members[harness]
            if member.state == STATE_PAUSED:
                member.state = STATE_ACTIVE
                member.cause = "resumed"
                member.decided_by = "user"
                member.decided_at = self._clock()
                self._event("membership.resumed", member)
        self.save()
        return self.members()

    def bind_route(self, harness: str, llm: str, cause: str) -> Member:
        """Record a failover onto another LLM. The harness id, and critic identity, stay."""
        self._require_frozen()
        member = self._members[str(harness)]
        previous = member.llm
        member.llm = str(llm)
        member.failovers += 1
        member.cause = str(cause)
        member.decided_by = "system"
        member.decided_at = self._clock()
        if member.state == STATE_QUARANTINED:
            member.state = STATE_ACTIVE
        self.save()
        self._event("membership.route_failover", member,
                    {"previous_llm": previous, "llm": member.llm})
        return member

    # -- queries -----------------------------------------------------------
    def members(self) -> List[Member]:
        return [self._members[h] for h in sorted(self._members)]

    def member(self, harness: str) -> Member:
        return self._members[str(harness)]

    def find(self, harness: str) -> Optional[Member]:
        return self._members.get(str(harness))

    def eligible(self, exclude: Optional[List[str]] = None) -> List[Member]:
        excluded = set(exclude or [])
        return [m for m in self.members()
                if m.state == STATE_ACTIVE and m.harness not in excluded]

    def summary(self) -> Dict[str, Any]:
        counts = {state: 0 for state in ALL_STATES}
        for member in self.members():
            counts[member.state] = counts.get(member.state, 0) + 1
        return {"frozen": self.frozen, "revision": self.revision,
                "total": len(self._members), "by_state": counts,
                "measured_at": self._clock()}


def note_frozen_ignored(task_dir: Path, request: Mapping[str, Any],
                        clock=None) -> dict:
    """Record a matrix or membership mutation that arrived for a frozen run.

    The run is not mutated and not aborted; the request is recorded so the
    operator is never left believing an in-flight run changed shape.
    """
    record = {"ts": (clock or time.time)(), "event": "membership.frozen_ignored",
              "task_id": Path(task_dir).name, "request": dict(request or {})}
    _append_jsonl(Path(task_dir) / "ledger" / "agent_membership.jsonl", record)
    return record


def record_decision(task_dir: Path, task_id: str, action: str,
                    decided_by: str = "operator", clock=None) -> dict:
    """Append one continue/pause/abort decision. Append-only, never rewritten."""
    record = {"ts": (clock or time.time)(), "task_id": str(task_id),
              "action": str(action), "decided_by": str(decided_by)}
    _append_jsonl(Path(task_dir) / "ledger" / "membership_decisions.jsonl", record)
    return record
