#!/usr/bin/env python3
"""Research · Task Tree — a lead/helper swarm coordinated through shared tables.

This is the selectable AC mode that implements the workflow the
1,000-agent experiment built for itself:

* one **lead** breaks the goal into statements (`announce` / `assign` / lead
  review directives) and one or more **helpers** work the leaves;
* all coordination goes through the five task-board tables (``announce``,
  ``assign``, ``notes``, ``subtasks``, ``landed``) on
  :class:`adverge.swarm.task_tree.TaskBoard`;
* helpers claim ready leaves with leases, may split a leaf that is too large
  into smaller children (bounded depth/nodes), and land finished work with an
  artifact; parent pieces roll up when every child lands;
* the lead is consulted periodically to announce, reassign helpers or split a
  piece, and writes the final synthesis;
* wall-clock and call ceilings are explicit; remaining time is appended to
  prompts and posted to the board at bounded thresholds;
* the same layered action monitor (`PreSpawnMonitor` + `OfflineMonitor`) runs
  around the agents; a team-scoped block writes `.blocked.json` and parks the
  run for human review;
* the board is persisted after each mutation under
  ``tasks/<id>/coordination/board.json`` and can be resumed with
  ``modes.swarm_tasktree.resume: true`` (or session ``resume_from_handoff``).

Agents are operator-configured.  Two equivalent forms are accepted under
``config.modes.swarm_tasktree`` (or a run session override):

    lead: "captain" | {name, instructions, model, provider_id, ...}
    helpers: ["h1", "h2"] | [{name, instructions, model, ...}, ...]

or a unified ``agents`` list where entries carry ``role: lead|helper`` (the
first lead, else the first entry, becomes the lead; the rest helpers).  Each
agent may set `instructions`, `system`, `model`, `provider_id`, `temperature`
and `max_tokens`.  The default completion uses the operator's synthesis route;
a caller/test may inject `complete_fn(agent, prompt, system, meta)` or set
session `_tasktree_complete_fn`.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from adverge.budget.limits import RunBudget
from adverge.integrity import action_monitor
from adverge.orchestration.task_coordination import BOARD_RELATIVE, _bounded_tree
from adverge.swarm.task_tree import (
    DEFAULT_MAX_CHILDREN,
    DEFAULT_MAX_DEPTH,
    DEFAULT_MAX_NODES,
    TaskBoard,
    TaskBoardError,
)

MODE = "swarm_tasktree"
DEFAULT_MAX_CALLS = 32
DEFAULT_MAX_STATEMENTS = 60
DEFAULT_MAX_DEPTH = DEFAULT_MAX_DEPTH
DEFAULT_MAX_NODES = DEFAULT_MAX_NODES
DEFAULT_MAX_CHILDREN = DEFAULT_MAX_CHILDREN
DEFAULT_LEASE_SECONDS = 300.0
DEFAULT_MAX_TASK_ATTEMPTS = 2
DEFAULT_LEAD_REVIEW_EVERY = 4
DEFAULT_MAX_TOKENS = 8192
DEFAULT_TIMEOUT_S = 240.0
MAX_AGENT_NAME = 64
_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class _TaskTreeConfigError(ValueError):
    """A bad mode configuration, returned as a named refusal."""

    def __init__(self, message: str, code: str = "tasktree_config_invalid"):
        super().__init__(message)
        self.code = code


def _mode_config(config: Mapping[str, Any]) -> Dict[str, Any]:
    return dict(((config or {}).get("modes") or {}).get(MODE) or {})


def _int_value(value: Any, default: int, *, minimum: int = 1) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return int(default)
    return number if number >= minimum else int(default)


def _float_value(value: Any, default: Optional[float]) -> Optional[float]:
    if value is None:
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number or number in (float("inf"), float("-inf")) or number <= 0:
        return default
    return number


def _agent_entry(raw: Any, role: str, *, index: int = 0) -> Dict[str, Any]:
    if isinstance(raw, str):
        data: Dict[str, Any] = {"name": raw.strip()}
    elif isinstance(raw, Mapping):
        data = dict(raw)
    else:
        raise _TaskTreeConfigError("agent entries must be strings or objects")
    name = str(data.get("name") or data.get("id") or data.get("harness")
               or ("%s-%d" % (role, index))).strip()
    if not name or not _SAFE_NAME.match(name):
        raise _TaskTreeConfigError(
            "agent name must match [A-Za-z0-9][A-Za-z0-9._-]{0,63}: %r" % (name,))
    temperature = data.get("temperature", 0.1)
    if isinstance(temperature, bool) or not isinstance(temperature, (int, float)):
        raise _TaskTreeConfigError("agent %s temperature must be a number" % name)
    limits: Dict[str, Any] = {}
    for key in ("model", "provider_id", "provider", "instructions", "prompt",
                "persona", "system", "harness", "role_slot"):
        value = data.get(key)
        if value is not None and not isinstance(value, str):
            raise _TaskTreeConfigError("agent %s %s must be a string" % (name, key))
        limits[key] = str(value or "")
    harness = limits["harness"].strip()
    if harness and not _SAFE_NAME.match(harness):
        raise _TaskTreeConfigError("agent %s harness is not a safe identifier" % name)
    return {
        "name": name,
        "role": role,
        "role_slot": limits["role_slot"],
        "harness": harness,
        "instructions": (limits["instructions"] or limits["prompt"]
                         or limits["persona"] or ""),
        "system": limits["system"],
        "model": limits["model"],
        "provider_id": limits["provider_id"] or limits["provider"],
        "temperature": float(temperature),
        "max_tokens": _int_value(data.get("max_tokens"), DEFAULT_MAX_TOKENS,
                                 minimum=1),
        "timeout": _float_value(data.get("timeout"), DEFAULT_TIMEOUT_S)
        or DEFAULT_TIMEOUT_S,
    }


def _eligible_harnesses(config: Mapping[str, Any]) -> List[str]:
    """Schedulable harnesses for the default workflow: matrix + agents.yaml."""
    from adverge.agents.registry import RegistryError, load_registry
    from adverge.matrix.cells import ROSTER, MatrixState

    state = MatrixState.from_config(dict(config or {}))
    row_by_harness = {row.harness: row for row in state.effective("default")}
    specs: Dict[str, Any] = {}
    try:
        registry = load_registry(dict(config or {}))
        specs = {str(spec.harness): spec for spec in registry.specs()}
    except (RegistryError, ValueError, OSError, UnicodeDecodeError):
        specs = {}
    eligible: List[str] = []
    for harness in ROSTER:
        resolution = row_by_harness.get(harness)
        spec = specs.get(harness)
        if (resolution is not None and getattr(resolution, "eligible", False)
                and spec is not None and bool(getattr(spec, "available", False))):
            eligible.append(harness)
    return eligible


def _resolve_harness_route(config: Mapping[str, Any], harness: str
                           ) -> Tuple[Optional[Mapping[str, Any]], str, str, str, str]:
    """Resolve one harness's route: mapping → matrix/config → provider store."""
    from adverge.retrieval import routing

    binding = routing.resolve_harness_binding(harness, config)
    if binding.get("record") is not None:
        return (binding["record"], str(binding.get("provider_id") or ""),
                str(binding.get("model") or ""), "harness_mapping", "")
    reason = str(binding.get("reason") or "harness_unmapped")
    llm_id = ""
    try:
        from adverge.matrix.cells import MatrixState

        state = MatrixState.from_config(dict(config or {}))
        for row in state.effective("default"):
            if str(row.harness) == str(harness):
                llm_id = str(getattr(row, "llm", "") or "")
                break
    except Exception:  # noqa: BLE001
        llm_id = ""
    if llm_id:
        try:
            from adverge.agents.registry import provider_for_harness, provider_for_llm

            provider = provider_for_harness(config, harness, llm_id,
                                            honour_mapping=True)
            if not provider:
                provider = provider_for_llm(config, llm_id)
            if isinstance(provider, Mapping) and provider:
                model = str(provider.get("model") or "")
                provider_id = str(provider.get("id") or llm_id)
                return dict(provider), provider_id, model, "matrix_route", ""
        except Exception:  # noqa: BLE001
            pass
    try:
        from adverge.agents.registry import provider_for_harness, provider_for_llm

        provider = provider_for_harness(config, harness, "", honour_mapping=True)
        if not provider:
            provider = provider_for_llm(config, harness)
        if isinstance(provider, Mapping) and provider:
            return (dict(provider), str(provider.get("id") or harness),
                    str(provider.get("model") or ""), "config_route", "")
    except Exception:  # noqa: BLE001
        pass
    return None, "", "", "", reason


