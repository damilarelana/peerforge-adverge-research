#!/usr/bin/env python3
"""One deterministic agent plan for every AC mode (OPEN_GAPS §21.1 / AG1).

A plan is data, not a dispatch: it names the pool the mode may draw from, the
exact selected harnesses, their order, the solo default and its fallback, and
the sequence a chain will run. Resolution is O(roster), reads no credential and
never calls a model.

The persisted shape lives under ``modes.<mode>`` and uses these keys:
``pool``, ``min_agents``, ``preferred_agent``, ``fallback``, ``sequence`` and
(optionally) ``roles``. The returned plan object is the common five-repo shape:
``mode``, ``pool``, ``selected``, ``min_agents``, ``max_agents``,
``preferred_agent``, ``fallback_agents``, ``sequence``, ``roles``, ``source``,
``warnings``.

Two rules are deliberate and tested:

* **Selected is exact.** The engine uses ``selected`` as given; it never expands
  it to the whole pool. Absent mode configuration, the historical engine
  behaviour (every eligible member, bounded by the mode ceiling) is preserved.
* **Roster order is the order.** A phase plan preserves the roster's order even
  when a per-run list names the same members in another order. Only
  ``swarm_sequential`` is ordered by its sequence, because that order is the
  mode's contract.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

TASK_TREE_MODE = "swarm_tasktree"
_TASK_TREE_ROLE = re.compile(r"^(?:lead|helper-[1-9][0-9]*)$")


def tasktree_role_names(selected: Sequence[str]) -> List[str]:
    """Role slots for a task-tree team: one lead plus helper-1..helper-N-1."""
    chosen = [str(name) for name in selected if str(name)]
    if not chosen:
        return []
    return ["lead"] + ["helper-%d" % index
                       for index in range(1, len(chosen))]

#: Fields a mode configuration may carry. ``max_agents`` is derived from the
#: phase plan (or the roster) and is accepted from a request only for
#: validation; it is not persisted as an independent ceiling.
MODE_CONFIG_FIELDS = ("pool", "min_agents", "preferred_agent", "fallback",
                      "sequence", "roles")

SOURCE_MODE_DEFAULT = "mode-default"
SOURCE_ENGINE_DEFAULT = "engine-default"
SOURCE_SESSION = "session"


class PlanError(ValueError):
    """A plan that cannot be dispatched, with per-field sentences.

    ``code`` is the machine code the HTTP route and the engine report:
    ``invalid_agent_plan`` for a malformed value, ``unknown_mode`` for a mode
    this harness does not port.
    """

    def __init__(self, code: str, fields: Mapping[str, str] | None = None,
                 detail: str = ""):
        super().__init__(detail or code)
        self.code = str(code)
        self.fields = dict(fields or {})
        self.detail = detail


def _normalise(mode: Any) -> str:
    from adverge.modes.aliases import normalize_mode

    return str(normalize_mode(mode))


def _phase_plan(mode: str):
    """The mode's PhasePlan, or ``None`` for a dedicated runner (sequential)."""
    from adverge.runner.engine import PLANS

    return PLANS.get(mode)


def _mode_floor(mode: str) -> int:
    plan = _phase_plan(mode)
    if plan is not None:
        return int(plan.min_agents)
    from adverge.modes import DEDICATED_RUNNERS

    dedicated = DEDICATED_RUNNERS.get(mode) or {}
    return int(dedicated.get("min_agents", 1) or 1)


def _mode_ceiling(mode: str, roster_size: int) -> int:
    plan = _phase_plan(mode)
    if plan is not None and plan.max_agents:
        return int(plan.max_agents)
    return max(1, int(roster_size or 1))


def _mode_roles(mode: str) -> Sequence[str]:
    plan = _phase_plan(mode)
    if plan is not None:
        return tuple(str(role) for role in plan.roles)
    return ()


def _string_list(value: Any) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        return []
    out: List[str] = []
    for item in value:
        if not isinstance(item, str):
            return []
        text = item.strip()
        if not text:
            return []
        out.append(text)
    return out


def _ordered_by_roster(names: Iterable[str], roster: Sequence[str]) -> List[str]:
    """Return ``names`` in roster order, dropping names the roster does not hold."""
    wanted = set(names)
    return [name for name in roster if name in wanted]


