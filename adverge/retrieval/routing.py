"""Binding-neutral model routing for the research retrieval stages.

One resolver answers the question every retrieval model call needs:

    effective mode -> mode plan (pool/selected/roles)
                   -> harness -> harness_mappings.json
                   -> provider record + model

Nothing here invents a provider or silently falls back to one. An unmapped or
disabled harness, a missing provider record, or a missing model returns a
route dict whose ``record`` is ``None`` and whose ``reason`` names why. The
operator's explicit ``retrieval.synthesis.provider_id`` override is still
honoured first, because it is an operator decision rather than a workflow
default.
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

#: Panel roles that map to a mode-plan role name. Other panel roles
#: (``draft-1``, ``candidate-2``, ``chair``, ``judge-1``...) are assigned by
#: their position in the plan's selected harness order.
_ROLE_ALIASES: Dict[str, Tuple[str, ...]] = {
    "writer": ("generator",),
    "generator": ("generator",),
    "tester": ("tester",),
    "fixer": ("fixer",),
    "main": ("main",),
    "sidekick": ("sidekick",),
    "candidate": ("candidate",),
    "step1": ("generator",),
}


def _cfg(config: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    return config if isinstance(config, Mapping) else {}


def _synthesis_cfg(config: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    block = (_cfg(config).get("retrieval") or {}).get("synthesis") or {}
    return block if isinstance(block, Mapping) else {}


def _records() -> Dict[str, Dict[str, Any]]:
    try:
        from adverge.routing import provider_store

        rows = provider_store.effective_records()
    except Exception:  # noqa: BLE001 - an unreadable store is a named reason
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        if isinstance(row, Mapping) and row.get("id"):
            out[str(row["id"])] = dict(row)
    return out


def _mappings(config: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Dict[str, Any]]]:
    try:
        from adverge.routing import provider_store

        return provider_store.load_mappings(config=_cfg(config))
    except Exception:  # noqa: BLE001
        return None


def _record_key(record: Mapping[str, Any]) -> str:
    try:
        from adverge.retrieval import synthesize

        return str(synthesize.synthesis_key_for(record) or "")
    except Exception:  # noqa: BLE001
        return ""


def model_from_record(record: Mapping[str, Any]) -> str:
    model = str(record.get("model") or "").strip()
    if model:
        return model
    for item in record.get("models") or []:
        if isinstance(item, Mapping) and item.get("id"):
            return str(item["id"])
        if isinstance(item, str) and item:
            return item
    return ""


def _route_dict(*, harness: str, provider_id: str, model: str,
                record: Optional[Mapping[str, Any]], reason: str,
                role: str = "", temperature: float = 0.1,
                reused: bool = False) -> Dict[str, Any]:
    return {
        "role": str(role or ""),
        "harness": str(harness or ""),
        "provider_id": str(provider_id or ""),
        "model": str(model or ""),
        "record": dict(record) if isinstance(record, Mapping) else None,
        "reason": str(reason or ""),
        "temperature": float(temperature),
        "reused": bool(reused),
    }


def _explicit_override(config: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    cfg = _synthesis_cfg(config)
    provider_id = str(cfg.get("provider_id") or "").strip()
    if not provider_id:
        return None
    model = str(cfg.get("model") or "").strip()
    record = _records().get(provider_id)
    if record is None:
        try:
            from adverge.routing import provider_store

            found = provider_store.record(provider_id)
            record = dict(found) if isinstance(found, Mapping) and found else None
        except Exception:  # noqa: BLE001
            record = None
    if record is None:
        return _route_dict(harness="explicit", provider_id=provider_id,
                           model=model, record=None,
                           reason="provider_not_found")
    if not model:
        model = model_from_record(record)
    return _route_dict(harness="explicit", provider_id=provider_id,
                       model=model, record=record, reason="explicit_config")


def _route_for_harness(harness: str,
                       mappings: Optional[Mapping[str, Mapping[str, Any]]],
                       records: Mapping[str, Dict[str, Any]]) -> Dict[str, Any]:
    if mappings is None:
        return _route_dict(harness=harness, provider_id="", model="",
                           record=None, reason="binding_store_unavailable")
    raw = mappings.get(harness)
    if not isinstance(raw, Mapping):
        return _route_dict(harness=harness, provider_id="", model="",
                           record=None, reason="harness_unmapped")
    if raw.get("enabled", True) is False:
        return _route_dict(harness=harness, provider_id="", model="",
                           record=None, reason="harness_disabled")
    provider_id = str(raw.get("provider_id") or "").strip()
    if not provider_id:
        return _route_dict(harness=harness, provider_id="", model="",
                           record=None, reason="provider_unbound")
    record = records.get(provider_id)
    if record is None:
        return _route_dict(harness=harness, provider_id=provider_id, model="",
                           record=None, reason="provider_not_found")
    model = str(raw.get("model_id") or model_from_record(record)).strip()
    if not model:
        return _route_dict(harness=harness, provider_id=provider_id, model="",
                           record=record, reason="model_unset")
    reason = "bound"
    try:
        from adverge.routing import provider_store

        state = provider_store.key_state(record)
        if record.get("key_required", True) and state.get("state") != "present":
            reason = "key_missing"
    except Exception:  # noqa: BLE001 - key state is advisory provenance here
        pass
    return _route_dict(harness=harness, provider_id=provider_id, model=model,
                       record=record, reason=reason)


def _plan(mode: str, config: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    from adverge.membership import agent_plan

    try:
        plan = agent_plan.resolve_plan(mode or "swarm_solo", _cfg(config))
    except Exception as exc:  # noqa: BLE001 - a bad mode is a named reason
        return {"mode": str(mode or ""), "selected": [], "pool": [], "roles": {},
                "reason": "plan_unavailable:%s" % type(exc).__name__}
    if not isinstance(plan, Mapping):
        return {"mode": str(mode or ""), "selected": [], "pool": [], "roles": {},
                "reason": "plan_unavailable"}
    return dict(plan)


def resolve_harness_binding(harness: str,
                            config: Optional[Mapping[str, Any]] = None
                            ) -> Dict[str, Any]:
    """Resolve one harness through the operator's mapping; no mode plan needed."""
    return _route_for_harness(str(harness or ""), _mappings(config), _records())