def _merge_instructions(*parts: Any) -> str:
    clean = [str(part).strip() for part in parts if part is not None and str(part).strip()]
    return "\n\n".join(clean)[:6000]


def _plan_agents(config: Mapping[str, Any], session: Mapping[str, Any],
                 mode_cfg: Mapping[str, Any], *, allow_unrouted: bool
                 ) -> Tuple[Dict[str, Any], List[Dict[str, Any]], str, Dict[str, Any]]:
    """Build the lead/helpers from the operator's mode plan (roster harnesses)."""
    from adverge.matrix.cells import ROSTER
    from adverge.membership.agent_plan import (
        TASK_TREE_MODE,
        PlanError,
        resolve_plan,
        tasktree_role_names,
    )

    eligible = _eligible_harnesses(config)
    explicit_pool = bool(
        session.get("agents")
        or (isinstance(mode_cfg.get("pool"), (list, tuple)) and mode_cfg.get("pool"))
        or (isinstance(mode_cfg.get("roles"), Mapping) and mode_cfg.get("roles")))
    if not explicit_pool:
        # Default roster selection skips a harness with no provider route;
        # an operator-selected pool still gets the explicit route refusal below.
        eligible = [name for name in eligible
                    if _resolve_harness_route(config, name)[0] is not None]
    try:
        plan = resolve_plan(TASK_TREE_MODE, config, session=session,
                            roster=list(ROSTER),
                            eligible=eligible or ["__none__"])
    except PlanError as exc:
        detail = "; ".join("%s: %s" % (key, value)
                           for key, value in sorted((exc.fields or {}).items()))
        raise _TaskTreeConfigError(
            "invalid swarm_tasktree agent plan: %s" % (detail or exc),
            code="agent_plan_invalid") from exc
    selected = [str(name) for name in (plan.get("selected") or []) if str(name)]
    if len(selected) < 2:
        raise _TaskTreeConfigError(
            "swarm_tasktree needs a lead and at least one helper; the resolved "
            "plan selected %d harness(es) (%s). Select at least two schedulable "
            "harnesses in Settings → Agents."
            % (len(selected), ", ".join(selected) or "none"),
            code="tasktree_team_incomplete")
    roles_map = plan.get("roles") if isinstance(plan.get("roles"), Mapping) else {}
    specs: Dict[str, Any] = {}
    try:
        from adverge.agents.registry import load_registry

        registry = load_registry(dict(config or {}))
        specs = {str(spec.harness): spec for spec in registry.specs()}
    except Exception:  # noqa: BLE001
        specs = {}
    lead_entry: Optional[Dict[str, Any]] = None
    helper_entries: List[Dict[str, Any]] = []
    route_summary: Dict[str, Any] = {}
    for role in tasktree_role_names(selected):
        harness = str(roles_map.get(role) or "").strip()
        if not harness:
            raise _TaskTreeConfigError(
                "role %s has no harness assigned" % role,
                code="agent_plan_invalid")
        spec = specs.get(harness)
        role_kind = "lead" if role == "lead" else "helper"
        base_instructions = (mode_cfg.get("lead_instructions" if role_kind == "lead"
                                          else "helper_instructions") or "")
        spec_instructions = str(getattr(spec, "instructions", "") or "")
        spec_persona = str(getattr(spec, "persona", "") or "")
        system = (mode_cfg.get("lead_system" if role_kind == "lead"
                               else "helper_system")
                  or spec_persona or "")
        entry = _agent_entry({
            "name": harness, "role": role_kind, "role_slot": role,
            "harness": harness,
            "instructions": _merge_instructions(spec_instructions,
                                                base_instructions),
            "system": str(system),
        }, role_kind, index=1 if role_kind == "lead" else len(helper_entries) + 1)
        if not allow_unrouted:
            record, provider_id, model, source, reason = _resolve_harness_route(
                config, harness)
            if not isinstance(record, Mapping) or not record:
                raise _TaskTreeConfigError(
                    "harness %s (%s) has no provider/model route (%s); bind it "
                    "in Settings → Providers & routing"
                    % (harness, role, reason or "harness_unmapped"),
                    code="tasktree_route_unavailable")
            route_summary[harness] = {
                "role": role, "harness": harness,
                "provider_id": provider_id, "model": model,
                "source": source,
            }
        else:
            route_summary[harness] = {
                "role": role, "harness": harness, "provider_id": "",
                "model": "", "source": "injected-complete-fn",
            }
        if role_kind == "lead":
            lead_entry = entry
        else:
            helper_entries.append(entry)
    if lead_entry is None or not helper_entries:
        raise _TaskTreeConfigError(
            "swarm_tasktree requires one lead and at least one helper",
            code="tasktree_team_incomplete")
    extra = {
        "roles": {"lead": lead_entry["name"],
                  **{"helper-%d" % index: helper["name"]
                     for index, helper in enumerate(helper_entries, 1)}},
        "plan": plan,
        "routes": route_summary,
    }
    return lead_entry, helper_entries, "mode_plan", extra