def _warn(warnings: List[str], message: str) -> None:
    if message not in warnings:
        warnings.append(message)


def _roster_defaults(roster: Optional[Sequence[str]] = None,
                     eligible: Optional[Sequence[str]] = None) -> tuple[List[str], List[str]]:
    roster_list = [str(name) for name in (roster or ()) if str(name)]
    eligible_list = [str(name) for name in (eligible or ()) if str(name)]
    if not roster_list:
        try:
            from adverge.matrix.cells import ROSTER

            roster_list = list(ROSTER)
        except Exception:  # noqa: BLE001 - a missing matrix is the caller's fact
            roster_list = list(eligible_list)
    if not eligible_list:
        eligible_list = list(roster_list)
    return roster_list, eligible_list


def _session_sequence(session: Mapping[str, Any]) -> Any:
    block = session.get("swarm_sequential")
    if isinstance(block, Mapping) and "sequence" in block:
        return block.get("sequence")
    if "sequence" in session:
        return session.get("sequence")
    return None


def _session_agents(session: Mapping[str, Any]) -> List[str]:
    return [str(name) for name in (session.get("agents") or []) if str(name)]


def _validate_member(name: str, field: str, roster: Sequence[str],
                     eligible: Sequence[str], errors: Dict[str, str]) -> None:
    if name not in roster:
        errors[field] = "%r is not in the roster; known harnesses: %s" % (
            name, ", ".join(roster))
    elif name not in eligible:
        errors[field] = "%r is disabled or unavailable in this workflow" % name


def _validate_names(names: Sequence[str], field: str, roster: Sequence[str],
                    eligible: Sequence[str], errors: Dict[str, str]) -> None:
    seen: set[str] = set()
    for name in names:
        if name in seen:
            errors[field] = "duplicate harness %r" % name
            continue
        seen.add(name)
        _validate_member(name, field, roster, eligible, errors)


def _max_for(mode: str, roster_size: int, block: Mapping[str, Any],
             errors: Dict[str, str]) -> int:
    ceiling = _mode_ceiling(mode, roster_size)
    raw = block.get("max_agents")
    if raw is None:
        return ceiling
    try:
        value = int(raw)
    except (TypeError, ValueError):
        errors["max_agents"] = "max_agents must be an integer"
        return ceiling
    if value < 1:
        errors["max_agents"] = "max_agents must be at least 1"
    elif value > ceiling:
        errors["max_agents"] = "max_agents may not exceed the mode ceiling %d" % ceiling
    return max(1, min(value, ceiling))


