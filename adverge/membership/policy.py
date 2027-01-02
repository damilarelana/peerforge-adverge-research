#!/usr/bin/env python3
"""Deterministic loss policy: classify, then act, in a fixed order (PART 317 §317.7).

The policy is a pure function over counts and codes. It performs no I/O, spawns
nothing, and reads no clock, so every branch is testable and the same inputs
always produce the same record.

Order is normative because the alternatives record different facts for the same
failure:

  1. LLM-axis failure with a fallback LLM and budget left      -> failover
  2. harness-axis failure with an unused active member         -> substitute
  3. no present draft                                          -> park
  4. below the quorum floor                                    -> degrade / park / fail
  5. otherwise                                                 -> none

The three policy values that matter:

  `on_degrade`           ask | continue | fail      what to do below the floor
  `auto_continue_when`   never | last_agent_standing  whether one survivor proceeds
                                                     without waiting for a human
  `allow_last_agent_standing`  true | false           whether one survivor may run at all

`ask` + `auto_continue_when: last_agent_standing` is the shipped pair: an
unattended run finishes on one verified survivor, while a two-or-more loss below
the floor holds for a decision. That is the operator requirement stated exactly —
finish if you can, ask if finishing would change what the result means, and never
present a one-member verdict as convergence.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Sequence

ACTION_SUBSTITUTE = "substitute"
ACTION_FAILOVER = "failover"
ACTION_DEGRADE = "degrade"
ACTION_PARK = "park"
ACTION_FAIL = "fail"
ACTION_NONE = "none"
ALL_ACTIONS = (ACTION_SUBSTITUTE, ACTION_FAILOVER, ACTION_DEGRADE, ACTION_PARK,
               ACTION_FAIL, ACTION_NONE)

RUN_CLASS_ADVERSARIAL = "adversarial"
RUN_CLASS_LAST_AGENT = "last_agent_standing"
RUN_CLASS_HALTED = "halted"

VERDICT_CONVERGED = "converged"
VERDICT_VERIFICATION_ONLY = "verification_only_pass"

# Part 2 mode table, reused rather than re-derived. `swarm_relay` is the widest
# fixed-role mode, so it has the highest floor.
MODE_MIN_AGENTS: Dict[str, int] = {
    "swarm_solo": 1,
    "swarm_relay": 3,
    "swarm_convergence": 2,
    "swarm_sidekick": 2,
    "swarm_verifier": 2,
    # Same-task chained handoff: one harness per pass, at least two passes.
    "swarm_sequential": 2,
    # Phased structure: the explorer pool plus the proof team are composed
    # passes; the floor is the smallest structure that still has three phases.
    "swarm_phased": 3,
    # Task-tree swarm: one lead plus at least one helper.
    "swarm_tasktree": 2,
    # The exploration dispatcher's phase plan. It is not a user-selectable mode,
    # but it is a canonical plan in `runner.engine.PLANS`.
    "explore_ac": 1,
}


def _canonical_mode(mode: str) -> str:
    """Normalise a spelling without importing `adverge.modes` at module load."""
    from adverge.modes.aliases import normalize_mode

    return str(normalize_mode(mode))


@dataclass(frozen=True)
class LossPolicy:
    on_degrade: str = "ask"
    auto_continue_when: str = RUN_CLASS_LAST_AGENT
    quorum_floor: int = 2
    degrade_floor: int = 1
    allow_last_agent_standing: bool = True
    max_failovers_per_agent: int = 1
    max_substitutions_per_phase: int = 1
    decision_timeout_seconds: int = 0

    @classmethod
    def from_config(cls, config: dict, mode: str = "swarm_convergence") -> "LossPolicy":
        block = (config or {}).get("agent_membership", {}) or {}
        loss = block.get("loss_policy", {}) or {}
        source = str(loss.get("quorum_floor_source", "mode_minimum"))
        mode_floor = int(MODE_MIN_AGENTS.get(_canonical_mode(mode), 2))
        if source == "explicit":
            floor = int(loss.get("quorum_floor", mode_floor))
        else:
            floor = mode_floor
        return cls(
            on_degrade=str(loss.get("on_degrade", "ask")),
            auto_continue_when=str(loss.get("auto_continue_when",
                                            RUN_CLASS_LAST_AGENT)),
            quorum_floor=max(1, floor),
            degrade_floor=max(1, int(loss.get("degrade_floor", 1))),
            allow_last_agent_standing=bool(
                loss.get("allow_last_agent_standing", True)),
            max_failovers_per_agent=max(0, int(loss.get("max_failovers_per_agent", 1))),
            max_substitutions_per_phase=max(
                0, int(loss.get("max_substitutions_per_phase", 1))),
            decision_timeout_seconds=max(0, int(loss.get("decision_timeout_seconds", 0))),
        )

    def validate(self) -> None:
        """Fail closed on an unknown value; a typo must not become a silent policy."""
        if self.on_degrade not in ("ask", "continue", "fail"):
            raise ValueError("unknown on_degrade %r" % (self.on_degrade,))
        if self.auto_continue_when not in ("never", RUN_CLASS_LAST_AGENT):
            raise ValueError("unknown auto_continue_when %r"
                             % (self.auto_continue_when,))
        if self.degrade_floor > self.quorum_floor:
            raise ValueError("degrade_floor exceeds quorum_floor")
        if self.degrade_floor < 1:
            raise ValueError("degrade_floor must be at least 1")


@dataclass(frozen=True)
class LossDecision:
    action: str
    target_agent: Optional[str]
    reason: str
    run_class: str
    quorum: int
    quorum_floor: int
    requires_decision: bool
    announce: bool = False

    def to_dict(self) -> Dict[str, object]:
        return {"action": self.action, "target_agent": self.target_agent,
                "reason": self.reason, "run_class": self.run_class,
                "quorum": self.quorum, "quorum_floor": self.quorum_floor,
                "requires_decision": self.requires_decision,
                "announce": self.announce}


def decide_loss(*,
                llm_failures: Sequence[str],
                harness_failures: Sequence[str],
                present: int,
                policy: LossPolicy,
                failover_candidates: Sequence[str] = (),
                substitute_candidates: Sequence[str] = (),
                substitutions_used: int = 0) -> LossDecision:
    """Decide one action for one round boundary. Total over every input."""
    present = max(0, int(present))
    first_llm = list(llm_failures)[0] if llm_failures else None
    first_harness = list(harness_failures)[0] if harness_failures else None

    if first_llm and failover_candidates:
        return LossDecision(ACTION_FAILOVER, first_llm,
                            "route failure with a fallback route available",
                            RUN_CLASS_ADVERSARIAL, present, policy.quorum_floor,
                            False, True)

    if (first_harness and substitute_candidates
            and substitutions_used < policy.max_substitutions_per_phase):
        return LossDecision(ACTION_SUBSTITUTE, first_harness,
                            "harness failure with an eligible unused member",
                            RUN_CLASS_ADVERSARIAL, present, policy.quorum_floor,
                            False, True)

    if present == 0:
        return LossDecision(ACTION_PARK, None,
                            "no member can generate; the run holds and asks",
                            RUN_CLASS_HALTED, present, policy.quorum_floor,
                            True, True)

    if present < policy.quorum_floor:
        one_survivor = present == 1
        if one_survivor and not policy.allow_last_agent_standing:
            return LossDecision(ACTION_PARK, None,
                                "one member left; last-agent-standing disabled",
                                RUN_CLASS_ADVERSARIAL, present,
                                policy.quorum_floor, True, True)
        if one_survivor and policy.auto_continue_when == RUN_CLASS_LAST_AGENT:
            return LossDecision(ACTION_DEGRADE, None,
                                "one survivor; continuing as last_agent_standing",
                                RUN_CLASS_LAST_AGENT, present,
                                policy.quorum_floor, False, True)
        if policy.on_degrade == "continue":
            return LossDecision(ACTION_DEGRADE, None,
                                "quorum shortfall; on_degrade=continue",
                                RUN_CLASS_ADVERSARIAL, present,
                                policy.quorum_floor, False, True)
        if policy.on_degrade == "fail":
            return LossDecision(ACTION_FAIL, None,
                                "quorum shortfall; on_degrade=fail",
                                RUN_CLASS_ADVERSARIAL, present,
                                policy.quorum_floor, False, True)
        return LossDecision(ACTION_PARK, None,
                            "quorum shortfall; on_degrade=ask",
                            RUN_CLASS_ADVERSARIAL, present, policy.quorum_floor,
                            True, True)

    run_class = RUN_CLASS_LAST_AGENT if present == 1 else RUN_CLASS_ADVERSARIAL
    if present == 1 and not policy.allow_last_agent_standing:
        return LossDecision(ACTION_PARK, None,
                            "one member left; last-agent-standing disabled",
                            RUN_CLASS_ADVERSARIAL, present,
                            policy.quorum_floor, True, True)
    return LossDecision(ACTION_NONE, None, "pool satisfies quorum", run_class,
                        present, policy.quorum_floor, False, False)


def assert_effective_quorum(drafts: dict, policy: LossPolicy) -> dict:
    """Count usable drafts, never configured members.

    A path that is missing, empty, or None is absent. The count is over present
    drafts because a configured-but-dead member must not satisfy a floor.
    """
    present, failed = [], []
    for harness, draft in (drafts or {}).items():
        if draft is None:
            failed.append(harness)
            continue
        path = Path(draft)
        if not path.exists() or path.stat().st_size == 0:
            failed.append(harness)
            continue
        present.append(harness)
    return {"effective_quorum": len(present),
            "required_minimum": policy.quorum_floor,
            "configured_pool": len(drafts or {}),
            "present_agents": sorted(present),
            "failed_agents": sorted(failed)}


def accept_converged_verdict(converged: bool, quorum_report: dict,
                             run_class: str,
                             round_integrity: Optional[dict] = None) -> bool:
    """Withhold acceptance of a converged verdict that was not adversarial.

    FREEZE-1: the convergence predicate itself is untouched. This is an outer
    gate. A single member produces an empty critique set, which satisfies the
    predicate vacuously; accepting it would record agreement that never happened.

    ``round_integrity`` (PART 413) adds the second way the same predicate can be
    satisfied vacuously: an empty objection list produced by a critic that never
    answered, or by two members that wrote one draft. Both are round-level facts,
    so a further round can still earn the verdict — which is why the pool's model
    diversity is *not* checked here: the pool is frozen at dispatch and another
    round cannot change it. The pool decides the final run class instead.

    ``None`` (the default) is exactly the predicate this function had before the
    argument existed, so every existing caller keeps its behaviour.
    """
    if not converged:
        return False
    if run_class != RUN_CLASS_ADVERSARIAL:
        return False
    if int(quorum_report.get("effective_quorum", 0)) < 2:
        return False
    if round_integrity:
        critique = round_integrity.get("critique") or {}
        if critique.get("applicable", True) and not critique.get("covered"):
            return False
        if (round_integrity.get("drafts") or {}).get("duplicates"):
            return False
    return True


def completion_verdict(converged: bool, quorum_report: dict, run_class: str) -> str:
    """The label written into the result record."""
    if converged and run_class == RUN_CLASS_ADVERSARIAL \
            and int(quorum_report.get("effective_quorum", 0)) >= 2:
        return VERDICT_CONVERGED
    return VERDICT_VERIFICATION_ONLY


def policy_from_session(config: dict, session_config: Optional[dict],
                        mode: str) -> LossPolicy:
    """File policy with a per-run override, validated once at dispatch.

    A session override deep-merges over `agent_membership.loss_policy`, so one
    headless run can hold instead of degrading without editing the file.
    """
    merged = dict(config or {})
    override = (session_config or {}).get("agent_membership") or {}
    if override:
        block = dict(merged.get("agent_membership") or {})
        loss = dict(block.get("loss_policy") or {})
        loss.update((override.get("loss_policy") or {}))
        block["loss_policy"] = loss
        merged["agent_membership"] = block
    policy = LossPolicy.from_config(merged, mode)
    policy.validate()
    return policy