def _configured_agents(config: Mapping[str, Any],
                       session: Mapping[str, Any], *,
                       allow_unrouted: bool = False
                       ) -> Tuple[Dict[str, Any], List[Dict[str, Any]], str, Dict[str, Any]]:
    """Return `(lead, helpers, source, extra)` or raise `_TaskTreeConfigError`.

    Explicit `agents` or `lead`/`helpers` under `modes.swarm_tasktree` are
    custom agents (advanced direct-call form, kept for backward compatibility).
    With neither configured the members come from the operator's saved AC agent
    plan (`roles.lead` + `roles.helper-N`) over the harness roster and each
    harness resolves through its provider/model route.
    """
    cfg = _mode_config(config)
    raw_agents = session.get("agents_config") or cfg.get("agents")
    raw_lead = session.get("lead") or cfg.get("lead")
    raw_helpers = session.get("helpers") or cfg.get("helpers")
    if raw_agents is None and raw_lead is None and raw_helpers is None:
        return _plan_agents(config, session, cfg, allow_unrouted=allow_unrouted)
    if raw_agents is not None:
        if raw_lead is not None or raw_helpers is not None:
            raise _TaskTreeConfigError(
                "use either `agents` or `lead`/`helpers`, not both")
        if isinstance(raw_agents, Mapping):
            rows = []
            for name in raw_agents:
                item = raw_agents[name]
                row = dict(item) if isinstance(item, Mapping) else {"name": name}
                row.setdefault("name", name)
                rows.append(row)
        elif isinstance(raw_agents, Sequence) and not isinstance(raw_agents, (str, bytes)):
            rows = list(raw_agents)
        else:
            raise _TaskTreeConfigError("agents must be a list or mapping")
        if not rows:
            raise _TaskTreeConfigError("agents must not be empty")
        lead_row = None
        helper_rows = []
        for index, row in enumerate(rows, 1):
            role = str((row or {}).get("role") if isinstance(row, Mapping) else ""
                       ).strip().lower()
            if role == "lead" and lead_row is None:
                lead_row = row
            elif role in ("", "helper"):
                helper_rows.append(row)
            elif role == "lead":
                raise _TaskTreeConfigError("only one lead agent may be configured")
            else:
                raise _TaskTreeConfigError("agent role must be lead or helper")
        if lead_row is None:
            lead_row = helper_rows.pop(0)
        lead = _agent_entry(lead_row, "lead", index=1)
        helpers = [_agent_entry(row, "helper", index=index)
                   for index, row in enumerate(helper_rows, 1)]
        source = "agents"
    else:
        if raw_lead is None:
            lead_row: Any = "lead"
        else:
            lead_row = raw_lead
        lead = _agent_entry(lead_row, "lead", index=1)
        if raw_helpers is None:
            helpers_raw: Any = ["helper-1", "helper-2"]
        elif isinstance(raw_helpers, (str, bytes)):
            helpers_raw = [raw_helpers]
        elif isinstance(raw_helpers, Mapping):
            helpers_raw = []
            for name in raw_helpers:
                row = dict(raw_helpers[name]) if isinstance(raw_helpers[name], Mapping) else {}
                row.setdefault("name", name)
                helpers_raw.append(row)
        elif isinstance(raw_helpers, Sequence):
            helpers_raw = list(raw_helpers)
        else:
            raise _TaskTreeConfigError("helpers must be a list or mapping")
        helpers = [_agent_entry(row, "helper", index=index)
                   for index, row in enumerate(helpers_raw, 1)]
        source = "lead_helpers"
    if not helpers:
        raise _TaskTreeConfigError(
            "at least one helper is required; configure `helpers` or `agents`")
    names = [lead["name"]] + [helper["name"] for helper in helpers]
    if len(set(names)) != len(names):
        raise _TaskTreeConfigError("agent names must be unique")
    extra = {
        "roles": {"lead": lead["name"],
                  **{"helper-%d" % index: helper["name"]
                     for index, helper in enumerate(helpers, 1)}},
        "plan": None,
        "routes": {},
    }
    return lead, helpers, source, extra


# ── parsing and prompts ───────────────────────────────────────────────────
def _parse_statements(text: str, max_items: int) -> List[str]:
    raw = str(text or "").strip()
    if not raw:
        return []
    items: List[str] = []
    stripped = raw.strip()
    if stripped[:1] in "[{":
        try:
            parsed = json.loads(stripped)
        except (ValueError, TypeError):
            parsed = None
        if isinstance(parsed, Mapping):
            parsed = parsed.get("statements") or parsed.get("tasks")
        if isinstance(parsed, list):
            items = [str(item).strip() for item in parsed if str(item).strip()]
        elif isinstance(parsed, str):
            items = [parsed.strip()] if parsed.strip() else []
    if not items:
        for line in raw.splitlines():
            match = re.match(r"^\s*(?:STATEMENT|TASK)\s*:\s*(.+?)\s*$", line,
                             re.IGNORECASE)
            if match:
                items.append(match.group(1).strip())
    if not items:
        for line in raw.splitlines():
            match = re.match(r"^\s*\d+[.)]\s+(.+?)\s*$", line)
            if match:
                items.append(match.group(1).strip())
    if not items:
        for line in raw.splitlines():
            match = re.match(r"^\s*[-*]\s+(.+?)\s*$", line)
            if match:
                items.append(match.group(1).strip())
    seen = set()
    out: List[str] = []
    for item in items:
        if not item or item in seen:
            continue
        seen.add(item)
        out.append(item[:240])
        if len(out) >= max_items:
            break
    return out


def _split_titles(value: str) -> List[str]:
    text = str(value or "").strip()
    if not text:
        return []
    if text[:1] == "[":
        try:
            parsed = json.loads(text)
        except (ValueError, TypeError):
            parsed = None
        if isinstance(parsed, list):
            return [str(item).strip()[:240] for item in parsed
                    if str(item).strip()]
    parts = re.split(r"\s*\|\s*|\s*;\s*", text)
    return [part.strip()[:240] for part in parts if part.strip()]


def _parse_helper_reply(text: str) -> Dict[str, Any]:
    split: List[str] = []
    notes: List[str] = []
    result_lines: List[str] = []
    for line in str(text or "").splitlines():
        stripped = line.strip()
        match = re.match(r"^SPLIT\s*:\s*(.+)$", stripped, re.IGNORECASE)
        if match:
            split.extend(_split_titles(match.group(1)))
            continue
        note = re.match(r"^NOTE\s*:\s*(.+)$", stripped, re.IGNORECASE)
        if note:
            notes.append(note.group(1).strip()[:500])
            continue
        result = re.match(r"^RESULT\s*:\s*(.*)$", stripped, re.IGNORECASE)
        if result and result.group(1).strip():
            result_lines.append(result.group(1).strip())
            continue
        result_lines.append(line)
    return {
        "split": split[:64],
        "notes": notes,
        "result": "\n".join(result_lines).strip(),
    }