def validate_plan_payload(mode: Any, payload: Any, *, roster: Sequence[str],
                          eligible: Sequence[str]) -> tuple[Dict[str, Any], Dict[str, Any]]:
    """Validate one POST body and return ``(mode_block, plan)``.

    The body may be the plan itself or ``{"mode": ..., "plan": {...}}``. Unknown
    fields are refused by name: a typo must not become a saved setting nothing
    reads.
    """
    canonical = _normalise(mode)
    from adverge.modes.registry import PORTED_MODES

    if canonical not in PORTED_MODES:
        raise PlanError("unknown_mode", {"mode": "unknown or unported mode %r" % canonical})
    if not isinstance(payload, Mapping):
        raise PlanError("invalid_agent_plan", {"plan": "a JSON object is required"})

    body = payload.get("plan") if isinstance(payload.get("plan"), Mapping) else payload
    roster = [str(name) for name in roster]
    eligible = [str(name) for name in eligible]
    errors: Dict[str, str] = {}
    mode_block: Dict[str, Any] = {}

    allowed = set(MODE_CONFIG_FIELDS) | {"mode", "plan", "max_agents", "__unparseable__"}
    for key in body:
        if str(key) not in allowed:
            errors[str(key)] = "unknown plan field"

    raw_pool = body.get("pool", eligible)
    pool = _string_list(raw_pool)
    if not isinstance(raw_pool, (list, tuple)) or not pool:
        errors["pool"] = "pool must be a non-empty list of harnesses"
    else:
        _validate_names(pool, "pool", roster, eligible, errors)
    # A pool is stored in roster order: the resolver never re-orders the roster.
    pool = _ordered_by_roster(pool, roster) if pool else []

    floor = _mode_floor(canonical)
    raw_min = body.get("min_agents", floor)
    try:
        min_agents = int(raw_min)
    except (TypeError, ValueError):
        errors["min_agents"] = "min_agents must be an integer"
        min_agents = floor
    if min_agents < 1:
        errors["min_agents"] = "min_agents must be at least 1"
    if min_agents > len(pool):
        errors["min_agents"] = ("min_agents %d exceeds the %d harness(es) in the pool"
                                % (min_agents, len(pool)))

    attempts: Dict[str, Any] = {"max_agents": body.get("max_agents")}
    max_agents = _max_for(canonical, len(roster), attempts, errors)
    if min_agents > max_agents:
        errors["min_agents"] = ("min_agents %d exceeds max_agents %d"
                                % (min_agents, max_agents))

    preferred = body.get("preferred_agent")
    if preferred is not None and not isinstance(preferred, str):
        errors["preferred_agent"] = "preferred_agent must be a harness name"
        preferred = None
    if isinstance(preferred, str):
        preferred = preferred.strip()
        if preferred:
            _validate_member(preferred, "preferred_agent", roster, eligible, errors)
            if preferred not in pool:
                errors["preferred_agent"] = "preferred_agent must be in the pool"
        else:
            preferred = None

    raw_fallback = body.get("fallback", [])
    fallback = _string_list(raw_fallback)
    if raw_fallback is None:
        fallback = []
    elif not isinstance(raw_fallback, (list, tuple)) or len(fallback) != len(raw_fallback):
        errors["fallback"] = "fallback must be a list of harness names"
    if fallback:
        _validate_names(fallback, "fallback", roster, eligible, errors)
        outside = [name for name in fallback if name not in pool]
        if outside:
            errors["fallback"] = "fallback harnesses must be in the pool: %s" % ", ".join(outside)
        if preferred in fallback:
            errors["fallback"] = "the preferred agent must not also be a fallback entry"
        fallback = _ordered_by_roster(fallback, roster)

    raw_sequence = body.get("sequence")
    sequence: Optional[List[str]] = None
    if raw_sequence is not None:
        sequence = _string_list(raw_sequence)
        if not isinstance(raw_sequence, (list, tuple)) or len(sequence) != len(raw_sequence):
            errors["sequence"] = "sequence must be a list of harness names"
        else:
            _validate_names(sequence, "sequence", roster, eligible, errors)
            outside = [name for name in sequence if name not in pool]
            if outside:
                errors["sequence"] = "sequence harnesses must be in the pool: %s" % ", ".join(outside)
            if canonical == "swarm_sequential" and len(sequence) < 2:
                errors["sequence"] = "a swarm_sequential sequence needs at least two harnesses"
    elif canonical == "swarm_sequential":
        sequence = []

    raw_roles = body.get("roles")
    roles: Dict[str, str] = {}
    if raw_roles is not None:
        if not isinstance(raw_roles, Mapping):
            errors["roles"] = "roles must be an object of role -> harness"
        elif canonical == TASK_TREE_MODE:
            seen_role_agents: set[str] = set()
            for role, agent in raw_roles.items():
                role_name = str(role)
                if not _TASK_TREE_ROLE.match(role_name):
                    errors["roles"] = (
                        "unknown role %r; use lead and helper-1..helper-N-1"
                        % role_name)
                    continue
                if not isinstance(agent, str) or not agent.strip():
                    errors["roles"] = "each role must name one harness"
                    continue
                agent_name = agent.strip()
                _validate_member(agent_name, "roles", roster, eligible, errors)
                if agent_name in seen_role_agents:
                    errors["roles"] = (
                        "harness %r is assigned to more than one role" % agent_name)
                    continue
                seen_role_agents.add(agent_name)
                roles[role_name] = agent_name
        else:
            allowed_roles = set(_mode_roles(canonical))
            for role, agent in raw_roles.items():
                role_name = str(role)
                if role_name not in allowed_roles:
                    errors["roles"] = "unknown role %r; this mode has %s" % (
                        role_name, ", ".join(sorted(allowed_roles)) or "no role slots")
                    continue
                if not isinstance(agent, str) or not agent.strip():
                    errors["roles"] = "each role must name one harness"
                    continue
                agent_name = agent.strip()
                _validate_member(agent_name, "roles", roster, eligible, errors)
                roles[role_name] = agent_name

    if errors:
        raise PlanError("invalid_agent_plan", errors)

    mode_block.update({
        "pool": pool,
        "min_agents": min_agents,
        "preferred_agent": preferred or None,
        "fallback": fallback,
        "sequence": sequence,
    })
    if roles:
        mode_block["roles"] = roles
    plan = resolve_plan(canonical, {"modes": {canonical: mode_block}},
                        roster=roster, eligible=eligible)
    if canonical == TASK_TREE_MODE:
        selected = list(plan.get("selected") or [])
        if len(selected) < 2:
            raise PlanError("invalid_agent_plan", {
                "min_agents": (
                    "swarm_tasktree needs a lead and at least one helper; "
                    "select at least 2 harnesses (raise Minimum agents)")})
        allowed_slots = set(tasktree_role_names(selected))
        for role in roles:
            if role not in allowed_slots:
                raise PlanError("invalid_agent_plan", {
                    "roles": (
                        "role %r has no slot for %d selected harness(es); use %s"
                        % (role, len(selected), ", ".join(sorted(allowed_slots))))})
    # A role outside the selected set is refused at save time, not silently
    # dropped: the UI and the engine must agree on which agent fills each slot.
    for role, agent in roles.items():
        if agent not in (plan.get("selected") or []):
            raise PlanError("invalid_agent_plan", {
                "roles": "role %r names %r, which is outside the selected agents %s"
                         % (role, agent, plan.get("selected") or [])})
    return mode_block, plan