def _selected(plan: Mapping[str, Any]) -> List[str]:
    selected = [str(name) for name in (plan.get("selected") or []) if str(name)]
    if selected:
        return selected
    return [str(name) for name in (plan.get("pool") or []) if str(name)]


def _configured_roles(config: Optional[Mapping[str, Any]], mode: str) -> Mapping[str, Any]:
    modes = _cfg(config).get("modes") or {}
    if not isinstance(modes, Mapping):
        return {}
    block = modes.get(str(mode)) or {}
    if not isinstance(block, Mapping):
        return {}
    roles = block.get("roles")
    return roles if isinstance(roles, Mapping) else {}


def _role_preference(role: str, plan: Mapping[str, Any]) -> str:
    roles = plan.get("roles") if isinstance(plan.get("roles"), Mapping) else {}
    if role in roles:
        return str(roles.get(role) or "")
    for alias in _ROLE_ALIASES.get(role, ()):
        if alias in roles:
            return str(roles.get(alias) or "")
    return ""


def _mode_routes(config: Optional[Mapping[str, Any]], mode: str
                 ) -> Tuple[Dict[str, Any], Dict[str, Dict[str, Any]],
                            Dict[str, str]]:
    """Resolve the mode plan + operator mappings once."""
    plan = _plan(mode, config)
    selected = _selected(plan)
    mappings = _mappings(config)
    records = _records()
    reasons: Dict[str, str] = {}
    available: Dict[str, Dict[str, Any]] = {}
    for harness in selected:
        route = _route_for_harness(harness, mappings, records)
        if route["record"] is not None:
            available[harness] = route
        else:
            reasons[harness] = route["reason"]
    if not selected:
        reasons["_mode"] = str(plan.get("reason") or "no_active_harness")
    return plan, available, reasons


def _choose_route(role: str, index: int, plan: Mapping[str, Any],
                  selected: Sequence[str], available: Mapping[str, Dict[str, Any]],
                  config: Optional[Mapping[str, Any]], mode: str
                  ) -> Tuple[Optional[Dict[str, Any]], str]:
    preferred = _role_preference(role, plan)
    configured = _configured_roles(config, mode)
    configured_harness = ""
    for name in (role,) + _ROLE_ALIASES.get(role, ()):
        if name in configured and configured.get(name):
            configured_harness = str(configured.get(name) or "")
            break
    if preferred and preferred in available:
        return available[preferred], ""
    if configured_harness:
        if configured_harness in available:
            return available[configured_harness], ""
        reason = "harness_unmapped"
        if configured_harness in plan.get("pool", []) or configured_harness in selected:
            # Preserve the resolver's more specific reason when it has one.
            reason = "harness_unavailable"
        return None, reason
    if selected:
        wanted = selected[index % len(selected)]
        if wanted in available:
            return available[wanted], ""
    if available:
        # A selected harness without a binding is not replaced by an unrelated
        # provider record; only another bound harness in the same plan is used.
        ordered = [available[name] for name in selected if name in available]
        if not ordered:
            ordered = [available[name] for name in sorted(available)]
        return ordered[index % len(ordered)], "reused_bound_harness"
    return None, "no_bound_harness"


