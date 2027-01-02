# adverge/phases/workflow_mapping.py
"""Acknowledge the run's real shape: task, AC mode, layers and swarm axes.

The same prompt has different paths depending on the selected AC mode, the
swarm's topology / interaction protocol / orchestration, the work kind (image
brief, meeting minutes, prover, story, draft review) and the abstraction layer
that performs a step. Prompt understanding alone is therefore not enough: it
must be mapped to a workflow and reconciled as the run iterates and repairs.

The abstraction layers are recorded separately so a sidekick pair and a
convergence mesh are not flattened into one "agent swarm":

* ``subagent`` — work inside one agent or one pattern step (for example the
  PatternRunner's ``critics-01`` call or a phase runner's explorer). Harness
  internal tool/sub-agent work is opaque and is labelled as not observable.
* ``agent`` — one agent/role in the execution plan or one synthesis-panel call.
* ``ac_mode_configuration`` — the selected AC mode's roster, stage panel,
  declared stage calls/rounds and mode configuration (including a nested
  ``agent_mode`` when a phased agent is a ``research_pass``).
* ``swarm_topology`` — which agents exchange work: edges/hub/groups/schedule.
* ``agent_interaction_protocol`` — ordered cross-agent phases and challenge
  rules.
* ``orchestration`` — who coordinates, tracks and gates the run.

A phase concept can appear at both the intra-agent/pattern level and the
swarm-between-agents level (for example an agent's own verify and the swarm's
VERIFY phase). The ``repetition`` block names the overlap and keeps the layers
distinct: an internal check never replaces the swarm-level phase.

The task breakdown is sized after prompt understanding: stages, task/call
units, depth, breadth and a declared call estimate, with every stage and task
carrying its layer, assignment, workflow role and expected output.

This module is the deterministic mapping/audit seam. It calls no model:

* :func:`build` maps the prompt understanding (domain, intent, entities,
  executor) and the detected work kind to the product's named workflow pattern,
  records the selected AC mode's swarm axes, layers and sized breakdown, and
  assigns pattern steps to roles from the mode plan. It never silently changes
  the operator's AC mode or an explicit pattern.
* :func:`reconcile` compares the original prompt understanding + workflow
  mapping with iteration or repair findings and records drift and the next
  action. A stochastic model or the agent swarm may propose updates, but the
  check and the selection rules stay deterministic and reviewable.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

SCHEMA_VERSION = 2

#: Ordered abstraction layers. Each layer names its scope and whether its work
#: can be repeated at the swarm level between agents.
ABSTRACTION_LEVELS: Tuple[Dict[str, Any], ...] = (
    {"order": 1, "id": "subagent", "scope": "inside one agent or one pattern step",
     "repeated_at_swarm_level": False},
    {"order": 2, "id": "agent", "scope": "one agent/role or one stage-panel call",
     "repeated_at_swarm_level": False},
    {"order": 3, "id": "ac_mode_configuration",
     "scope": "selected AC mode roster, panel, rounds and stage call table",
     "repeated_at_swarm_level": False},
    {"order": 4, "id": "swarm_topology",
     "scope": "which agents exchange work (edges, hub, groups, schedule)",
     "repeated_at_swarm_level": True},
    {"order": 5, "id": "agent_interaction_protocol",
     "scope": "ordered cross-agent phases and challenge/revision rules",
     "repeated_at_swarm_level": True},
    {"order": 6, "id": "orchestration",
     "scope": "coordination, task tracking and gates across the run",
     "repeated_at_swarm_level": True},
)

#: Work kind -> the product's named workflow pattern.
WORKFLOW_FOR_KIND: Dict[str, Dict[str, str]] = {
    "general": {"pattern": "general", "label": "General phased problem solving"},
    "review": {"pattern": "review_a_draft", "label": "Review a draft / draft finalization"},
    "proof": {"pattern": "general", "label": "The prover (general phased structure)"},
    "creative_writing": {"pattern": "write_a_story", "label": "Write a story"},
    "minutes_extraction": {"pattern": "prepare_meeting_minutes",
                           "label": "Prepare meeting minutes"},
    "image_generation": {"pattern": "create_an_image", "label": "Create an image"},
    "code_repair": {"pattern": "general", "label": "General phased repair"},
}

#: Role names by pattern step kind. Assignment is only made to a role the
#: selected AC mode actually plans; otherwise the row says unassigned.
_ROLE_CANDIDATES: Dict[str, Sequence[str]] = {
    "work_apart": ("draft-1", "draft-2", "candidate-1", "candidate-2",
                   "generator", "member-01", "step1", "main", "sidekick",
                   "lead", "writer"),
    "work_together": ("chair", "lead", "writer", "generator", "draft-1",
                      "main", "sidekick"),
    "combine": ("chair", "writer", "fixer", "lead", "generator", "main",
                "sidekick"),
    "choose": ("verifier", "chair", "lead", "judge-1", "writer", "main",
               "sidekick"),
    "outside_check": ("verifier", "judge-1", "tester", "chair", "lead",
                      "sidekick"),
    "work_alone": ("main", "writer", "generator", "lead", "candidate-1",
                   "sidekick", "step1"),
    "final": ("chair", "lead", "writer", "fixer", "main", "sidekick"),
}

#: Step kind -> abstraction/workflow role. This is the role within the
#: workflow, distinct from the provider route's display name.
_ROLE_IN_WORKFLOW: Dict[str, str] = {
    "work_apart": "parallel_explorer_or_critic",
    "work_together": "collaborative_team_member",
    "combine": "combiner_or_chair",
    "choose": "selector_or_chair",
    "outside_check": "independent_verifier",
    "work_alone": "producer_or_renderer",
    "final": "deliverable_assembler",
}

#: Expected output by pattern + step id. The fallback remains explicit rather
#: than inventing a promise the pattern does not make.
_EXPECTED_OUTPUT: Dict[str, Dict[str, str]] = {
    "general": {
        "explore": "independent candidate answers, challenged assumptions and an alternative angle",
        "prove": "strongest candidate worked into a proof/disproof with decisive checks and open objections",
        "judge": "ACCEPT/REJECT verdict with the exact gap or accepted proof",
    },
    "review_a_draft": {
        "critics": "critique from one assigned angle with quoted claims and blocking ITEM lines",
        "synthesize": "actionable review: Blocking issues, Concrete recommendations, Open tensions",
        "verify": "ACCEPT/REJECT verdict plus factual/counterfactual objections",
    },
    "review_a_draft_split": {
        "critics": "critique from one assigned angle with quoted claims and blocking ITEM lines",
        "blocking": "Blocking issues section with one item per distinct issue",
        "rest": "Concrete recommendations and Open tensions sections",
        "verify": "ACCEPT/REJECT verdict plus coverage of every blocking issue",
    },
    "prepare_meeting_minutes": {
        "extract": "supported decisions, action items and open questions with exact quotes",
        "draft": "Markdown minutes: Decisions, Action items table and Open questions",
        "verify": "ACCEPT/REJECT verdict or explicit unverified items",
    },
    "create_an_image": {
        "directions": "distinct visual directions with framing, lighting, palette and mood",
        "brief": "crisp image-generation brief with subject, setting, composition, style and avoid list",
        "brief_check": "ACCEPT/REJECT verdict with the exact ambiguity to fix",
        "render": "final image plus a two-sentence chosen-direction summary",
    },
    "write_a_story": {
        "premises": "distinct story premises with varied conflicts and a consequential choice",
        "select": "chosen premise expanded into one concrete pressure/choice/consequence paragraph",
        "write": "500-700 word short story draft from the winning sketch",
        "edit": "finished story with a title, preserving the central choice",
    },
}

#: Panel/role outputs for tasks that run at the synthesis/judge stage.
_PANEL_EXPECTED_OUTPUT: Dict[str, str] = {
    "writer": "question-grounded answer",
    "generator": "complete first answer",
    "tester": "pruned and revised grounded answer",
    "fixer": "final tightly grounded answer",
    "main": "grounded draft/answer from the main author",
    "sidekick": "review/revision of the main draft",
    "draft-1": "independent grounded draft",
    "draft-2": "independent grounded draft with a different line of reasoning",
    "chair": "single converged answer with unresolved tensions in uncertainties",
    "verifier": "selected and grounded answer",
    "step1": "first ordered chain step output",
    "lead": "task breakdown, assignments and final synthesis",
    "helper-1": "claimed leaf result or artifact",
    "helper-2": "claimed leaf result or artifact",
}

_PANEL_ROLE_IN_WORKFLOW: Dict[str, str] = {
    "writer": "producer", "generator": "producer", "main": "producer",
    "draft-1": "independent_producer", "draft-2": "independent_producer",
    "sidekick": "critic_or_reviser", "tester": "critic_or_reviser",
    "fixer": "converger_or_selector", "chair": "converger_or_selector",
    "verifier": "converger_or_selector", "step1": "ordered_step",
    "lead": "coordinator", "helper-1": "leaf_worker", "helper-2": "leaf_worker",
}

BRAIN_DEFAULTS = {
    "prompt_understanding": ("workflow_model_when_available; local_model_chain; "
                             "deterministic_keyword_and_medical_floor"),
    "workflow_mapping": "deterministic_catalogue_with_operator_override",
    "task_breakdown": "deterministic_task_plan_from_understanding_and_pattern",
    "task_sizing": "declared_stage_task_call_tables_estimates_not_measurements",
    "task_assignment": "selected_ac_mode_plan",
    "task_assignment_by_layer": ("mode_plan_roles; pattern_runner_subagent_roles "
                                 "when the selected mode executes a pattern"),
    "layer_resolution": "explicit_uncertainty_over_known_mode_stage_and_pattern_tables",
    "iteration_reconciliation": "deterministic_drift_check_over_agent_updates",
    "repair_reconciliation": "structured_gate_findings_to_owning_stage",
    "acceptance": "independent_gate",
    "agents_may_not_silently_change_mode_or_pattern": True,
}

_DRIFT_WORDS = (
    "no_on_topic_evidence", "off_topic", "off-topic", "wrong subject",
    "not about the question", "irrelevant", "misunderstood",
    "claims_do_not_share_the_question", "claims_do_not_cover_question",
)

#: Pattern step kind -> phase concepts it repeats/shape-checks.
_STEP_CONCEPTS: Dict[str, Sequence[str]] = {
    "work_apart": ("generate",),
    "work_together": ("generate", "revise", "combine"),
    "combine": ("combine",),
    "choose": ("select",),
    "outside_check": ("verify",),
    "work_alone": ("generate",),
    "final": ("finalize",),
}

#: Declared protocol phase -> phase concept.
_PROTOCOL_CONCEPTS: Dict[str, str] = {
    "INGESTION": "intake",
    "EXPLORE_PLAN": "plan",
    "PLAN": "plan",
    "GENERATE": "generate",
    "IMPLEMENT": "generate",
    "CRITIQUE": "critique",
    "REVIEW": "critique",
    "REVISE": "revise",
    "RESPOND_REVISE": "revise",
    "CONVERGENCE": "combine",
    "CONVERGE": "combine",
    "VERIFY": "verify",
    "JUDGE": "verify",
    "SELECT": "select",
    "FINALIZE": "finalize",
    "FINAL_OUTPUT": "finalize",
}

_SAFE_MODE_KEYS = (
    "pattern", "auto_pattern", "topology", "interaction_protocol",
    "orchestration", "agent_kind", "agent_mode", "explorers", "team",
    "rounds", "workers", "max_retries", "lead", "sequence", "max_calls",
    "max_depth", "max_nodes", "max_statements", "lead_review_every",
    "quorum_floor_source", "phase_models",
)


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _mode_block(config: Optional[Mapping[str, Any]], mode: str) -> Mapping[str, Any]:
    modes = _mapping(config).get("modes")
    if not isinstance(modes, Mapping):
        return {}
    return _mapping(modes.get(str(mode or "")))


def _topology_default(mode: str) -> str:
    """The production default is mesh for phased; the engine default is complete."""
    return "mesh" if str(mode or "") == "swarm_phased" else "complete"


def _resolve_topology(config: Optional[Mapping[str, Any]],
                      session: Optional[Mapping[str, Any]],
                      mode: str) -> Dict[str, Any]:
    try:
        from adverge.swarm import topology as swarm_topology

        resolved = swarm_topology.from_config(
            session if isinstance(session, Mapping) else {},
            config if isinstance(config, Mapping) else {},
            str(mode or ""), default=_topology_default(mode))
        payload = resolved.to_dict() if hasattr(resolved, "to_dict") else {}
        return {
            "name": str(getattr(resolved, "name", "")
                        or payload.get("name")
                        or _topology_default(mode)),
            "source": "resolved",
            "schedule": [dict(row) for row in
                         (payload.get("schedule") or [])],
            "mesh_degree": getattr(resolved, "mesh_degree", None),
            "parallel_cap": getattr(resolved, "parallel_cap", None),
            "concurrency": getattr(resolved, "concurrency", None),
            "cross_critique": getattr(resolved, "cross_critique", None),
            "blind_first": getattr(resolved, "blind_first", None),
            "ring_direction": getattr(resolved, "ring_direction", None),
            "local_policy": getattr(resolved, "local_policy", None),
        }
    except Exception as exc:  # noqa: BLE001 - axes are evidence, not a gate
        return {"name": _topology_default(mode), "source": "default",
                "error": "%s: %s" % (type(exc).__name__, exc)}


def _resolve_protocol(config: Optional[Mapping[str, Any]],
                      session: Optional[Mapping[str, Any]],
                      mode: str,
                      topology: Mapping[str, Any]) -> Dict[str, Any]:
    explicit = None
    for source in (session, config, _mode_block(config, mode)):
        block = _mapping(source)
        if block.get("interaction_protocol"):
            explicit = block.get("interaction_protocol")
            break
    if isinstance(explicit, Mapping):
        phases = [str(row) for row in (explicit.get("phases") or [])]
        name = str(explicit.get("name") or explicit.get("protocol") or "declared")
        return {"name": name, "phases": phases, "source": "explicit"}
    if explicit:
        return {"name": str(explicit), "phases": [], "source": "explicit"}
    phases: List[str] = []
    try:
        from adverge.integrity import protocol_conformance

        phases = list(protocol_conformance.DECLARED_PROTOCOLS.get(str(mode or ""), []))
    except Exception:  # noqa: BLE001
        phases = []
    if not phases and topology.get("name") == "debate":
        phases = ["blind-openings", "challenge", "rebuttal", "blind-judge"]
    return {
        "name": ("topology-%s" % topology.get("name")
                 if topology.get("name") else "mode-declared"),
        "phases": phases,
        "source": "mode_protocol" if phases else "default",
    }


def _resolve_orchestration(config: Optional[Mapping[str, Any]],
                           session: Optional[Mapping[str, Any]],
                           mode: str) -> Dict[str, Any]:
    explicit = None
    for source in (session, config, _mode_block(config, mode)):
        block = _mapping(source)
        if block.get("orchestration"):
            explicit = block.get("orchestration")
            break
    mode_cfg = _mode_block(config, mode)
    return {
        "name": str(explicit or mode or "swarm_solo"),
        "mode": str(mode or "swarm_solo"),
        "source": "explicit" if explicit else "mode",
        "mode_config_keys": sorted(str(key) for key in mode_cfg.keys())[:24],
    }


def resolve_axes(config: Optional[Mapping[str, Any]] = None,
                 session: Optional[Mapping[str, Any]] = None,
                 mode: str = "swarm_solo") -> Dict[str, Any]:
    """The three swarm axes, recorded without inventing an undeclared value."""
    topology = _resolve_topology(config, session, mode)
    return {
        "ac_mode": str(mode or "swarm_solo"),
        "topology": topology,
        "interaction_protocol": _resolve_protocol(config, session, mode, topology),
        "orchestration": _resolve_orchestration(config, session, mode),
    }


def _safe_setting(value: Any) -> Any:
    """A bounded config value safe for the audit record (never credentials)."""
    if isinstance(value, Mapping):
        out: Dict[str, Any] = {"keys": sorted(str(k) for k in value.keys())[:16]}
        for key in ("name", "id", "harness", "provider_id", "model"):
            if key in value and isinstance(value.get(key), (str, int, float, bool)):
                out[key] = value[key]
        return out
    if isinstance(value, (list, tuple)):
        if len(value) <= 12 and all(
                isinstance(item, (str, int, float, bool)) for item in value):
            return list(value)
        return {"count": len(value)}
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return type(value).__name__


def _mode_config_summary(mode_cfg: Mapping[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key in _SAFE_MODE_KEYS:
        if key in mode_cfg and mode_cfg.get(key) is not None:
            out[key] = _safe_setting(mode_cfg.get(key))
    if "helpers" in mode_cfg:
        out["helpers"] = _safe_setting(mode_cfg.get("helpers"))
    if "agents" in mode_cfg:
        out["agents"] = _safe_setting(mode_cfg.get("agents"))
    return out


def _steps(pattern_id: str) -> List[Dict[str, Any]]:
    try:
        from adverge.orchestration import patterns

        shape = patterns.pattern(pattern_id)
        out: List[Dict[str, Any]] = []
        for step in shape.steps:
            row = {
                "id": step.id,
                "label": step.name,
                "kind": step.kind,
                "members": int(getattr(step, "members", 1) or 1),
                "rounds": int(getattr(step, "rounds", 1) or 1),
                "inputs": [str(item) for item in (getattr(step, "inputs", ()) or ())],
                "retry_target": str(getattr(step, "retry_target", "") or ""),
                "max_retries": int(getattr(step, "max_retries", 0) or 0),
                "expected_output": _expected_output(
                    str(shape.id or pattern_id), step.id, step.kind, step.name),
                "role_in_workflow": _ROLE_IN_WORKFLOW.get(
                    str(step.kind or "work_alone"), "worker"),
            }
            out.append(row)
        return out
    except Exception:  # noqa: BLE001
        return []


def _expected_output(pattern_id: str, step_id: str, kind: str,
                     label: str = "") -> str:
    by_pattern = _EXPECTED_OUTPUT.get(str(pattern_id or ""))
    if by_pattern and step_id in by_pattern:
        return by_pattern[step_id]
    if kind == "outside_check":
        return "ACCEPT/REJECT verdict with the exact gap"
    if kind == "final":
        return "final deliverable"
    return "%s result" % str(label or step_id or kind or "step")


def _roles_for_mode(mode: str) -> List[str]:
    try:
        from adverge.retrieval import ac

        return list(ac.plan(mode).get("roles") or [])
    except Exception:  # noqa: BLE001
        return []


def _pattern_roles(step: Mapping[str, Any]) -> List[str]:
    """The sub-agent role names the pattern runner actually invokes for a step."""
    sid = str(step.get("id") or "step")
    kind = str(step.get("kind") or "work_alone")
    members = max(1, int(step.get("members") or 1))
    if kind == "work_apart":
        return ["%s-%02d" % (sid, number) for number in range(1, members + 1)]
    if kind == "work_together":
        return (["%s-r01-%02d" % (sid, number) for number in range(1, members + 1)]
                + ["%s-synthesis" % sid])
    if kind == "outside_check":
        return ["%s-check" % sid]
    return ["%s-agent" % sid]


def _base_calls(step: Mapping[str, Any]) -> int:
    """Declared call units for one pattern step (before retry cycles)."""
    kind = str(step.get("kind") or "work_alone")
    members = max(1, int(step.get("members") or 1))
    rounds = max(1, int(step.get("rounds") or 1))
    if kind == "work_apart":
        return members
    if kind == "work_together":
        return members * rounds + 1
    return 1


def _assignment(steps: Sequence[Mapping[str, Any]], mode: str,
                pattern_id: str = "", applied: bool = False) -> List[Dict[str, Any]]:
    roles = _roles_for_mode(mode)
    rows: List[Dict[str, Any]] = []
    for step in steps:
        sid = str(step.get("id") or "")
        kind = str(step.get("kind") or "work_alone")
        candidates = _ROLE_CANDIDATES.get(kind, _ROLE_CANDIDATES["work_alone"])
        eligible = [name for name in candidates if name in roles]
        role = eligible[0] if eligible else ""
        pattern_roles = _pattern_roles(step)
        row = {
            "step": sid,
            "stage": sid,
            "step_kind": kind,
            "role": role or "unassigned",
            "eligible_roles": eligible,
            "pattern_roles": pattern_roles,
            "assigned": bool(role),
            "role_in_workflow": _ROLE_IN_WORKFLOW.get(kind, "worker"),
            "expected_output": step.get("expected_output")
            or _expected_output(pattern_id, sid, kind, str(step.get("label") or "")),
            "calls": _base_calls(step),
            "mode": str(mode or "swarm_solo"),
            "task_ids": [],
        }
        if mode == "swarm_phased" and not role:
            row.update({
                "role": pattern_roles[0] if len(pattern_roles) == 1 else "pattern-pool",
                "assigned": True,
                "source": "pattern_runner",
                "layer": "subagent",
            })
            rows.append(row)
            continue
        row.update({
            "source": "mode_plan" if role else "mode_plan_no_matching_role",
            "layer": "agent" if not applied else "subagent",
        })
        rows.append(row)
    return rows


def _pattern_tasks(pattern_id: str, steps: Sequence[Mapping[str, Any]],
                   assignment: Sequence[Mapping[str, Any]],
                   applied: bool) -> List[Dict[str, Any]]:
    """Every declared task/call unit in the pattern, with role + output."""
    by_stage = {str(row.get("stage") or row.get("step") or ""): row
                for row in assignment}
    tasks: List[Dict[str, Any]] = []
    for step in steps:
        sid = str(step.get("id") or "")
        kind = str(step.get("kind") or "work_alone")
        label = str(step.get("label") or sid)
        members = max(1, int(step.get("members") or 1))
        rounds = max(1, int(step.get("rounds") or 1))
        assign = by_stage.get(sid) or {}
        mode_role = str(assign.get("role") or "unassigned")
        eligible_roles = [str(item) for item in (assign.get("eligible_roles") or [])]
        if not eligible_roles and mode_role != "unassigned":
            eligible_roles = [mode_role]
        expected = str(step.get("expected_output")
                       or _expected_output(pattern_id, sid, kind, label))
        deps = [str(item) for item in (step.get("inputs") or [])
                if not str(item).startswith("$input:")
                and any(str(other.get("id")) == str(item) for other in steps)]
        base = {
            "stage": sid,
            "step_label": label,
            "kind": kind,
            "expected_output": expected,
            "role_in_workflow": _ROLE_IN_WORKFLOW.get(kind, "worker"),
            "mode_role": mode_role,
            "depends_on": deps,
            "layer": ("subagent" if applied else "advisory"),
            "execution_layer": ("pattern_runner_subagent" if applied else
                                "advisory_pattern_not_executed"),
            "executed": bool(applied),
            "calls": 1,
            "lenses": list(step.get("lenses") or []),
        }

        def add(task_id: str, role: str, *, member: Optional[int] = None,
                round_index: Optional[int] = None, lens: str = "",
                workflow_role: str = "", slot: int = 0) -> None:
            assigned_role = role if applied else (
                eligible_roles[slot % len(eligible_roles)]
                if eligible_roles else mode_role)
            row = dict(base)
            row.update({
                "id": task_id,
                "pattern_role": role,
                "role": assigned_role,
                "assigned_to": {
                    "layer": "subagent" if applied else "agent",
                    "role": assigned_role,
                    "source": ("pattern_runner" if applied else
                               str(assign.get("source") or "mode_plan")),
                    "eligible_roles": list(eligible_roles),
                },
                "member": member,
                "round": round_index,
                "lens": lens,
                "parallel_group": sid,
            })
            if workflow_role:
                row["role_in_workflow"] = workflow_role
            tasks.append(row)

        if kind == "work_apart":
            lenses = list(step.get("lenses") or [])
            for index in range(members):
                add("%s.member-%02d" % (sid, index + 1),
                    "%s-%02d" % (sid, index + 1), member=index + 1,
                    lens=lenses[index] if index < len(lenses) else "",
                    slot=index)
        elif kind == "work_together":
            for round_index in range(1, rounds + 1):
                for index in range(members):
                    add("%s.r%02d.member-%02d" % (sid, round_index, index + 1),
                        "%s-r%02d-%02d" % (sid, round_index, index + 1),
                        member=index + 1, round_index=round_index,
                        slot=(round_index - 1) * members + index)
            add("%s.synthesis" % sid, "%s-synthesis" % sid,
                workflow_role="team_synthesizer",
                slot=rounds * members)
        else:
            roles = _pattern_roles(step)
            add("%s.call" % sid, roles[0] if roles else "%s-agent" % sid)
    return tasks


def _execution_plan_record(mode: str) -> Dict[str, Any]:
    """The runner's PhasePlan when one exists; dedicated modes say so."""
    try:
        from adverge.runner.engine import plan_for

        plan = plan_for(mode)
        if not hasattr(plan, "roles"):
            return {
                "available": False,
                "runner": "dedicated_mode_runner",
                "reason": str(plan or "no PhasePlan for this mode"),
            }
        return {
            "available": True,
            "name": str(getattr(plan, "name", mode) or mode),
            "min_agents": getattr(plan, "min_agents", None),
            "max_agents": getattr(plan, "max_agents", None),
            "roles": list(getattr(plan, "roles", ()) or ()),
            "critique": bool(getattr(plan, "critique", False)),
            "revise": bool(getattr(plan, "revise", False)),
            "verify": bool(getattr(plan, "verify", False)),
            "max_rounds": getattr(plan, "max_rounds", None),
            "select": getattr(plan, "select", None),
        }
    except Exception as exc:  # noqa: BLE001 - dedicated/refused mode is evidence
        runner = {
            "swarm_sequential": "adverge.runner.chain",
            "swarm_phased": "adverge.modes.swarm_phased",
            "swarm_tasktree": "adverge.modes.swarm_tasktree",
        }.get(str(mode or ""), "")
        return {
            "available": False,
            "runner": runner or "unavailable",
            "reason": "%s: %s" % (type(exc).__name__, exc),
        }