def _role_slots(mode: str, selected: Sequence[str],
                explicit: Mapping[str, Any], warnings: List[str]) -> Dict[str, str]:
    if mode == TASK_TREE_MODE:
        return _tasktree_role_slots(selected, explicit, warnings)
    roles: Dict[str, str] = {}
    declared = list(_mode_roles(mode))
    for index, role in enumerate(declared):
        chosen = explicit.get(role) if isinstance(explicit, Mapping) else None
        if isinstance(chosen, str) and chosen:
            if chosen in selected:
                roles[role] = chosen
            else:
                _warn(warnings, "role %s names %s outside the selected agents" % (role, chosen))
        elif index < len(selected):
            roles[role] = selected[index]
    return roles


def _tasktree_role_slots(selected: Sequence[str],
                         explicit: Mapping[str, Any],
                         warnings: List[str]) -> Dict[str, str]:
    """Resolve lead + helper slots as a bijection over the selected harnesses.

    Explicit roles are honoured first (one harness per role, each once); any
    unfilled slot takes the next unassigned harness in selected/roster order.
    A malformed or out-of-range saved role is reported in ``warnings`` rather
    than silently dropping a harness from the team.
    """
    names = tasktree_role_names(selected)
    if not names:
        return {}
    roles: Dict[str, str] = {}
    allowed = set(names)
    if isinstance(explicit, Mapping):
        for role, agent in explicit.items():
            role_name = str(role)
            if role_name not in allowed:
                _warn(warnings, "role %s has no slot for %d selected agent(s)"
                      % (role_name, len(selected)))
                continue
            if not isinstance(agent, str) or not agent:
                continue
            if agent not in selected:
                _warn(warnings, "role %s names %s outside the selected agents"
                      % (role_name, agent))
                continue
            if agent in roles.values():
                _warn(warnings, "harness %s is assigned to more than one role" % agent)
                continue
            roles[role_name] = agent
    for role in names:
        if role in roles:
            continue
        remaining = [name for name in selected if name not in roles.values()]
        if remaining:
            roles[role] = remaining[0]
    return roles