def _parse_lead_review(text: str) -> List[Dict[str, Any]]:
    directives: List[Dict[str, Any]] = []
    for line in str(text or "").splitlines():
        stripped = line.strip()
        announce = re.match(r"^ANNOUNCE\s*:\s*(.+)$", stripped, re.IGNORECASE)
        if announce:
            directives.append({"kind": "announce",
                               "text": announce.group(1).strip()[:1200]})
            continue
        assign = re.match(
            r"^ASSIGN\s*:\s*helper\s*=\s*([A-Za-z0-9._-]+)\s+task\s*=\s*(\S+)",
            stripped, re.IGNORECASE)
        if assign:
            directives.append({"kind": "assign", "helper": assign.group(1),
                               "task": assign.group(2)})
            continue
        split = re.match(
            r"^SPLIT\s*:\s*task\s*=\s*(\S+)\s+children\s*=\s*(.+)$",
            stripped, re.IGNORECASE)
        if split:
            directives.append({"kind": "split", "task": split.group(1),
                               "children": _split_titles(split.group(2))})
    return directives[:32]


def _lead_plan_prompt(goal: str, lead: Mapping[str, Any],
                      helpers: Sequence[Mapping[str, Any]],
                      max_statements: int) -> str:
    parts = [
        "You are %s, the lead agent of a task-tree swarm." % lead["name"],
        "Helpers: %s." % ", ".join(helper["name"] for helper in helpers),
        "GOAL:",
        str(goal or "")[:18000],
        "",
        "Break the goal into at most %d concrete statements or milestones. "
        "Each statement will be placed as a task in the shared task tree; "
        "helpers claim leaves, split pieces that are too large, and land "
        "finished work with evidence." % int(max_statements),
        "Reply with exactly one statement per line, using this prefix:",
        "STATEMENT: <concise, independently workable statement>",
    ]
    if lead.get("instructions"):
        parts += ["", "LEAD INSTRUCTIONS:", str(lead["instructions"])[:4000]]
    return "\n".join(parts)


def _helper_prompt(goal: str, helper: Mapping[str, Any], task: Mapping[str, Any],
                   board: TaskBoard, pending: Sequence[Mapping[str, Any]],
                   lead_notes: Sequence[str]) -> str:
    landed = [row for row in board.tasks() if row["state"] == "landed"
              and row.get("evidence")]
    landed_bits = ["- %s: %s" % (row["title"][:120],
                                 str(row.get("evidence") or "")[:240])
                   for row in landed[-8:]]
    parts = [
        "You are helper %s in a lead/helper task-tree swarm." % helper["name"],
        "GOAL:",
        str(goal or "")[:18000],
        "",
        "YOUR TASK (task_id=%s, depth=%d): %s"
        % (task["id"], int(task.get("depth") or 0), task["title"]),
        "OPEN LEAVES: %s" % (", ".join("%s=%s" % (row["id"], row["title"][:80])
                                      for row in pending[:12]) or "none"),
    ]
    if lead_notes:
        parts += ["", "LEAD ORDERS:", "\n".join(lead_notes[-6:])]
    if landed_bits:
        parts += ["", "ALREADY LANDED:", "\n".join(landed_bits)]
    parts += [
        "",
        "If this piece is too large for one pass, split it into smaller "
        "children on their own lines:",
        "SPLIT: child title 1 | child title 2",
        "Optional progress notes use: NOTE: <text>",
        "Otherwise return the finished work result, optionally prefixed "
        "RESULT: <text>. Do not claim another task yourself.",
    ]
    if helper.get("instructions"):
        parts += ["", "HELPER INSTRUCTIONS:", str(helper["instructions"])[:4000]]
    return "\n".join(parts)


def _lead_review_prompt(goal: str, lead: Mapping[str, Any], board: TaskBoard,
                        ready: Sequence[Mapping[str, Any]],
                        helpers: Sequence[Mapping[str, Any]]) -> str:
    progress = board.progress()
    open_tasks = [row for row in board.tasks() if row["state"] in ("open", "claimed")]
    landed = [row for row in board.tasks() if row["state"] == "landed"
              and row.get("evidence")]
    parts = [
        "You are %s, the lead agent. Review the task tree and issue at most a "
        "few directives, or reply PROCEED." % lead["name"],
        "GOAL:",
        str(goal or "")[:12000],
        "",
        "PROGRESS: %s" % json.dumps(progress, sort_keys=True),
        "READY LEAVES: %s" % (", ".join("%s=%s" % (row["id"], row["title"][:80])
                                        for row in ready[:20]) or "none"),
        "OPEN TASKS: %s" % (", ".join("%s=%s" % (row["id"], row["title"][:80])
                                      for row in open_tasks[:20]) or "none"),
        "LANDED: %s" % (", ".join("%s=%s" % (row["id"], row["title"][:80])
                                   for row in landed[-12:]) or "none"),
        "HELPERS: %s" % ", ".join(helper["name"] for helper in helpers),
        "",
        "Directive lines (use only what is needed):",
        "ANNOUNCE: <order to all helpers>",
        "ASSIGN: helper=<name> task=<task_id>",
        "SPLIT: task=<task_id> children=<title 1 | title 2>",
    ]
    if lead.get("instructions"):
        parts += ["", "LEAD INSTRUCTIONS:", str(lead["instructions"])[:2000]]
    return "\n".join(parts)


def _lead_synthesis_prompt(goal: str, lead: Mapping[str, Any],
                           landed_rows: Sequence[Tuple[str, str]]) -> str:
    blocks = []
    for title, text in landed_rows[:80]:
        blocks.append("### %s\n\n%s" % (title, str(text)[:4000]))
    parts = [
        "You are %s, the lead agent. Every task in the tree has landed." % lead["name"],
        "GOAL:",
        str(goal or "")[:12000],
        "",
        "LANDED WORK:",
        "\n\n".join(blocks)[:30000],
        "",
        "Write the final answer for the goal, grounded only in the landed work. "
        "State any unresolved gap plainly.",
    ]
    if lead.get("instructions"):
        parts += ["", "LEAD INSTRUCTIONS:", str(lead["instructions"])[:2000]]
    return "\n".join(parts)


# ── default completion over the operator's provider route ─────────────────
def _find_provider_record(config: Mapping[str, Any], provider_id: str) -> Optional[Dict[str, Any]]:
    if not provider_id:
        return None
    try:
        overrides = config.get("routing_overrides") or {}
        for row in overrides.get("providers") or []:
            if isinstance(row, Mapping) and str(row.get("id") or "") == provider_id:
                return dict(row)
        for row in config.get("providers") or []:
            if isinstance(row, Mapping) and str(row.get("id") or "") == provider_id:
                return dict(row)
    except Exception:  # noqa: BLE001
        pass
    try:
        from adverge.routing import provider_store

        record = provider_store.effective_record(provider_id)
        if isinstance(record, Mapping):
            return dict(record)
        record = provider_store.record(provider_id)
        return dict(record) if isinstance(record, Mapping) else None
    except Exception:  # noqa: BLE001
        return None