def resolve_panel_routes(config: Optional[Mapping[str, Any]], mode: str,
                         roles: Sequence[Tuple[str, float]]
                         ) -> Tuple[List[Dict[str, Any]], str, Dict[str, Any]]:
    """Resolve one route per panel role from the mode plan and harness mappings.

    Returns ``(routes, diversity, meta)``. ``meta.reasons`` maps harness names
    to their named route failure; an empty route list keeps those reasons
    instead of inventing a provider record from outside the mode's pool.
    """
    mode = str(mode or "swarm_solo")
    plan, available, reasons = _mode_routes(config, mode)
    selected = _selected(plan)
    explicit = _explicit_override(config)
    if explicit is not None and explicit.get("record") is None:
        reasons["_explicit"] = explicit.get("reason") or "provider_not_found"
    candidates: List[Dict[str, Any]] = []
    seen: set = set()
    if explicit is not None and explicit.get("record") is not None:
        key = (explicit.get("harness"), explicit.get("provider_id"),
               explicit.get("model"))
        candidates.append(explicit)
        seen.add(key)
    for harness in selected:
        route = available.get(harness)
        if route is None:
            continue
        key = (route.get("harness"), route.get("provider_id"),
               route.get("model"))
        if key in seen:
            continue
        seen.add(key)
        candidates.append(route)
    if not candidates:
        return [], "none", {"reasons": reasons,
                            "mode": mode,
                            "plan_source": plan.get("source")}
    out: List[Dict[str, Any]] = []
    used_keys: set = set()
    for index, (role, temperature) in enumerate(roles):
        chosen, note = _choose_route(role, index, plan, selected, available,
                                     config, mode)
        # An explicit operator override is the first route when configured.
        if explicit is not None and explicit.get("record") is not None and index == 0:
            chosen, note = explicit, ""
        if chosen is None:
            if len(candidates) > 1:
                chosen = dict(candidates[index % len(candidates)])
                note = "reused_bound_harness"
            else:
                chosen = dict(candidates[0])
                note = note or "reused_bound_harness"
        route = dict(chosen)
        key = (route.get("harness"), route.get("provider_id"),
               route.get("model"))
        reused = key in used_keys
        used_keys.add(key)
        route.update({"role": str(role), "temperature": float(temperature),
                      "reused": bool(reused),
                      "reason": str(note or route.get("reason") or "")})
        if not route.get("role"):
            route["role"] = str(role)
        out.append(route)
    models = {route.get("model") for route in out if route.get("model")}
    providers = {route.get("provider_id") for route in out
                 if route.get("provider_id")}
    harnesses = {route.get("harness") for route in out if route.get("harness")}
    if len(models) > 1:
        diversity = "model"
    elif len(providers) > 1:
        diversity = "provider"
    elif len(harnesses) > 1:
        diversity = "harness"
    else:
        diversity = "temperature_only"
    return out, diversity, {"reasons": reasons, "mode": mode,
                            "plan_source": plan.get("source")}


def resolve_stage_route(stage_id: str, mode: str,
                        config: Optional[Mapping[str, Any]], *,
                        role: str = "writer") -> Dict[str, Any]:
    """Resolve one stage/role route; never invents a provider fallback."""
    mode = str(mode or "swarm_solo")
    explicit = _explicit_override(config)
    if explicit is not None and explicit.get("record") is not None:
        route = dict(explicit)
        route.update({"role": str(role), "temperature": 0.1, "reused": False})
        return route
    plan, available, reasons = _mode_routes(config, mode)
    selected = _selected(plan)
    if explicit is not None:
        route = dict(explicit)
        route.update({"role": str(role), "temperature": 0.1, "reused": False})
        if not route.get("reason"):
            route["reason"] = "provider_not_found"
        return route
    chosen, note = _choose_route(role, 0, plan, selected, available,
                                 config, mode)
    if chosen is None:
        reason = note
        if (not reason or reason == "no_bound_harness") and selected:
            preferred = _role_preference(role, plan)
            wanted = preferred if preferred in selected else selected[0]
            reason = reasons.get(wanted, reason)
        reason = reason or reasons.get("_mode") or "no_bound_harness"
        return _route_dict(harness=wanted if selected else "",
                           provider_id="", model="", record=None,
                           reason=reason, role=role)
    route = dict(chosen)
    route.update({"role": str(role), "temperature": 0.1, "reused": False,
                  "reason": str(note or route.get("reason") or "")})
    return route


def route_identity(route: Optional[Mapping[str, Any]]) -> Tuple[str, str, str]:
    if not isinstance(route, Mapping):
        return ("", "", "")
    return (str(route.get("provider_id") or ""),
            str(route.get("model") or ""),
            str(route.get("harness") or ""))
