"""One invocation lifecycle: preflight, checkpoints, ledgers, stall, handoff (W4).

An invocation is one harness session doing one phase of one mode. The run-level
result is too coarse to answer the questions that matter when a session dies:
what was this session for, how full was its context, what did it actually
produce, and what should the next session be told? This module answers them in
one place and records the answers beside the task.

    preflight  -> start checkpoint -> context ledger -> effects -> stall
               -> handoff -> completion (requires an effect)

Two rules are enforced, not documented:

* **Completion requires an effect.** :meth:`InvocationScope.complete` is
  ``ok: false`` when the ledger is empty. A claim is not an artifact.
* **Thresholds act.** ``70%`` asks for a refresh, ``85%`` for compaction, and
  ``92%`` stops the invocation and writes a handoff. An unknown context window
  is the conservative one-shot: no invented utilisation, no invented stop.

The handoff is bounded and redacted. It carries goal, constraints, references,
evidence and the ledgers; it never carries a full transcript or a secret.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

try:  # research ships the estimator; a sibling repo may not.
    from adverge.runner.context_budget import estimate_tokens
except Exception:  # noqa: BLE001 - a missing estimator is a conservative one-shot
    def estimate_tokens(text: Any) -> int:
        """The conservative fallback: one token per four characters, minimum 1."""
        return max(1, len(str(text or "")) // 4)

SCHEMA_VERSION = 1
HANDOFF_VERSION = 1

#: The three actions, in the order the thresholds read.
ACTION_CONTINUE = "continue"
ACTION_REFRESH = "refresh"
ACTION_COMPACT = "compact"
ACTION_STOP = "stop"

REFRESH_AT = 0.70
COMPACT_AT = 0.85
STOP_AT = 0.92

#: Bounds on one handoff document. The full artifacts stay on disk; the handoff
#: names them.
EVIDENCE_CAP = 20
REF_CAP = 20
EXCERPT_CHARS = 1200
GOAL_CHARS = 500

#: Values that look like credentials are replaced before they reach a handoff.
_SECRET = re.compile(
    r"(sk-[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{20,}|ghp_[A-Za-z0-9]{20,}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,})")


def redact(value: Any) -> str:
    """Redact one handoff string with the closed PART 485 family set.

    The invocation module predated `context_plan`; its four-pattern subset left
    `sk_`, `rc-`, `nvapi-`, `thk_`, AWS, Slack and JWT shapes in a handoff. The
    runner's `handoff.redact` is the one closed set, so delegate to it and keep
    the local pattern as a fallback for the import edge.
    """
    text = str(value or "")
    try:
        from adverge.runner import handoff as _handoff

        text = _handoff.redact(text)
    except Exception:  # noqa: BLE001 - the local subset still applies
        pass
    return _SECRET.sub("[redacted]", text)


def _redact_row(row: Mapping[str, Any]) -> Dict[str, Any]:
    """Bound and redact every value of one evidence row (PART 486)."""
    out: Dict[str, Any] = {}
    for key, value in dict(row).items():
        if isinstance(value, str):
            out[key] = redact(value)[:2000]
        elif isinstance(value, (int, float, bool)) or value is None:
            out[key] = value
        else:
            out[key] = redact(json.dumps(value, default=str))[:2000]
    return out


def _now() -> float:
    return round(time.time(), 3)


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


def _append_jsonl(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True) + "\n")


def action_for(util: Optional[float]) -> str:
    """The threshold action for one utilisation, or ``continue`` when unknown.

    ``util`` is ``tokens / window``. An unknown window is not zero and not one:
    it is the conservative one-shot, so the action is ``continue`` and the
    record says ``window_known: false``.
    """
    if util is None:
        return ACTION_CONTINUE
    if util >= STOP_AT:
        return ACTION_STOP
    if util >= COMPACT_AT:
        return ACTION_COMPACT
    if util >= REFRESH_AT:
        return ACTION_REFRESH
    return ACTION_CONTINUE


class InvocationScope:
    """The lifecycle of one invocation, recorded under ``<task>/invocations/``."""

    def __init__(self, root: Path, *, task_id: str, invocation_id: str,
                 harness: str, phase: str, window: Optional[int],
                 goal: str = "", constraints: Sequence[str] = (),
                 refs: Sequence[str] = (), deadline_s: Optional[float] = None,
                 runtime_id: str = "", parent_id: str = "") -> None:
        self.root = Path(root)
        self.task_id = str(task_id)
        self.invocation_id = str(invocation_id)
        self.harness = str(harness)
        self.phase = str(phase)
        self.window = int(window) if isinstance(window, (int, float)) and window > 0 else 0
        self.goal = redact(goal)[:GOAL_CHARS]
        self.constraints = [redact(value)[:200] for value in constraints][:10]
        self.refs = [redact(value)[:300] for value in refs][:REF_CAP]
        self.deadline_s = deadline_s
        # Provenance: the live runtime unit that produced this call and its
        # owner run, so a recorded call can be traced to the activity surface.
        self.runtime_id = str(runtime_id or "")
        self.parent_id = str(parent_id or "")
        self.dir = self.root / "invocations" / self.invocation_id
        self.started_at = _now()
        self._started_mono = time.monotonic()
        self._effects: List[Dict[str, Any]] = []
        self._context: List[Dict[str, Any]] = []
        self._last_signature = ""
        self._last_artifact = ""
        self._repeats = 0
        self._stall_reason = ""

    # ---------------------------------------------------------------- creation

    @classmethod
    def begin(cls, root: Path | str, *, task_id: str, invocation_id: str,
              harness: str, phase: str, window: Optional[int],
              goal: str = "", constraints: Sequence[str] = (),
              refs: Sequence[str] = (),
              deadline_s: Optional[float] = None,
              runtime_id: str = "", parent_id: str = "") -> "InvocationScope":
        """Preflight and the start checkpoint. Never invents a capability."""
        scope = cls(root, task_id=task_id, invocation_id=invocation_id,
                    harness=harness, phase=phase, window=window, goal=goal,
                    constraints=constraints, refs=refs, deadline_s=deadline_s,
                    runtime_id=runtime_id, parent_id=parent_id)
        _write_json(scope.dir / "start.json", {
            "schema_version": SCHEMA_VERSION,
            "handoff_version": HANDOFF_VERSION,
            "invocation_id": scope.invocation_id,
            "task_id": scope.task_id,
            "runtime_id": scope.runtime_id,
            "parent_id": scope.parent_id,
            "harness": scope.harness,
            "phase": scope.phase,
            "window": scope.window,
            "window_known": scope.window > 0,
            "one_shot": scope.window <= 0,
            "deadline_s": scope.deadline_s,
            "goal": scope.goal,
            "constraints": scope.constraints,
            "refs": scope.refs,
            "started_at": scope.started_at,
        })
        return scope

    # ------------------------------------------------------------- the ledgers

    def observe(self, prompt: str, *, tokens_est: Optional[int] = None,
                truncated: bool = False,
                window: Optional[int] = None) -> Dict[str, Any]:
        """Record one context reading and return the facts the caller acts on."""
        if isinstance(window, (int, float)) and window > 0:
            self.window = int(window)
        tokens = int(tokens_est) if isinstance(tokens_est, int) and tokens_est >= 0 \
            else estimate_tokens(prompt)
        util = (tokens / self.window) if self.window > 0 else None
        action = action_for(util)
        row = {
            "seq": len(self._context) + 1,
            "ts": _now(),
            "tokens_est": tokens,
            "window": self.window,
            "window_known": self.window > 0,
            "util": round(util, 4) if util is not None else None,
            "truncated": bool(truncated),
            "action": action,
            "prompt_sha256": hashlib.sha256(
                str(prompt or "").encode("utf-8")).hexdigest(),
        }
        self._context.append(row)
        _append_jsonl(self.dir / "context.jsonl", row)
        return dict(row)

    def effect(self, kind: str, ref: str, detail: str = "") -> Dict[str, Any]:
        """Record one artifact the invocation actually produced."""
        row = {"seq": len(self._effects) + 1, "ts": _now(),
               "kind": redact(kind)[:60], "ref": redact(ref)[:500],
               "detail": redact(detail)[:300]}
        self._effects.append(row)
        _append_jsonl(self.dir / "effects.jsonl", row)
        return dict(row)

    def tick(self, *, plan_signature: str = "",
             artifact: str = "") -> Dict[str, Any]:
        """Stall detection: a repeated plan with no new artifact, or a deadline.

        The signature is the prompt/plan of the step; the artifact is the path
        the step claims to have produced. Two identical ticks in a row mean the
        invocation is repeating itself, which is a stall even before the
        deadline.
        """
        same_plan = bool(plan_signature) and plan_signature == self._last_signature
        same_artifact = artifact == self._last_artifact
        self._repeats = self._repeats + 1 if (same_plan and same_artifact) else 0
        deadline_hit = (
            self.deadline_s is not None
            and (time.monotonic() - self._started_mono) > float(self.deadline_s))
        row = {"seq": len(self._context) + 1, "ts": _now(),
               "signature": plan_signature[:64], "artifact": artifact[:300],
               "repeats": self._repeats, "deadline_hit": deadline_hit,
               # One repeat is enough: the second identical tick is the stall,
               # not the third. A docstring that promises this and a threshold
               # of two would call the same stall a "still working" state.
               "stalled": self._repeats >= 1 or deadline_hit}
        self._last_signature = plan_signature
        self._last_artifact = artifact
        if row["stalled"]:
            self._stall_reason = "deadline" if deadline_hit else "repeated_plan"
        _append_jsonl(self.dir / "ticks.jsonl", row)
        return row

    # --------------------------------------------------------------- handoff

    def handoff(self, *, status: str, pending: Sequence[str] = (),
                checklist: Sequence[str] = (),
                evidence: Sequence[Mapping[str, Any]] = ()) -> Dict[str, Any]:
        """Write the bounded next-session document and return it."""
        last = self._context[-1] if self._context else {}
        payload = {
            "schema_version": SCHEMA_VERSION,
            "handoff_version": HANDOFF_VERSION,
            "invocation_id": self.invocation_id,
            "task_id": self.task_id,
            "harness": self.harness,
            "phase": self.phase,
            "status": str(status),
            "goal": self.goal,
            "constraints": list(self.constraints),
            "refs": list(self.refs),
            "checklist": [redact(item)[:200] for item in checklist][:REF_CAP],
            "pending": [redact(item)[:200] for item in pending][:REF_CAP],
            # PART 486: the evidence row is the one handoff field that is read
            # back into a verifier prompt; it was neither redacted nor bounded.
            "evidence": [_redact_row(row) for row in evidence][:EVIDENCE_CAP],
            "effects": list(self._effects)[:EVIDENCE_CAP],
            "context": {
                "observations": len(self._context),
                "last_util": last.get("util"),
                "last_action": last.get("action"),
                "window": self.window,
                "window_known": self.window > 0,
                "truncated": bool(last.get("truncated")),
            },
            "stalled": bool(self._stall_reason),
            "stall_reason": self._stall_reason,
            "created_at": _now(),
        }
        text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        payload["handoff_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
        _write_json(self.dir / "handoff.json", payload)
        return payload

    # ------------------------------------------------------------- completion

    def complete(self, *, status: str = "completed") -> Dict[str, Any]:
        """Close the scope. An invocation with no effect is not complete."""
        context = self._context[-1] if self._context else {}
        summary = {
            "invocation_id": self.invocation_id,
            "task_id": self.task_id,
            "harness": self.harness,
            "phase": self.phase,
            "status": str(status),
            "effects": len(self._effects),
            "observations": len(self._context),
            "last_util": context.get("util"),
            "last_action": context.get("action"),
            "stalled": bool(self._stall_reason),
            "ok": bool(self._effects),
            "reason": "" if self._effects else "no_effect",
        }
        _write_json(self.dir / "summary.json", summary)
        return summary

    # ----------------------------------------------------------------- reads

    @property
    def effects(self) -> List[Dict[str, Any]]:
        return list(self._effects)

    @property
    def stalled(self) -> bool:
        return bool(self._stall_reason)

    def summary(self) -> Dict[str, Any]:
        """The in-memory summary, without writing anything."""
        context = self._context[-1] if self._context else {}
        return {
            "invocation_id": self.invocation_id,
            "task_id": self.task_id,
            "harness": self.harness,
            "phase": self.phase,
            "effects": len(self._effects),
            "observations": len(self._context),
            "last_util": context.get("util"),
            "last_action": context.get("action"),
            "stalled": bool(self._stall_reason),
            "handoff": str(self.dir / "handoff.json"),
        }