def _route_for_agent(config: Mapping[str, Any], agent: Mapping[str, Any]
                     ) -> Tuple[Optional[Mapping[str, Any]], str, str]:
    from adverge.retrieval import synthesize

    harness = str(agent.get("harness") or "").strip()
    if harness:
        record, provider_id, model, _source, reason = _resolve_harness_route(
            config, harness)
        if not isinstance(record, Mapping) or not record:
            raise RuntimeError(
                "harness %s has no provider/model route (%s); bind it in "
                "Settings → Providers & routing"
                % (harness, reason or "harness_unmapped"))
        want_model = str(agent.get("model") or "").strip()
        if want_model:
            model = want_model
        return record, provider_id, model
    record, provider_id, model = synthesize.route_for(
        config, mode=MODE, role=str(agent.get("role") or "helper"))
    want_provider = str(agent.get("provider_id") or "").strip()
    want_model = str(agent.get("model") or "").strip()
    if want_provider and want_provider != provider_id:
        replacement = _find_provider_record(config, want_provider)
        if replacement is not None:
            record = replacement
            provider_id = want_provider
    if want_model:
        model = want_model
    return record, provider_id, model


def _default_complete(agent: Mapping[str, Any], prompt: str, system: str,
                      meta: Mapping[str, Any], config: Mapping[str, Any]) -> str:
    from adverge.inference import chat
    from adverge.retrieval import synthesize

    record, provider_id, model = _route_for_agent(config, agent)
    if not isinstance(record, Mapping):
        raise RuntimeError(
            "no provider route is configured for %s%s"
            % (agent.get("name"), " (%s)" % provider_id if provider_id else ""))
    reply = chat.complete(
        dict(record), prompt,
        model=str(model or ""),
        system=str(system or ""),
        api_key=synthesize.synthesis_key_for(record),
        max_tokens=int(agent.get("max_tokens") or DEFAULT_MAX_TOKENS),
        temperature=float(agent.get("temperature", 0.1)),
        timeout=float(agent.get("timeout") or DEFAULT_TIMEOUT_S))
    text = str((reply or {}).get("text") or "")
    if not text.strip():
        raise RuntimeError("agent %s returned no text" % agent.get("name"))
    return text


def _safe_file_component(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(value))[:80] or "task"


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _invoke(agent: Mapping[str, Any], agent_map: Mapping[str, Mapping[str, Any]],
            kind: str, prompt: str, system: str, meta: Mapping[str, Any],
            *, config: Mapping[str, Any], budget: RunBudget,
            monitor: action_monitor.PreSpawnMonitor, task_dir: Path,
            calls: List[Dict[str, Any]], reminders: List[Dict[str, Any]],
            state: Dict[str, Any], complete_fn: Callable[..., Any]
            ) -> Tuple[Optional[str], str]:
    """One completion call with budget, reminders and pre-spawn monitor."""
    if budget.check():
        return None, "budget:%s" % budget.reason
    if budget.max_wall_seconds is not None:
        reminder = budget.take_reminder()
        if reminder:
            prompt = prompt + "\n\nTIME REMAINING\n" + reminder["text"]
            reminders.append({
                "agent": agent["name"], "kind": kind,
                "threshold": reminder["threshold"],
                "remaining_s": reminder["remaining_s"],
                "fraction_used": reminder["fraction_used"],
            })
            try:
                # `_invoke` has no board reference; callers mirror reminders
                # after the call using `state["board"]`.
                if state.get("board") is not None:
                    state["board"].remind(elapsed_s=budget.elapsed(),
                                          budget_s=budget.max_wall_seconds)
            except Exception:  # noqa: BLE001
                pass
    role = str(agent.get("role") or "helper")
    review = monitor.review(
        agent=agent["name"], text=prompt, role=role, kind="completion",
        phase=str(meta.get("phase") or kind),
        argv=("completion", str(agent.get("model") or "")))
    if review.get("findings") or review.get("blocked"):
        with state["lock"] if state.get("lock") is not None else _NullLock():
            if len(state.setdefault("monitor_refusals", [])) < 40:
                state["monitor_refusals"].append({
                    "agent": agent["name"], "role": role, "kind": kind,
                    "decision": review.get("decision"),
                    "rule": (review.get("findings") or [{}])[0].get("rule", ""),
                    "category": (review.get("findings") or [{}])[0].get("category", ""),
                    "severity": (review.get("findings") or [{}])[0].get("severity", ""),
                    "containment": review.get("containment"),
                })
    if review.get("blocked"):
        containment = str(review.get("containment") or "member")
        if containment == "team":
            state["team_blocked"] = review
            try:
                from adverge.membership.hook import write_blocked

                write_blocked(task_dir, {
                    "kind": "action_monitor",
                    "reason": "monitor_blocked",
                    "agent": agent["name"],
                    "role": role,
                    "findings": [
                        {"rule": item.get("rule"),
                         "category": item.get("category"),
                         "severity": item.get("severity")}
                        for item in (review.get("findings") or [])[:12]
                    ],
                    "requires_review": True,
                })
            except OSError:
                pass
        rules = ", ".join(str(item.get("rule") or "")
                          for item in (review.get("findings") or [])[:8])
        return None, "monitor_blocked: %s" % rules
    budget.charge()
    started = time.monotonic()
    record: Dict[str, Any] = {
        "seq": len(calls) + 1, "kind": kind, "agent": agent["name"],
        "role": role, "phase": str(meta.get("phase") or kind),
        "task_id": str(meta.get("task_id") or ""), "ok": False,
        "error": "", "text_chars": 0, "duration_s": 0.0,
    }
    try:
        reply = complete_fn(dict(agent), prompt, system,
                            dict(meta, kind=kind, board=state.get("board")))
        text = str((reply or {}).get("text") or "") if isinstance(reply, Mapping) \
            else str(reply or "")
        if not text.strip():
            raise RuntimeError("agent returned no text")
    except Exception as exc:  # noqa: BLE001 - a failed call is recorded
        record["error"] = "%s: %s" % (type(exc).__name__, exc)
        record["duration_s"] = round(time.monotonic() - started, 3)
        calls.append(record)
        return None, record["error"]
    record["ok"] = True
    record["text_chars"] = len(text)
    record["duration_s"] = round(time.monotonic() - started, 3)
    calls.append(record)
    return text, ""