def resolve_plan(mode: Any, config: Optional[Mapping[str, Any]] = None, *,
                 session: Optional[Mapping[str, Any]] = None,
                 roster: Optional[Sequence[str]] = None,
                 eligible: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Resolve the exact plan for one mode. Raises ``PlanError`` on a refusal.

    ``config`` is the loaded global configuration; ``session`` is the per-run
    override. ``eligible`` is the schedulable set, in roster order.
    """
    canonical = _normalise(mode)
    from adverge.modes.registry import PORTED_MODES

    if canonical not in PORTED_MODES:
        raise PlanError("unknown_mode", {"mode": "unknown or unported mode %r" % canonical})
    config = dict(config or {})
    session = dict(session or {})
    roster, eligible = _roster_defaults(roster, eligible)
    roster = [str(name) for name in roster]
    eligible = [str(name) for name in eligible]
    eligible_set = set(eligible)
    warnings: List[str] = []

    modes = config.get("modes") if isinstance(config.get("modes"), Mapping) else {}
    raw_block = modes.get(canonical) if isinstance(modes, Mapping) else {}
    block = dict(raw_block) if isinstance(raw_block, Mapping) else {}
    has_config = bool(block)

    floor = _mode_floor(canonical)
    raw_pool = block.get("pool")
    if isinstance(raw_pool, (list, tuple)) and raw_pool:
        pool = _ordered_by_roster([str(name) for name in raw_pool], roster)
        for name in raw_pool:
            name = str(name)
            if name not in roster:
                _warn(warnings, "%s is not in the roster" % name)
            elif name not in eligible_set:
                _warn(warnings, "%s is disabled or unavailable" % name)
    else:
        pool = list(eligible if has_config else eligible)
        if has_config:
            _warn(warnings, "the saved pool is empty; the eligible roster is used")

    # A floor above the pool is a saved value that cannot run; say so rather
    # than silently lowering it. The engine still requires its own floor.
    try:
        min_agents = int(block.get("min_agents", floor)) if has_config else floor
    except (TypeError, ValueError):
        min_agents = floor
        _warn(warnings, "min_agents is not an integer; the mode floor %d is used" % floor)
    if min_agents < 1:
        min_agents = 1
        _warn(warnings, "min_agents was below 1; 1 is used")
    if min_agents > len(pool):
        _warn(warnings, "min_agents %d exceeds the pool of %d" % (min_agents, len(pool)))

    ceiling = _mode_ceiling(canonical, len(roster))
    raw_max = block.get("max_agents") if has_config else None
    max_agents = ceiling
    if raw_max is not None:
        try:
            max_agents = max(min_agents, min(int(raw_max), ceiling))
        except (TypeError, ValueError):
            _warn(warnings, "max_agents is not an integer; the mode ceiling %d is used" % ceiling)
    max_agents = max(min_agents, min(max_agents, ceiling))

    session_agents = _session_agents(session)
    session_sequence = _session_sequence(session)
    preferred = block.get("preferred_agent")
    if not isinstance(preferred, str) or not preferred.strip():
        preferred = session.get("preferred_agent")
    preferred = preferred.strip() if isinstance(preferred, str) and preferred.strip() else ""
    if preferred and preferred not in eligible_set:
        _warn(warnings, "preferred agent %s is disabled or unavailable" % preferred)

    raw_fallback = block.get("fallback")
    if not isinstance(raw_fallback, (list, tuple)) or not raw_fallback:
        raw_fallback = session.get("fallback_agents")
    fallback = [str(name) for name in (raw_fallback or [])
                if isinstance(name, str) and str(name)]

    sequence: Optional[List[str]] = None
    if canonical == "swarm_sequential":
        raw_sequence = session_sequence if session_sequence is not None else block.get("sequence")
        if raw_sequence is None:
            sequence = []
            if has_config or session_sequence is not None:
                _warn(warnings, "no sequence is saved; swarm_sequential refuses with E_SEQ_EMPTY")
        else:
            sequence = _string_list(raw_sequence)
            if len(sequence) != len(raw_sequence or []):
                raise PlanError("invalid_agent_plan", {
                    "sequence": "sequence must be a list of harness names"})
            seen: set[str] = set()
            for name in sequence:
                if name in seen:
                    raise PlanError("invalid_agent_plan", {
                        "sequence": "duplicate harness %r" % name})
                seen.add(name)
                if name not in roster:
                    raise PlanError("invalid_agent_plan", {
                        "sequence": "%r is not in the roster" % name})
                if name not in eligible_set:
                    raise PlanError("invalid_agent_plan", {
                        "sequence": "%r is disabled or unavailable" % name})
            if len(sequence) < 2:
                _warn(warnings, "a chain needs at least two harnesses")
    elif session_sequence is not None:
        sequence = _string_list(session_sequence)
        if len(sequence) != len(session_sequence or []):
            raise PlanError("invalid_agent_plan", {
                "sequence": "sequence must be a list of harness names"})

    source = SOURCE_MODE_DEFAULT if has_config else SOURCE_ENGINE_DEFAULT
    if session_agents or session_sequence is not None or "preferred_agent" in session \
            or "fallback_agents" in session:
        source = SOURCE_SESSION

    selected: List[str] = []
    if session_agents:
        if len(session_agents) > max_agents:
            raise PlanError("invalid_agent_plan", {
                "agents": "%d agents exceed this mode's maximum of %d"
                          % (len(session_agents), max_agents),
                "max_agents": "the mode ceiling is %d" % max_agents})
        seen: set[str] = set()
        for name in session_agents:
            if name in seen:
                raise PlanError("invalid_agent_plan", {
                    "agents": "duplicate harness %r" % name})
            seen.add(name)
            if name not in roster:
                raise PlanError("invalid_agent_plan", {
                    "agents": "%r is not in the roster" % name})
            if name not in eligible_set:
                raise PlanError("invalid_agent_plan", {
                    "agents": "%r is disabled or unavailable" % name})
        selected = list(session_agents)
    elif canonical == "swarm_sequential":
        selected = list(sequence or [])
    elif canonical == "swarm_solo":
        candidates: List[str] = []
        if preferred:
            candidates.append(preferred)
        candidates.extend(fallback)
        candidates.extend(pool)
        chosen = next((name for name in candidates if name in eligible_set), "")
        selected = [chosen] if chosen else []
        if not chosen:
            _warn(warnings, "no eligible harness is available for swarm_solo")
    elif has_config:
        runnable_pool = [name for name in pool if name in eligible_set]
        selected = runnable_pool[:max(min_agents, 1)]
    else:
        # Absent mode configuration: preserve the engine's historical behaviour
        # (every eligible member, bounded by the mode ceiling).
        selected = [name for name in eligible if name in roster][:max_agents]

    if canonical != "swarm_sequential" and selected and source != SOURCE_ENGINE_DEFAULT:
        # Roster order is the order for every saved or per-run phase plan; a
        # per-run list is a set of exact members, not an instruction to
        # renumber the roster. Absent configuration keeps the engine's
        # historical eligible order (a documented compatibility promise).
        selected = _ordered_by_roster(selected, roster)

    if canonical == "swarm_solo":
        chosen = selected[0] if selected else ""
        fallback_names: List[str] = []
        for name in list(fallback) + list(pool):
            if name != chosen and name in eligible_set and name not in fallback_names:
                fallback_names.append(name)
        fallback = fallback_names
    else:
        fallback = [name for name in fallback if name in eligible_set]

    explicit_roles = block.get("roles") if isinstance(block.get("roles"), Mapping) else {}
    roles = _role_slots(canonical, selected, explicit_roles, warnings)

    return {
        "mode": canonical,
        "pool": list(pool),
        "selected": list(selected),
        "min_agents": int(min_agents),
        "max_agents": int(max_agents),
        "preferred_agent": preferred or (selected[0] if canonical == "swarm_solo" and selected else None),
        "fallback_agents": list(fallback),
        "sequence": sequence,
        "roles": roles,
        "source": source,
        "warnings": warnings,
    }


def plans_for_modes(config: Optional[Mapping[str, Any]] = None, *,
                    roster: Optional[Sequence[str]] = None,
                    eligible: Optional[Sequence[str]] = None) -> List[Dict[str, Any]]:
    """Every user-selectable AC mode's plan, in registry order."""
    from adverge.modes.registry import SELECTABLE_MODES

    return [resolve_plan(mode, config, roster=roster, eligible=eligible)
            for mode in SELECTABLE_MODES]
