#!/usr/bin/env python3
"""The one function the round driver calls (PART 317 §317.8).

`apply_round_boundary` composes the classifier, the LLM circuit, the loss policy
and the membership store into a single call per round boundary. It spawns nothing
itself: the two recovery paths arrive as injected callables, so every branch is
testable without a harness on PATH, and the hook never imports a mode module or
edits a predicate, threshold, or weight.

Order inside one call:

    1. finalize drains           (`draining` -> `withdrawn`, after in-flight work)
    2. count present drafts      (present means a real, non-empty draft)
    3. classify every non-present outcome onto its axis
    4. aggregate route failures into one circuit decision per LLM
    5. quarantine the peers sharing that LLM, in one sweep
    6. ask the policy for exactly one action and execute it
    7. record the boundary and return it

Step 5 is the correlated-outage rule: after test 4 opens a circuit, every active
member bound to that LLM is quarantined with one cause, so five harnesses on one
dead API produce one circuit and one sweep, not five independent retry storms.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from adverge.health.failure_codes import FailureCode, classify_spawn
from adverge.membership.policy import (
    ACTION_DEGRADE,
    ACTION_FAIL,
    ACTION_FAILOVER,
    ACTION_NONE,
    ACTION_PARK,
    ACTION_SUBSTITUTE,
    RUN_CLASS_ADVERSARIAL,
    LossPolicy,
    assert_effective_quorum,
    decide_loss,
)
from adverge.membership.store import STATE_ACTIVE, STATE_QUARANTINED, MembershipStore

LIVE_STATES = ("active", "quarantined")


@dataclass
class BoundaryResult:
    action: str = ACTION_NONE
    run_class: str = RUN_CLASS_ADVERSARIAL
    quorum: Dict[str, object] = field(default_factory=dict)
    codes: Dict[str, str] = field(default_factory=dict)
    axes: Dict[str, str] = field(default_factory=dict)
    replacements: List[str] = field(default_factory=list)
    drained: List[str] = field(default_factory=list)
    requires_decision: bool = False
    blocked_reason: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {"action": self.action, "run_class": self.run_class,
                "quorum": self.quorum, "codes": self.codes, "axes": self.axes,
                "replacements": self.replacements, "drained": self.drained,
                "requires_decision": self.requires_decision,
                "blocked_reason": self.blocked_reason}


def write_blocked(task_dir: Path, payload: Mapping[str, object]) -> Path:
    """Atomically write `.blocked.json`; the resume path reads it verbatim."""
    task_dir = Path(task_dir)
    task_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(task_dir), prefix=".blocked-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(dict(payload), handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        target = task_dir / ".blocked.json"
        os.replace(tmp, target)
        return target
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_blocked(task_dir: Path) -> Optional[dict]:
    """Read the hold record, or None when the run is not held."""
    try:
        data = json.loads((Path(task_dir) / ".blocked.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _split_route(route: object) -> Tuple[str, str]:
    """A fallback route is written either `llm` or `vendor/model`; either is accepted."""
    text = str(route or "").strip()
    if "/" in text:
        vendor, model = text.split("/", 1)
        # `vendor/model` names the provider record `vendor` and pins its model;
        # returning the joined string made the record lookup miss and spawned the
        # harness with an empty model.
        return vendor.strip(), model.strip()
    return text, ""


def _outcome_code(outcome: object, circuit, llm: Optional[str],
                  threshold: int = 3) -> FailureCode:
    """Accept a FailureCode, a spawn-result-shaped object, or a mapping."""
    if isinstance(outcome, FailureCode):
        return outcome
    returncode = getattr(outcome, "returncode", None)
    stderr = getattr(outcome, "stderr", None)
    if isinstance(outcome, Mapping):
        returncode = outcome.get("returncode", returncode)
        stderr = outcome.get("stderr", stderr) or ""
    failures = 0
    if llm:
        for row in circuit.snapshot():
            if row.get("llm_id") == llm:
                failures = int(row.get("consecutive_failures") or 0)
                break
    return classify_spawn(returncode, stderr or "", attempts_exhausted=True,
                          route_consecutive_failures=failures,
                          circuit_failure_threshold=threshold)


def runtime_view(store: MembershipStore, circuit) -> Dict[str, Dict[str, object]]:
    """Build the `runtime` mapping `MatrixState.resolve()` and health consume.

    One shape, built in one place, so the matrix, the health number and the GUI
    cannot disagree about what is alive.
    """
    rows: Dict[str, Dict[str, object]] = {}
    open_llms = {row.get("llm_id"): row.get("state")
                 for row in circuit.snapshot()}
    for member in store.members():
        circuit_state = str(open_llms.get(member.llm) or "closed")
        rows[member.harness] = {
            "state": "quarantined" if member.state == STATE_QUARANTINED else member.state,
            "circuit": "open" if member.state == STATE_QUARANTINED else circuit_state,
            "harness_ok": member.state != "failed" or member.axis != "harness",
            "cause": member.cause,
            "llm": member.llm,
        }
    return rows


def apply_round_boundary(*,
                         store: MembershipStore,
                         circuit,
                         policy: LossPolicy,
                         drafts: Dict[str, object],
                         outcomes: Dict[str, object],
                         phase: str,
                         round_num: int,
                         stage_name: str,
                         failover_for: Callable[[str], Optional[Sequence[str]]],
                         substitute_pool: Callable[[], Sequence[object]],
                         spawn_on_route: Callable[[object], bool],
                         spawn_substitute: Callable[[object], bool],
                         emit: Callable[[str, dict], None],
                         substitutions_used: int = 0,
                         task_dir: Optional[Path] = None) -> BoundaryResult:
    """Classify, circuit, decide, apply, record — one call per round boundary.

    `drafts` is what the frozen GENERATE and REVISE phases produced
    (`{harness: path or None}`); `outcomes` carries the spawn outcome for every
    member that produced nothing. `task_dir` defaults to `tasks/<task_id>`.
    """
    result = BoundaryResult()
    result.drained = store.finalize_drains()

    quorum = assert_effective_quorum(drafts, policy)
    present = int(quorum["effective_quorum"])
    present_ids = set(quorum["present_agents"])
    codes: Dict[str, str] = {}
    axes: Dict[str, str] = {}
    llm_failures: List[str] = []
    harness_failures: List[str] = []
    opened_llms: List[str] = []

    for harness, outcome in (outcomes or {}).items():
        member = store.find(harness)
        if member is None:
            # A stale spawner report must be recorded, never dereferenced.
            codes[harness] = "u_unclassified"
            axes[harness] = "unknown"
            continue
        if harness in present_ids:
            if member.llm:
                circuit.record_success(member.llm)
            continue
        code = _outcome_code(outcome, circuit, member.llm)
        codes[harness] = code.code
        axes[harness] = code.axis
        if code.is_llm_axis:
            llm_failures.append(harness)
            if member.llm:
                state = circuit.record_failure(member.llm, code.code, code.detail)
                if state == "open" and member.llm not in opened_llms:
                    opened_llms.append(member.llm)
        elif code.is_harness_axis:
            harness_failures.append(harness)

    for llm in opened_llms:
        for peer in store.members():
            # Never quarantine a member that produced a draft this round: a real
            # draft is better evidence that the route works than a peer's failure
            # is evidence that it does not.
            if (peer.llm == llm and peer.state == STATE_ACTIVE
                    and peer.harness not in present_ids):
                store.quarantine(peer.harness, codes.get(peer.harness,
                                                          "l_provider_outage"))
                emit("membership.quarantined", peer.to_dict())

    failover_candidates: List[str] = []
    for harness in llm_failures:
        member = store.member(harness)
        if member.failovers >= policy.max_failovers_per_agent:
            continue
        for route in (failover_for(harness) or ()):
            llm_id, _model = _split_route(route)
            if circuit.eligible(llm_id):
                failover_candidates.append(harness)
                break

    stage_ids = set(drafts or {}) | set(outcomes or {})
    substitute_candidates = [member.harness for member in substitute_pool()
                             if getattr(member, "state", "") == STATE_ACTIVE
                             and member.harness not in stage_ids]

    decision = decide_loss(llm_failures=llm_failures,
                           harness_failures=harness_failures,
                           present=present,
                           policy=policy,
                           failover_candidates=failover_candidates,
                           substitute_candidates=substitute_candidates,
                           substitutions_used=substitutions_used)

    result.action = decision.action
    result.run_class = decision.run_class
    result.quorum = quorum
    result.codes = codes
    result.axes = axes
    result.requires_decision = decision.requires_decision

    held_dir = Path(task_dir) if task_dir is not None else Path("tasks") / store.task_id

    if decision.action == ACTION_FAILOVER and decision.target_agent:
        attempted = False
        for route in (failover_for(decision.target_agent) or ()):
            llm_id, _model = _split_route(route)
            if not circuit.eligible(llm_id):
                continue
            attempted = True
            member = store.bind_route(decision.target_agent, llm_id, "l_axis_failover")
            ok = bool(spawn_on_route(member))
            emit("membership.route_failover",
                 {"harness": member.harness, "llm": llm_id, "ok": ok})
            if ok:
                result.replacements.append(member.harness)
            else:
                store.mark_failed(member.harness, "l_failover_failed", "llm",
                                  phase, round_num)
                _requorum(result, llm_failures, present, policy)
            return result
        if not attempted:
            # The route set changed between selection and execution. Re-decide;
            # never report an action that did not happen.
            _requorum(result, llm_failures, present, policy)
        return result

    if decision.action == ACTION_SUBSTITUTE and decision.target_agent and substitute_candidates:
        lost = store.mark_failed(decision.target_agent,
                                 codes.get(decision.target_agent, "h_unknown"),
                                 "harness", phase, round_num)
        emit("membership.failed", lost.to_dict())
        picked = store.member(substitute_candidates[0])
        ok = bool(spawn_substitute(picked))
        emit("membership.substituted", {"lost": lost.harness,
                                        "replacement": picked.harness, "ok": ok})
        if ok:
            result.replacements.append(picked.harness)
        else:
            store.mark_failed(picked.harness, "h_substitute_failed", "harness",
                              phase, round_num)
            _requorum(result, llm_failures, present, policy)
        return result

    if decision.action == ACTION_DEGRADE:
        emit("health.run_degraded", {"stage": stage_name, "round": round_num,
                                     "run_class": result.run_class,
                                     "quorum": quorum,
                                     "one_survivor": present == 1})
        return result

    if decision.action == ACTION_PARK:
        result.blocked_reason = decision.reason
        write_blocked(held_dir, {
            "status": "blocked",
            "reason": "agent_pool_degraded" if present else "no_survivor",
            "detail": decision.reason,
            "stage": stage_name,
            "round": round_num,
            "quorum": quorum,
            "revision": store.revision,
            "resume_token": "%s:%d:%d" % (store.task_id, round_num, store.revision),
            "options": ["continue", "pause", "abort"],
        })
        emit("health.requires_decision",
             {"stage": stage_name, "round": round_num, "quorum": quorum,
              "reason": decision.reason, "alive": present,
              "options": ["continue", "pause", "abort"]})
        return result

    if decision.action == ACTION_FAIL:
        emit("health.run_failed", {"stage": stage_name, "round": round_num,
                                   "quorum": quorum, "reason": decision.reason})
        return result

    emit("health.updated", {"stage": stage_name, "round": round_num,
                            "quorum": quorum, "llms": circuit.snapshot(),
                            "run_class": result.run_class})
    return result


def _requorum(result: BoundaryResult, llm_failures: Sequence[str],
              present: int, policy: LossPolicy) -> None:
    """Re-decide after a failed recovery attempt, without recovery candidates."""
    again = decide_loss(llm_failures=list(llm_failures), harness_failures=[],
                        present=present, policy=policy,
                        failover_candidates=[], substitute_candidates=[])
    result.action = again.action
    result.requires_decision = again.requires_decision
    result.run_class = again.run_class
    result.blocked_reason = again.reason


def resume_parked(task_dir: Path, store: MembershipStore,
                  policy: LossPolicy) -> Dict[str, object]:
    """Release a hold at a phase boundary, re-evaluating the gate.

    A resume is refused when nothing can generate: releasing a hold with no
    eligible member would produce a run that immediately holds again, which reads
    to the operator as a broken button. The refusal names the reason instead.
    """
    held = read_blocked(task_dir)
    if held is None:
        return {"resumed": False, "reason": "not_held", "eligible": []}
    store.load()
    store.resume_all()
    eligible = [m.harness for m in store.eligible()]
    if not eligible:
        return {"resumed": False, "reason": "no_eligible_member",
                "eligible": [], "hold": held}
    target = Path(task_dir) / ".blocked.json"
    try:
        target.unlink()
    except OSError:
        pass
    return {"resumed": True, "reason": "operator_continue", "eligible": eligible,
            "hold": held}