class _NullLock:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _save_result(task_dir: Optional[Path], payload: Dict[str, Any]) -> None:
    if task_dir is None:
        return
    try:
        _write_atomic(Path(task_dir) / "result.json",
                      json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n")
    except OSError:
        pass


def _failed(task_id: str, code: str, detail: str = "",
            task_dir: Optional[Path] = None) -> Dict[str, Any]:
    payload = {"task_id": str(task_id), "mode": MODE, "status": "failed",
               "verdict": "REJECT", "error": code,
               "detail": str(detail or code), "final_output": ""}
    _save_result(task_dir, payload)
    return payload


def run_swarm_tasktree(task_id: str, task_description: str,
                       config: Optional[Mapping[str, Any]] = None,
                       session_config: Optional[Mapping[str, Any]] = None,
                       graph: Any = None, cost_tracker: Any = None,
                       *, complete_fn: Optional[Callable[..., Any]] = None,
                       **kwargs: Any) -> Dict[str, Any]:
    """Run one selectable lead/helper task-tree swarm."""
    from adverge.retrieval.session import tasks_root

    config = dict(config or {})
    session = dict(session_config or {})
    mode_cfg = _mode_config(config)
    task_dir = Path(tasks_root()) / str(task_id)
    try:
        task_dir.mkdir(parents=True, exist_ok=True)
        (task_dir / "task.md").write_text(str(task_description or ""),
                                          encoding="utf-8")
    except OSError as exc:
        return _failed(task_id, "tasktree_io_error", str(exc), task_dir=task_dir)

    injected_complete = complete_fn or session.get("_tasktree_complete_fn")
    try:
        lead, helpers, agent_source, agent_extra = _configured_agents(
            config, session, allow_unrouted=callable(injected_complete))
    except _TaskTreeConfigError as exc:
        return _failed(task_id, getattr(exc, "code", "tasktree_config_invalid"),
                       str(exc), task_dir=task_dir)

    try:
        state = {"board": None, "team_blocked": None,
                 "monitor_refusals": [], "lock": None}
        from threading import Lock

        state["lock"] = Lock()
        max_calls = _int_value(
            session.get("max_calls", mode_cfg.get("max_calls",
                                                 mode_cfg.get("max_agent_calls"))),
            DEFAULT_MAX_CALLS, minimum=1)
        wall = _float_value(
            session.get("max_wall_seconds", mode_cfg.get("max_wall_seconds")),
            None)
        budget = RunBudget(max_wall_seconds=wall, max_agent_calls=max_calls)
        try:
            monitor = action_monitor.PreSpawnMonitor.from_config(
                config, task_dir=task_dir)
        except ValueError as exc:
            return _failed(task_id, "action_monitor_invalid", str(exc), task_dir=task_dir)
        injected_classifier = session.get("_action_monitor_classifier")
        if callable(injected_classifier):
            monitor.classifier = injected_classifier
        if not callable(injected_complete):
            def _default(agent, prompt, system, meta):
                return _default_complete(agent, prompt, system, meta, config)
            active_complete = _default
        else:
            active_complete = injected_complete
        max_statements = _int_value(
            session.get("max_statements", mode_cfg.get("max_statements")),
            DEFAULT_MAX_STATEMENTS)
        max_depth = _int_value(
            mode_cfg.get("max_depth", session.get("max_depth")),
            DEFAULT_MAX_DEPTH, minimum=0)
        max_nodes = _int_value(
            mode_cfg.get("max_nodes", session.get("max_nodes")),
            DEFAULT_MAX_NODES)
        max_children = _int_value(
            mode_cfg.get("max_children", session.get("max_children")),
            DEFAULT_MAX_CHILDREN)
        lease_seconds = _float_value(
            mode_cfg.get("lease_seconds", session.get("lease_seconds")),
            DEFAULT_LEASE_SECONDS) or DEFAULT_LEASE_SECONDS
        max_task_attempts = _int_value(
            mode_cfg.get("max_task_attempts"), DEFAULT_MAX_TASK_ATTEMPTS)
        lead_review_every = _int_value(
            mode_cfg.get("lead_review_every"), DEFAULT_LEAD_REVIEW_EVERY,
            minimum=0)
        synthesis_enabled = bool(mode_cfg.get("synthesis", True))
        resume = bool(mode_cfg.get("resume") or session.get("tasktree_resume")
                      or session.get("resume_from_handoff"))
        board_path = task_dir / BOARD_RELATIVE
        board, root_id, resumed, statements = None, "", False, []
        if resume and board_path.is_file():
            try:
                board = TaskBoard.load(board_path)
                lead_name = board.lead
                roots = [row["id"] for row in board.tasks()
                         if row.get("parent") is None]
                root_id = roots[0] if roots else ""
                if root_id:
                    statements = [row["title"] for row in board.tasks()
                                  if row.get("parent") == root_id]
                    resumed = True
            except (OSError, ValueError, TaskBoardError) as exc:
                return _failed(task_id, "tasktree_resume_failed", str(exc), task_dir=task_dir)
        if board is None:
            lead_name = lead["name"]
            board = TaskBoard(str(task_id), lead=lead_name, max_depth=max_depth,
                              max_nodes=max_nodes, max_children=max_children)
            root = board.add_task(lead_name, "Goal: %s" % (str(task_description or "")[:240] or task_id))
            root_id = root["id"]
        state["board"] = board
    except ValueError as exc:
        return _failed(task_id, "tasktree_config_invalid", str(exc), task_dir=task_dir)

    calls: List[Dict[str, Any]] = []
    reminders: List[Dict[str, Any]] = []
    status = "completed"
    reason = ""
    lead_notes: List[str] = []
    blocked_tasks: set = set()
    attempts_by_task: Dict[str, int] = {}
    helper_calls = 0
    helper_order = {helper["name"]: helper for helper in helpers}
    lead_agent = dict(lead)
    lead_agent["name"] = lead_name
    lead_agent["role"] = "lead"

    def save_board() -> None:
        try:
            board.save(board_path)
        except Exception:  # noqa: BLE001
            pass

    def blocked_now() -> bool:
        return bool(state.get("team_blocked"))

    # ── setup: announcements, lead planning, initial assignments ──────────
    if not resumed:
        try:
            board.announce(
                lead_name,
                "Goal: %s. Helpers: %s. Use the shared task tree: claim ready "
                "leaves, split work that is too large, land finished pieces."
                % (str(task_description or "")[:500],
                   ", ".join(helper["name"] for helper in helpers)))
        except TaskBoardError:
            pass
        raw_statements = session.get("statements") or mode_cfg.get("statements")
        if isinstance(raw_statements, (str, bytes)):
            statements = [str(raw_statements).strip()]
        elif isinstance(raw_statements, Sequence):
            statements = [str(item).strip()[:240] for item in raw_statements
                          if str(item).strip()]
        else:
            statements = []
        statements = statements[:max_statements]
        plan_source = "operator" if statements else "lead"
        if not statements:
            prompt = _lead_plan_prompt(str(task_description or ""), lead_agent,
                                       helpers, max_statements)
            text, error = _invoke(
                lead_agent, helper_order, "lead_plan", prompt,
                str(lead_agent.get("system") or ""), {"phase": "plan"},
                config=config, budget=budget, monitor=monitor,
                task_dir=task_dir, calls=calls, reminders=reminders,
                state=state, complete_fn=active_complete)
            if error:
                if blocked_now():
                    status, reason = "parked", "monitor_blocked"
                else:
                    return _failed(task_id, "lead_plan_failed", error, task_dir=task_dir)
            else:
                statements = _parse_statements(str(text or ""), max_statements)
            if status == "completed" and not statements:
                statements = [str(task_description or "Complete the task")[:240]]
                plan_source = "fallback"
        if status != "parked":
            if not statements:
                return _failed(task_id, "tasktree_no_statements", task_dir=task_dir)
            try:
                children = board.split_task(lead_name, root_id, statements,
                                            note="lead plan")
            except TaskBoardError as exc:
                return _failed(task_id, "tasktree_split_failed", str(exc), task_dir=task_dir)
            for index, child in enumerate(children):
                helper = helpers[index % len(helpers)]
                try:
                    board.assign(lead_name, helper["name"], child["id"],
                                 note="initial assignment")
                except TaskBoardError:
                    pass
            save_board()
    else:
        plan_source = "resumed"

    # ── scheduling loop: helpers claim ready leaves until done/budget ──────
    rotation = 0
    while status == "completed" and not blocked_now():
        if (task_dir / "research_stop.json").exists():
            status = "exhausted"
            reason = "operator_stop"
            break
        if budget.check():
            status = "exhausted"
            reason = "budget:%s" % budget.reason
            break
        ready = [row for row in board.ready() if row["id"] not in blocked_tasks]
        if not ready:
            break
        task = ready[0]
        # Lead assignment (if any) chooses the helper; otherwise rotate fairly.
        assignments = board.assignments()
        assigned_helper = ""
        for helper_name, row in assignments.items():
            if str(row.get("target") or "") == task["id"] and helper_name in helper_order:
                assigned_helper = helper_name
                break
        helper_name = assigned_helper or helpers[rotation % len(helpers)]["name"]
        rotation += 1
        helper = helper_order.get(helper_name)
        if helper is None:
            blocked_tasks.add(task["id"])
            continue
        claim = board.claim(helper_name, task["id"], seconds=lease_seconds,
                            now=time.time())
        if not claim.get("ok"):
            # Try the next helper once, then park the leaf for this pass.
            alt = helpers[rotation % len(helpers)]
            rotation += 1
            claim = board.claim(alt["name"], task["id"], seconds=lease_seconds,
                                now=time.time())
            if not claim.get("ok"):
                blocked_tasks.add(task["id"])
                continue
            helper, helper_name = alt, alt["name"]
        if assigned_helper != helper_name:
            try:
                board.assign(lead_name, helper_name, task["id"],
                             note="lead reassign to ready leaf")
            except TaskBoardError:
                pass
        save_board()
        lead_rows = [row["payload"].get("text", "")
                     for row in board.messages(kinds=["announce"])[-8:]
                     if isinstance(row.get("payload"), dict)]
        prompt = _helper_prompt(str(task_description or ""), helper, task,
                                board, ready[1:], lead_rows)
        text, error = _invoke(
            helper, helper_order, "helper", prompt,
            str(helper.get("system") or ""),
            {"phase": "statement", "task_id": task["id"]},
            config=config, budget=budget, monitor=monitor,
            task_dir=task_dir, calls=calls, reminders=reminders,
            state=state, complete_fn=active_complete)
        if blocked_now():
            status, reason = "parked", "monitor_blocked"
            break
        if error:
            attempts_by_task[task["id"]] = attempts_by_task.get(task["id"], 0) + 1
            try:
                board.note(helper_name, "attempt failed for %s: %s"
                           % (task["id"], error[:300]))
                board.release(helper_name, task["id"])
            except TaskBoardError:
                pass
            save_board()
            if attempts_by_task[task["id"]] >= max_task_attempts:
                blocked_tasks.add(task["id"])
            continue
        parsed = _parse_helper_reply(str(text or ""))
        for note in parsed["notes"]:
            try:
                board.note(helper_name, note, dst="")
            except TaskBoardError:
                pass
        if parsed["split"]:
            try:
                board.split_task(helper_name, task["id"], parsed["split"],
                                 note="helper split too-large task")
                board.note(helper_name,
                           "split %s into %d child task(s): %s"
                           % (task["id"], len(parsed["split"]),
                              " | ".join(parsed["split"])[:400]))
                save_board()
            except TaskBoardError as exc:
                attempts_by_task[task["id"]] = attempts_by_task.get(task["id"], 0) + 1
                try:
                    board.note(helper_name, "split refused for %s: %s"
                               % (task["id"], exc))
                    board.release(helper_name, task["id"])
                except TaskBoardError:
                    pass
                if attempts_by_task[task["id"]] >= max_task_attempts:
                    blocked_tasks.add(task["id"])
                save_board()
            helper_calls += 1
        else:
            result_text = str(parsed["result"] or "").strip()
            if not result_text:
                attempts_by_task[task["id"]] = attempts_by_task.get(task["id"], 0) + 1
                try:
                    board.note(helper_name, "empty result for %s" % task["id"])
                    board.release(helper_name, task["id"])
                except TaskBoardError:
                    pass
                if attempts_by_task[task["id"]] >= max_task_attempts:
                    blocked_tasks.add(task["id"])
                save_board()
                continue
            result_path = (task_dir / "task_tree" / "results"
                           / ("%s.md" % _safe_file_component(task["id"])))
            try:
                _write_atomic(result_path, result_text + "\n")
            except OSError as exc:
                result_path = None
                note = "result artifact write failed: %s" % exc
            else:
                note = ""
            try:
                board.land(helper_name, task["id"],
                           evidence=(str(result_path.relative_to(task_dir))
                                     if result_path is not None else "inline only"),
                           result=result_text[:600])
                board.note(helper_name, "landed %s: %s"
                           % (task["id"], task["title"][:160]))
            except TaskBoardError as exc:
                attempts_by_task[task["id"]] = attempts_by_task.get(task["id"], 0) + 1
                board.note(helper_name, "land refused for %s: %s"
                           % (task["id"], exc))
                if attempts_by_task[task["id"]] >= max_task_attempts:
                    blocked_tasks.add(task["id"])
            save_board()
            helper_calls += 1
        # Periodic lead review: announce / reassign / split.
        if (status == "completed" and lead_review_every
                and helper_calls % lead_review_every == 0
                and not budget.check()):
            ready_now = board.ready()
            prompt = _lead_review_prompt(str(task_description or ""),
                                         lead_agent, board, ready_now, helpers)
            review_text, review_error = _invoke(
                lead_agent, helper_order, "lead_review", prompt,
                str(lead_agent.get("system") or ""), {"phase": "lead_review"},
                config=config, budget=budget, monitor=monitor,
                task_dir=task_dir, calls=calls, reminders=reminders,
                state=state, complete_fn=active_complete)
            if blocked_now():
                status, reason = "parked", "monitor_blocked"
                break
            if review_text and not review_error:
                for directive in _parse_lead_review(review_text):
                    try:
                        if directive["kind"] == "announce":
                            board.announce(lead_name, directive["text"])
                            lead_notes.append(directive["text"])
                        elif directive["kind"] == "assign":
                            if directive["helper"] not in helper_order:
                                continue
                            target = board.task(directive["task"])
                            if target["state"] != "landed":
                                board.assign(lead_name, directive["helper"],
                                             directive["task"],
                                             note="lead review")
                        elif directive["kind"] == "split":
                            target = board.task(directive["task"])
                            if target["state"] != "landed":
                                board.split_task(lead_name, directive["task"],
                                                 directive["children"],
                                                 note="lead review split")
                    except (TaskBoardError, KeyError):
                        continue
                save_board()

    progress = board.progress()
    if status == "exhausted" and progress["complete"]:
        # A budget expiry after the last leaf landed is complete work, not a
        # failed tree; synthesis can use the deterministic assembly.
        status = "completed"
        reason = ""
    elif status == "completed":
        if not progress["complete"]:
            status = "exhausted"
            reason = "unfinished tasks remain in the task tree"
    save_board()

    # ── final artifact: lead synthesis or gap report ───────────────────────
    progress = board.progress()
    final_dir = task_dir / "final"
    final_path = final_dir / ("verified_result.md" if status == "completed"
                              else "gap_report.md")
    landed_rows: List[Tuple[str, str]] = []
    for row in board.tasks():
        if row["state"] != "landed" or not row.get("evidence"):
            continue
        relative = str(row.get("evidence") or "")
        if relative.startswith("task_tree/"):
            candidate = task_dir / relative
            try:
                text = candidate.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
        else:
            text = str(row.get("evidence") or "")
        if text.strip() and not row.get("children"):
            landed_rows.append((row["title"], text.strip()))
    if status == "parked":
        body = ("# Gap report — task-tree swarm %s\n\n"
                "Status: parked (monitor block; human review required)\n"
                "Reason: %s\n" % (task_id, reason))
    elif status == "completed":
        final_text = ""
        if synthesis_enabled and landed_rows and not budget.check():
            prompt = _lead_synthesis_prompt(str(task_description or ""),
                                            lead_agent, landed_rows)
            text, error = _invoke(
                lead_agent, helper_order, "lead_synthesis", prompt,
                str(lead_agent.get("system") or ""), {"phase": "synthesis"},
                config=config, budget=budget, monitor=monitor,
                task_dir=task_dir, calls=calls, reminders=reminders,
                state=state, complete_fn=active_complete)
            if blocked_now():
                status, reason = "parked", "monitor_blocked"
                final_path = final_dir / "gap_report.md"
            elif text and not error:
                final_text = str(text).strip()
        if status == "completed":
            if not final_text:
                final_text = "# Task Tree Result — %s\n\n" % task_id
                final_text += "\n\n".join(
                    "## %s\n\n%s" % (title, text) for title, text in landed_rows
                ) or "Every task landed, but no result artifact was readable."
            body = final_text + "\n"
    else:
        open_rows = [row for row in board.tasks()
                     if row["state"] in ("open", "claimed", "split")]
        lines = ["# Gap report — task-tree swarm %s" % task_id,
                 "", "Status: %s" % status,
                 "Verdict: REJECT",
                 "Reason: %s" % (reason or "task tree did not complete"),
                 "Progress: %s" % json.dumps(progress, sort_keys=True), ""]
        if open_rows:
            lines.append("## Unfinished tasks")
            lines += ["- %s (%s): %s" % (row["id"], row["state"], row["title"])
                      for row in open_rows[:80]]
            lines.append("")
        if landed_rows:
            lines.append("## Landed work")
            lines += ["### %s\n\n%s" % (title, text[:2000])
                      for title, text in landed_rows[:40]]
            lines.append("")
        body = "\n".join(lines) + "\n"
    if status == "parked" and not locals().get("body"):
        body = ("# Gap report — task-tree swarm %s\n\n"
                "Status: parked (monitor block; human review required)\n"
                "Reason: %s\n" % (task_id, reason or "monitor_blocked"))
    try:
        _write_atomic(final_path, body)
    except OSError as exc:
        final_path = None
        reason = (reason + "; " if reason else "") + "final write failed: %s" % exc
    save_board()

    try:
        offline = action_monitor.OfflineMonitor(task_dir).review()
    except Exception:  # noqa: BLE001
        offline = {"available": False, "summary": {}, "correlated": [],
                   "findings": []}
    progress = board.progress()
    tree_data = _bounded_tree(board.tree(root_id) if root_id else None)
    plan_obj = agent_extra.get("plan")
    if isinstance(plan_obj, Mapping):
        agent_plan = dict(plan_obj)
        agent_plan["mode"] = MODE
    else:
        names = [lead_name] + [helper["name"] for helper in helpers]
        agent_plan = {
            "mode": MODE, "pool": names, "selected": names,
            "min_agents": len(names), "max_agents": len(names),
            "preferred_agent": None, "fallback_agents": [], "sequence": None,
            "roles": dict(agent_extra.get("roles") or {}),
            "source": "custom", "warnings": [],
        }
    agent_attempts = [
        {"agent": call.get("agent"),
         "phase": call.get("phase") or call.get("kind") or "unknown",
         "kind": call.get("kind") or "",
         "role": call.get("role") or "",
         "task_id": call.get("task_id") or "",
         "ok": bool(call.get("ok")),
         "reason": call.get("error") or ""}
        for call in calls[-200:]
    ]
    result: Dict[str, Any] = {
        "task_id": str(task_id),
        "mode": MODE,
        "status": status,
        "verdict": "ACCEPT" if status == "completed" else "REJECT",
        "agent_plan": agent_plan,
        "agent_attempts": agent_attempts,
        "lead": lead_name,
        "roles": dict(agent_extra.get("roles") or {}),
        "helpers": [helper["name"] for helper in helpers],
        "agents": [
            {"name": agent["name"], "role": agent.get("role"),
             "role_slot": agent.get("role_slot", ""),
             "harness": agent.get("harness", "")}
            for agent in ([lead_agent] + list(helpers))
        ],
        "agent_source": agent_source,
        "routes": dict(agent_extra.get("routes") or {}),
        "statements": statements,
        "plan_source": plan_source,
        "resumed": bool(resumed),
        "calls_count": len(calls),
        "calls": calls[-200:],
        "budget": budget.to_dict(),
        "reminders": reminders[:40],
        "task_tree": {
            "path": BOARD_RELATIVE,
            "root": root_id,
            "progress": progress,
            "assignments": board.assignments(),
            "summary": board.summary(),
            "tree": tree_data,
        },
        "coordination": {
            "enabled": True,
            "adapter": "task_tree",
            "path": BOARD_RELATIVE,
            "root": root_id,
            "progress": progress,
            "summary": board.summary(),
        },
        "action_monitor": {
            "mode": monitor.mode,
            "lead": monitor.lead,
            "refusals": state.get("monitor_refusals", [])[:20],
            "offline": {
                "summary": offline.get("summary"),
                "correlated": offline.get("correlated", [])[:12],
                "findings": offline.get("findings", [])[:20],
            },
        },
        "final_output": str(final_path) if final_path is not None else "",
        "board_path": str(board_path),
    }
    if reason:
        result["reason"] = reason
    if status == "parked":
        result["requires_decision"] = True
        result["error"] = "monitor_blocked"
    _save_result(task_dir, result)
    return result


run = run_swarm_tasktree

__all__ = ["MODE", "run", "run_swarm_tasktree", "DEFAULT_MAX_CALLS",
           "DEFAULT_MAX_STATEMENTS"]