def _panel_expected(role: str) -> str:
    if role in _PANEL_EXPECTED_OUTPUT:
        return _PANEL_EXPECTED_OUTPUT[role]
    if role.startswith("candidate-"):
        return "independently worded grounded candidate"
    if role.startswith("judge-"):
        return "strict entailment verdict"
    return "stage output for %s" % role


def _panel_role_kind(role: str) -> str:
    if role in _PANEL_ROLE_IN_WORKFLOW:
        return _PANEL_ROLE_IN_WORKFLOW[role]
    if role.startswith("candidate-"):
        return "independent_producer"
    if role.startswith("judge-"):
        return "independent_verifier"
    return "agent_role"


def _mode_tasks(ac_plan: Mapping[str, Any], judge_plan: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for role in list(ac_plan.get("roles") or []):
        rows.append({
            "id": "synthesis-panel.%s" % role,
            "stage": "synthesis_panel",
            "surface": "ac_mode_stage_panel",
            "layer": "agent",
            "role": str(role),
            "role_in_workflow": _panel_role_kind(str(role)),
            "expected_output": _panel_expected(str(role)),
            "calls": 1,
            "executed": True,
        })
    for role in list(judge_plan.get("roles") or []):
        rows.append({
            "id": "entailment-judge.%s" % role,
            "stage": "entailment_judge",
            "surface": "ac_mode_stage_panel",
            "layer": "agent",
            "role": str(role),
            "role_in_workflow": "independent_verifier",
            "expected_output": "strict entailment verdict (the citation/number gate stays final)",
            "calls": 1,
            "executed": True,
        })
    return rows


def _topology_pairs(config: Optional[Mapping[str, Any]],
                    session: Optional[Mapping[str, Any]],
                    mode: str,
                    roles: Sequence[str]) -> Dict[str, Any]:
    if len(roles) < 2:
        return {"member_basis": "stage_panel_roles", "roles": list(roles),
                "pair_count": 0, "edges": [],
                "note": "fewer than two stage-panel roles; no critique pair model"}
    try:
        from adverge.swarm import topology as swarm_topology

        resolved = swarm_topology.from_config(
            session if isinstance(session, Mapping) else {},
            config if isinstance(config, Mapping) else {},
            str(mode or ""), default=_topology_default(mode))
        pairs = swarm_topology.critique_pairs(list(roles), resolved)
        edges = ["%s->%s" % (critic, target) for critic, target in pairs]
        return {
            "member_basis": "stage_panel_roles",
            "roles": list(roles),
            "pair_count": len(pairs),
            "edges": edges[:24],
            "note": "pair count is deterministic for the stage-panel role names; "
                    "the engine's runtime members are the frozen pool",
        }
    except Exception as exc:  # noqa: BLE001
        return {"member_basis": "stage_panel_roles", "roles": list(roles),
                "pair_count": None, "edges": [],
                "error": "%s: %s" % (type(exc).__name__, exc)}


def _protocol_phases(mode: str, axes: Mapping[str, Any]) -> List[str]:
    protocol = _mapping(axes.get("interaction_protocol"))
    phases = [str(row) for row in (protocol.get("phases") or [])]
    if phases:
        return phases
    try:
        from adverge.integrity import protocol_conformance

        return list(protocol_conformance.DECLARED_PROTOCOLS.get(str(mode or ""), []))
    except Exception:  # noqa: BLE001
        return []


def _concepts_from_protocol(phases: Sequence[str]) -> List[str]:
    out: List[str] = []
    for phase in phases:
        key = str(phase or "").strip().upper()
        concept = _PROTOCOL_CONCEPTS.get(key) or key.lower()
        if concept and concept not in out:
            out.append(concept)
    return out


def _engine_concepts(execution_plan: Mapping[str, Any]) -> List[str]:
    if not execution_plan.get("available"):
        return []
    out = ["generate"]
    if execution_plan.get("critique"):
        out.append("critique")
    if execution_plan.get("revise"):
        out.append("revise")
    if execution_plan.get("verify"):
        out.append("verify")
    if execution_plan.get("select"):
        out.append("select")
    return out


def _pattern_concepts(steps: Sequence[Mapping[str, Any]]) -> List[str]:
    out: List[str] = []
    for step in steps:
        for concept in _STEP_CONCEPTS.get(str(step.get("kind") or ""), ()):
            if concept not in out:
                out.append(concept)
    return out


def _repetition(steps: Sequence[Mapping[str, Any]], applied: bool,
                mode: str, axes: Mapping[str, Any],
                execution_plan: Mapping[str, Any]) -> Dict[str, Any]:
    intra = _pattern_concepts(steps)
    protocol = _protocol_phases(mode, axes)
    swarm = _concepts_from_protocol(protocol)
    for concept in _engine_concepts(execution_plan):
        if concept not in swarm:
            swarm.append(concept)
    repeated = [concept for concept in intra if concept in swarm]
    if applied and repeated:
        status = "active_repetition_across_layers"
    elif repeated:
        status = "conceptual_overlap_pattern_advisory"
    else:
        status = "none"
    return {
        "intra_agent_pattern_concepts": intra,
        "swarm_level_concepts": swarm,
        "repeated_concepts": repeated,
        "pattern_execution": ("active_subagent_steps" if applied else
                              "advisory_pattern_only_in_this_mode"),
        "status": status,
        "internal_harness_work": "not_observable",
        "rule": ("A concept repeated at the swarm level between agents is still "
                 "performed at that layer even when an agent or pattern step uses "
                 "a similar concept internally; each task row names its layer."),
        "protocol_phases": protocol,
        "engine_phases": _engine_concepts(execution_plan),
    }


def _mode_profile(mode: str, config: Mapping[str, Any], session: Mapping[str, Any],
                  axes: Mapping[str, Any], ac_plan: Mapping[str, Any],
                  judge_plan: Mapping[str, Any], execution_plan: Mapping[str, Any],
                  applied: bool) -> Dict[str, Any]:
    mode_cfg = _mode_block(config, mode)
    mode_config = _mode_config_summary(mode_cfg)
    phased: Dict[str, Any] = {}
    if str(mode) == "swarm_phased":
        phased = {
            "explorers": session.get("phased_explorers", mode_cfg.get("explorers", 3)),
            "team": session.get("phased_team", mode_cfg.get("team", 4)),
            "rounds": session.get("phased_rounds", mode_cfg.get("rounds", 2)),
            "workers": session.get("phased_workers", mode_cfg.get("workers", 3)),
            "max_retries": session.get("phased_max_retries",
                                       mode_cfg.get("max_retries", 1)),
            "agent_kind": str(session.get("phased_agent_kind")
                              or mode_cfg.get("agent_kind") or "completion"),
            "nested_agent_mode": str(session.get("phased_agent_mode")
                                     or mode_cfg.get("agent_mode") or "swarm_solo"),
            "pattern_applied": bool(applied),
        }
    tasktree: Dict[str, Any] = {}
    if str(mode) == "swarm_tasktree":
        lead = mode_cfg.get("lead") or session.get("coordination_lead") or ""
        helpers = mode_cfg.get("helpers") or []
        if isinstance(lead, Mapping):
            lead = lead.get("name") or lead.get("id") or lead.get("harness") or ""
        if isinstance(helpers, list):
            helper_names = []
            for row in helpers[:16]:
                if isinstance(row, Mapping):
                    helper_names.append(str(row.get("name") or row.get("id")
                                            or row.get("harness") or ""))
                else:
                    helper_names.append(str(row))
            helper_count = len(helpers)
        else:
            helper_names = []
            helper_count = 0
        tasktree = {
            "lead": str(lead or "lead"),
            "helpers": [name for name in helper_names if name],
            "helper_count": helper_count,
            "coordination": "shared task-board tables; lead reviews/splits",
        }
    role_surfaces: List[Dict[str, Any]] = []
    for role in ac_plan.get("roles") or []:
        role_surfaces.append({
            "role": str(role), "surface": "ac_mode_stage_panel",
            "layer": "agent",
            "expected_output": _panel_expected(str(role)),
            "role_in_workflow": _panel_role_kind(str(role)),
        })
    for role in execution_plan.get("roles") or []:
        role_surfaces.append({
            "role": str(role), "surface": "execution_plan_member",
            "layer": "agent",
            "expected_output": "execution plan member output for %s" % role,
            "role_in_workflow": "plan_member",
        })
    return {
        "mode": str(mode),
        "execution_plan": execution_plan,
        "stage_panel": {
            "surface": "ac_mode_synthesis_stage",
            "roles": list(ac_plan.get("roles") or []),
            "calls": ac_plan.get("calls"),
            "utility_role": ac_plan.get("utility_role"),
        },
        "judge_panel": {
            "surface": "ac_mode_judge_stage",
            "roles": list(judge_plan.get("roles") or []),
            "calls": judge_plan.get("calls"),
            "second_opinion_calls": judge_plan.get("second_opinion_calls"),
        },
        "role_surfaces": role_surfaces,
        "mode_config": mode_config,
        "phased": phased,
        "tasktree": tasktree,
        "dedicated_runner": (not execution_plan.get("available")),
        "runner": execution_plan.get("runner") or "PhasePlan",
        "note": ("Roles on the synthesis stage panel and roles on the execution "
                 "plan are different surfaces even when they share a name."),
    }


def _layers(mode: str, axes: Mapping[str, Any], mode_profile: Mapping[str, Any],
            steps: Sequence[Mapping[str, Any]], applied: bool,
            repetition: Mapping[str, Any], ac_plan: Mapping[str, Any],
            execution_plan: Mapping[str, Any], pattern_id: str,
            topology_pairs: Mapping[str, Any]) -> Dict[str, Any]:
    pattern_roles: List[str] = []
    if applied:
        for step in steps:
            for role in _pattern_roles(step):
                if role not in pattern_roles:
                    pattern_roles.append(role)
    phased = _mapping(mode_profile.get("phased"))
    nested = str(phased.get("nested_agent_mode") or "")
    if not phased:
        nested = ""
    topology = dict(_mapping(axes.get("topology")))
    protocol = dict(_mapping(axes.get("interaction_protocol")))
    orchestration = dict(_mapping(axes.get("orchestration")))
    declared: List[str] = []
    try:
        from adverge.integrity import protocol_conformance

        declared = list(protocol_conformance.DECLARED_PROTOCOLS.get(str(mode or ""), []))
    except Exception:  # noqa: BLE001
        declared = []
    coordinator = ""
    try:
        coordinator = str(_mapping(axes.get("orchestration")).get("name") or "")
    except Exception:  # noqa: BLE001
        coordinator = ""
    return {
        "schema": "workflow-mapping-layers/2",
        "levels": [dict(row) for row in ABSTRACTION_LEVELS],
        "subagent": {
            "scope": "inside one agent or one pattern step; not a cross-agent exchange",
            "pattern_id": pattern_id,
            "pattern_applied_to_mode": bool(applied),
            "pattern_steps": [str(step.get("id") or "") for step in steps]
            if applied else [],
            "pattern_roles": pattern_roles,
            "execution_layer": ("pattern_runner_subagent" if applied else
                                "advisory_pattern_not_executed"),
            "nested_execution": ({
                "agent_kind": phased.get("agent_kind"),
                "nested_agent_mode": nested,
                "note": ("A research_pass phase agent runs a nested pass under "
                         "nested_agent_mode; that internal work is not observable "
                         "from this mapping and does not replace the outer steps.")
                if phased else {},
            }),
            "opaque_harness_internal": True,
            "note": ("Harness-internal tools/sub-agents are opaque. Only declared "
                     "pattern steps and the nested agent_mode configuration are "
                     "recorded here."),
        },
        "agent": {
            "scope": "one agent/role executing work or one synthesis-panel call",
            "execution_plan_roles": list(execution_plan.get("roles") or []),
            "stage_panel_roles": list(ac_plan.get("roles") or []),
            "per_agent_phases": {
                "generate": True,
                "critique": bool(execution_plan.get("critique")),
                "revise": bool(execution_plan.get("revise")),
                "verify": bool(execution_plan.get("verify")),
                "select": execution_plan.get("select"),
            },
            "max_rounds": execution_plan.get("max_rounds"),
            "min_agents": execution_plan.get("min_agents"),
            "max_agents": execution_plan.get("max_agents"),
            "nested_agent_mode": nested,
        },
        "ac_mode_configuration": {
            "mode": str(mode),
            "pattern": {
                "effective": "",
                "applied_to_mode": bool(applied),
            },
            "stage_calls": {
                "synthesis": ac_plan.get("calls"),
                "entailment_judge": mode_profile.get("judge_panel", {}).get("calls"),
            },
            "mode_config": dict(_mapping(mode_profile.get("mode_config"))),
            "phased": dict(phased),
            "tasktree": dict(_mapping(mode_profile.get("tasktree"))),
            "runner": mode_profile.get("runner"),
        },
        "swarm_topology": {
            **topology,
            "scope": "which agents exchange work between agents",
            "member_basis": topology_pairs.get("member_basis"),
            "roles_considered": topology_pairs.get("roles") or [],
            "critique_pair_count": topology_pairs.get("pair_count"),
            "critique_edges": list(topology_pairs.get("edges") or []),
            "pair_note": topology_pairs.get("note") or topology_pairs.get("error") or "",
            "repeated_at_swarm_level": True,
        },
        "agent_interaction_protocol": {
            **protocol,
            "scope": "ordered cross-agent phases and challenge/revision rules",
            "declared_for_mode": declared,
            "owner_layer": "swarm_between_agents",
            "repeats_intra_agent_concepts": list(
                _mapping(repetition).get("repeated_concepts") or []),
            "repeated_at_swarm_level": True,
        },
        "orchestration": {
            **orchestration,
            "scope": "coordination, task tracking and gates across the run",
            "coordinator": coordinator,
            "task_tree_tracking": True,
            "runner": mode_profile.get("runner"),
            "repeated_at_swarm_level": True,
        },
    }


def _longest_dependency_depth(steps: Sequence[Mapping[str, Any]]) -> int:
    by_id = {str(step.get("id") or ""): step for step in steps}
    memo: Dict[str, int] = {}

    def depth(sid: str, seen: Optional[set] = None) -> int:
        if sid in memo:
            return memo[sid]
        seen = set(seen or ())
        if sid in seen:
            return 1
        seen.add(sid)
        step = by_id.get(sid) or {}
        deps = [str(item) for item in (step.get("inputs") or [])
                if not str(item).startswith("$input:") and str(item) in by_id]
        value = 1 + max((depth(dep, seen) for dep in deps), default=0)
        memo[sid] = value
        return value

    return max((depth(sid) for sid in by_id), default=0)


def _route_stage_rows(route: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, raw in enumerate(route.get("stages") or [], 1):
        if not isinstance(raw, Mapping):
            continue
        rows.append({
            "id": str(raw.get("id") or "route-stage-%02d" % index),
            "label": str(raw.get("label") or raw.get("id") or "Route stage %d" % index),
            "kind": str(raw.get("mode") or raw.get("kind") or "work_alone"),
            "layer": "route_stage",
        })
    return rows


def _task_breakdown(pattern_id: str, steps: Sequence[Mapping[str, Any]],
                    assignment: Sequence[Mapping[str, Any]],
                    pattern_tasks: Sequence[Mapping[str, Any]],
                    mode_tasks: Sequence[Mapping[str, Any]],
                    ac_plan: Mapping[str, Any], judge_plan: Mapping[str, Any],
                    execution_plan: Mapping[str, Any], route: Mapping[str, Any],
                    applied: bool,
                    protocol_phases: Sequence[str]) -> Dict[str, Any]:
    by_stage = {str(row.get("stage") or row.get("step") or ""): row
                for row in assignment}
    stages: List[Dict[str, Any]] = []
    for index, step in enumerate(steps, 1):
        sid = str(step.get("id") or "")
        kind = str(step.get("kind") or "work_alone")
        members = max(1, int(step.get("members") or 1))
        rounds = max(1, int(step.get("rounds") or 1))
        base = _base_calls(step)
        assign = by_stage.get(sid) or {}
        deps = [str(item) for item in (step.get("inputs") or [])
                if not str(item).startswith("$input:")
                and any(str(other.get("id")) == str(item) for other in steps)]
        stages.append({
            "index": index,
            "id": sid,
            "label": str(step.get("label") or sid),
            "kind": kind,
            "layer": "subagent" if applied else "advisory",
            "inputs": list(step.get("inputs") or []),
            "depends_on": deps,
            "members": members,
            "rounds": rounds,
            "calls": {
                "min": base,
                "expected": base,
                "max": base,
                "basis": "declared pattern step (before retry cycles)",
            },
            "retry": {
                "target": str(step.get("retry_target") or ""),
                "max_retries": int(step.get("max_retries") or 0),
            },
            "assigned": {
                "mode_role": str(assign.get("role") or "unassigned"),
                "pattern_roles": list(assign.get("pattern_roles") or []),
                "layer": str(assign.get("layer") or "agent"),
                "source": str(assign.get("source") or ""),
            },
            "role_in_workflow": str(step.get("role_in_workflow")
                                    or _ROLE_IN_WORKFLOW.get(kind, "worker")),
            "expected_output": str(step.get("expected_output")
                                   or _expected_output(pattern_id, sid, kind,
                                                       str(step.get("label") or ""))),
        })
    base_expected = sum(_base_calls(step) for step in steps)
    retry_max = base_expected
    for index, step in enumerate(steps):
        retries = int(step.get("max_retries") or 0)
        target = str(step.get("retry_target") or "")
        if retries > 0 and target:
            target_index = next((pos for pos, other in enumerate(steps)
                                 if str(other.get("id")) == target), None)
            if target_index is not None:
                downstream = sum(_base_calls(other) for other in steps[target_index:])
                retry_max += retries * downstream
    route_stages = _route_stage_rows(route)
    max_parallel = 1
    for step in steps:
        kind = str(step.get("kind") or "")
        members = max(1, int(step.get("members") or 1))
        if kind in ("work_apart", "work_together"):
            max_parallel = max(max_parallel, members)
    distinct_pattern_roles = sorted({str(task.get("pattern_role") or "")
                                     for task in pattern_tasks
                                     if task.get("pattern_role")})
    depth = _longest_dependency_depth(steps)
    return {
        "stages": stages,
        "tasks": [dict(task) for task in pattern_tasks],
        "mode_tasks": [dict(task) for task in mode_tasks],
        "route_stages": route_stages,
        "size": {
            "depth": {
                "workflow_stages": len(stages),
                "dependency_depth": depth,
                "abstraction_levels": len(ABSTRACTION_LEVELS),
                "retry_cycles": max((int(step.get("max_retries") or 0)
                                     for step in steps), default=0),
                "mode_rounds": execution_plan.get("max_rounds"),
                "mode_stage_calls": {
                    "synthesis": ac_plan.get("calls"),
                    "entailment_judge": judge_plan.get("calls"),
                },
            },
            "breadth": {
                "max_parallel_members": max_parallel,
                "distinct_pattern_roles": distinct_pattern_roles,
                "distinct_pattern_role_count": len(distinct_pattern_roles),
                "stage_panel_roles": len(list(ac_plan.get("roles") or [])),
                "mode_agents_min": execution_plan.get("min_agents"),
                "mode_agents_max": execution_plan.get("max_agents"),
                "protocol_phases": len(list(protocol_phases)),
                "route_stages": len(route_stages),
            },
            "counts": {
                "workflow_stages": len(stages),
                "workflow_tasks": len(pattern_tasks),
                "workflow_calls": {
                    "min": base_expected,
                    "expected": base_expected,
                    "max": retry_max,
                },
                "mode_panel_tasks": len(mode_tasks),
                "route_stages": len(route_stages),
            },
            "basis": ("declared pattern steps, selected AC mode stage tables and "
                       "engine PhasePlan flags; estimates, not measured calls"),
        },
        "note": ("Sizing is recorded before dispatch from prompt understanding "
                 "and the selected mode; actual calls and rounds are measured by "
                 "the run ledger, not inferred here. Mode stage-panel tasks are "
                 "listed separately from the workflow pattern tasks because the "
                 "same mode uses both at different layers."),
    }


def build(task_description: Any,
          understanding: Optional[Mapping[str, Any]] = None,
          route: Optional[Mapping[str, Any]] = None,
          *,
          mode: str = "swarm_solo",
          config: Optional[Mapping[str, Any]] = None,
          session: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Map one understood prompt to a workflow for the selected mode/axes."""
    understanding = _mapping(understanding)
    route = _mapping(route)
    session = _mapping(session)
    config = _mapping(config)
    mode = str(mode or session.get("mode") or config.get("mode") or "swarm_solo")
    try:
        from adverge.modes.aliases import normalize_mode
        mode = str(normalize_mode(mode) or mode)
    except Exception:  # noqa: BLE001
        pass
    try:
        from adverge.orchestration import patterns

        hints = {
            "work_kind": (session.get("work_kind") or config.get("work_kind")
                          or understanding.get("work_kind") or ""),
            "task_kind": (session.get("task_kind") or config.get("task_kind")
                          or route.get("kind") or ""),
        }
        work = patterns.classify_work(task_description, hints=hints)
        recommended = str(work.get("pattern") or "general")
        resolved_requested = patterns.pattern(
            str(session.get("pattern") or _mode_block(config, mode).get("pattern")
                or "general")).id
    except Exception:  # noqa: BLE001 - a mapping fault must not block a run
        work = {"kind": "general", "pattern": "general", "confidence": 0.0,
                "low_confidence": True, "evidence": []}
        recommended = "general"
        resolved_requested = "general"
    mode_cfg = _mode_block(config, mode)
    requested_raw = str(session.get("pattern") or mode_cfg.get("pattern") or "")
    auto = bool(session.get("auto_pattern",
                            mode_cfg.get("auto_pattern", False)))
    if requested_raw == "auto" or (not requested_raw and auto):
        effective = recommended
        selected_by = "deterministic_work_classifier_auto"
    elif requested_raw:
        effective = resolved_requested
        selected_by = "operator_mode_pattern"
    else:
        effective = "general"
        selected_by = "advisory_default"
    try:
        from adverge.orchestration import patterns

        effective = str(patterns.pattern(effective).id)
    except Exception:  # noqa: BLE001
        pass
    steps = _steps(effective)
    axes = resolve_axes(config, session, mode)
    brief = _mapping(understanding.get("prompt_brief")
                     or understanding.get("brief"))
    workflow_kind = str(work.get("kind") or "general")
    workflow_label = (WORKFLOW_FOR_KIND.get(workflow_kind)
                      or WORKFLOW_FOR_KIND["general"])
    applied_to_mode = str(mode) == "swarm_phased"
    assignment = _assignment(steps, mode, effective, applied_to_mode)
    pattern_tasks = _pattern_tasks(effective, steps, assignment, applied_to_mode)
    task_stage_ids: Dict[str, List[str]] = {}
    for task in pattern_tasks:
        task_stage_ids.setdefault(str(task.get("stage") or ""), []).append(
            str(task.get("id") or ""))
    for row in assignment:
        row["task_ids"] = sorted(task_stage_ids.get(str(row.get("stage") or ""), []))
    ac_plan = {}
    judge_plan = {}
    try:
        from adverge.retrieval import ac

        ac_plan = dict(ac.plan(mode))
        judge_plan = dict(ac.plan_judge(mode))
    except Exception:  # noqa: BLE001
        ac_plan = {"mode": mode, "roles": [], "calls": None}
        judge_plan = {"mode": mode, "roles": [], "calls": None}
    execution_plan = _execution_plan_record(mode)
    protocol_phases = _protocol_phases(mode, axes)
    topology_pairs = _topology_pairs(
        config, session, mode, list(ac_plan.get("roles") or []))
    repetition = _repetition(steps, applied_to_mode, mode, axes,
                             execution_plan)
    mode_tasks = _mode_tasks(ac_plan, judge_plan)
    mode_profile = _mode_profile(mode, config, session, axes, ac_plan,
                                 judge_plan, execution_plan, applied_to_mode)
    layers = _layers(mode, axes, mode_profile, steps, applied_to_mode,
                     repetition, ac_plan, execution_plan, effective,
                     topology_pairs)
    # Fill the effective pattern into the ac_mode_configuration layer after
    # the selection above is known (keeps the layer builder single-purpose).
    layers["ac_mode_configuration"]["pattern"] = {
        "effective": effective,
        "requested": requested_raw or resolved_requested,
        "selected_by": selected_by,
        "applied_to_mode": applied_to_mode,
    }
    breakdown = _task_breakdown(
        effective, steps, assignment, pattern_tasks, mode_tasks,
        ac_plan, judge_plan, execution_plan, route, applied_to_mode,
        protocol_phases)
    return {
        "schema_version": SCHEMA_VERSION,
        "ac_mode": mode,
        "axes": axes,
        "abstraction_levels": [dict(row) for row in ABSTRACTION_LEVELS],
        "layers": layers,
        "mode_profile": mode_profile,
        "repetition": repetition,
        "prompt_understanding": {
            "domain": str(understanding.get("domain") or route.get("domain") or "general"),
            "intent": str(brief.get("intent") or understanding.get("intent")
                          or route.get("intent") or "explanation"),
            "executor": str(brief.get("executor") or understanding.get("executor")
                            or route.get("executor") or "research"),
            "entities": [str(item) for item in (brief.get("entities") or [])[:8]],
            "focus_terms": [str(item) for item in (brief.get("focus_terms") or [])[:12]],
            "source_types": list(understanding.get("source_types")
                                 or route.get("sources") or []),
        },
        "work_kind": workflow_kind,
        "work_kind_confidence": work.get("confidence"),
        "work_kind_evidence": list(work.get("evidence") or []),
        "workflow": {
            "label": workflow_label.get("label") or "",
            "recommended_pattern": recommended,
            "requested_pattern": requested_raw or resolved_requested,
            "effective_pattern": effective,
            "selected_by": selected_by,
            "applied_to_mode": applied_to_mode,
            "steps": steps,
        },
        "task_breakdown": breakdown,
        "assignment": assignment,
        "brain": dict(BRAIN_DEFAULTS),
        "reconciliation_hooks": ["initial", "iteration", "repair"],
        "note": ("Understanding is semantic; workflow selection, task sizing, "
                 "layer mapping, assignment and reconciliation are deterministic "
                 "and reviewable. Layers are recorded separately; an AC mode or "
                 "agent cannot silently replace the operator's choice."),
    }


def reconcile(understanding: Optional[Mapping[str, Any]],
              mapping: Optional[Mapping[str, Any]],
              *,
              phase: str = "iteration",
              findings: Optional[Sequence[Any]] = None,
              repair: bool = False,
              mode: str = "",
              plan: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Check the understanding/workflow mapping against findings for this phase.

    Returns evidence; it never rewrites the run. ``action`` names the next
    deterministic response. A model or agent update is allowed to propose
    content, but drift is recorded rather than silently accepted.
    """
    understanding = _mapping(understanding)
    mapping = _mapping(mapping)
    if not mapping and isinstance(plan, Mapping):
        mapping = _mapping(plan.get("workflow_mapping"))
    brief = _mapping(understanding.get("prompt_brief")
                     or understanding.get("brief"))
    workflow = _mapping(mapping.get("workflow"))
    layers = _mapping(mapping.get("layers"))
    breakdown = _mapping(mapping.get("task_breakdown"))
    rows = list(findings or [])
    blob_parts: List[str] = []
    for row in rows:
        if isinstance(row, Mapping):
            blob_parts.append(json.dumps(dict(row), default=str))
        else:
            blob_parts.append(str(row))
    blob = " ".join(blob_parts).lower()
    checks: List[Dict[str, Any]] = [
        {"name": "brief_present", "ok": bool(brief),
         "detail": "" if brief else "no prompt-brief record"},
        {"name": "intent_present", "ok": bool(brief.get("intent")),
         "detail": str(brief.get("intent") or "")},
        {"name": "subject_terms_present",
         "ok": bool(brief.get("entities") or brief.get("focus_terms")),
         "detail": "%d entities, %d focus terms"
                   % (len(brief.get("entities") or []),
                      len(brief.get("focus_terms") or []))},
        {"name": "workflow_pattern_recorded",
         "ok": bool(workflow.get("effective_pattern")),
         "detail": str(workflow.get("effective_pattern") or "")},
        {"name": "mode_matches_mapping",
         "ok": (not mode or not mapping.get("ac_mode")
                or str(mode) == str(mapping.get("ac_mode"))),
         "detail": "%s vs %s" % (mode, mapping.get("ac_mode") or "")},
        {"name": "abstraction_layers_recorded",
         "ok": bool(layers), "detail": "%d layer(s)" % len(layers)},
        {"name": "task_breakdown_sized",
         "ok": bool(_mapping(breakdown.get("size"))),
         "detail": str(_mapping(breakdown.get("size")).get("basis") or "")},
    ]
    drift: List[str] = []
    if not brief:
        drift.append("missing_prompt_understanding")
    if not workflow.get("effective_pattern"):
        drift.append("missing_workflow_mapping")
    if any(word in blob for word in _DRIFT_WORDS):
        drift.append("evidence_or_subject_drift")
    if phase == "repair" and repair and not rows:
        checks.append({"name": "repair_findings_present", "ok": False,
                       "detail": "repair reconciliation has no findings"})
    else:
        checks.append({"name": "repair_findings_present", "ok": True,
                       "detail": "%d finding(s)" % len(rows)})
    if any(row.get("name") == "mode_matches_mapping" and not row.get("ok")
           for row in checks):
        drift.append("mode_mapping_mismatch")
    aligned = not drift
    if drift:
        action = ("revisit_prompt_understanding_and_route"
                  if "evidence_or_subject_drift" in drift else
                  "refresh_mapping_and_task_plan")
    elif repair:
        action = "repair_in_owning_stage_with_mapping_constraints"
    else:
        action = "continue"
    return {
        "schema_version": SCHEMA_VERSION,
        "phase": str(phase),
        "repair": bool(repair),
        "aligned": aligned,
        "drift": drift,
        "action": action,
        "checks": checks,
        "mode": str(mode or mapping.get("ac_mode") or ""),
        "workflow_pattern": str(workflow.get("effective_pattern") or ""),
        "layers_version": str(layers.get("schema") or ""),
        "size": dict(_mapping(breakdown.get("size"))),
        "brain": {
            "reconciliation": BRAIN_DEFAULTS["iteration_reconciliation"
                                             if not repair else
                                             "repair_reconciliation"],
            "swarm_updates_checked_deterministically": True,
        },
        "findings": len(rows),
        "note": ("Reconciliation is a deterministic check over agent/model "
                 "updates; drift is recorded for the owning stage, never "
                 "silently erased."),
    }


__all__ = ["SCHEMA_VERSION", "ABSTRACTION_LEVELS", "WORKFLOW_FOR_KIND",
           "BRAIN_DEFAULTS", "resolve_axes", "build", "reconcile"]
