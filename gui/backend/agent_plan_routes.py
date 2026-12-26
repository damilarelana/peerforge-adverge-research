#!/usr/bin/env python3
"""The AC agent-plan read/write route (OPEN_GAPS §21.1 / AG1, AG5).

``GET /api/v3/agent-plan`` answers the roster and one resolved plan per
user-selectable AC mode. ``POST /api/v3/agent-plan`` validates one mode plan and
writes only that mode's block, atomically, through the shared configuration
writer. Neither handler calls a model; the plan is derived from the matrix and
the saved configuration.

The route follows the router's existing contract: a handler takes the parsed
JSON body and returns ``(status, payload)``. Authentication, origin and body
limits are owned by ``gui/backend/main.py`` exactly as they are for every other
write route.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

from adverge.agents.registry import RegistryError, load_registry
from adverge.config.write import ConfigError, write_mode_plan
from adverge.observability.run_record import find_tasks_root, latest_run
from adverge.matrix.cells import MatrixState, ROSTER
from adverge.membership.agent_plan import (
    PlanError,
    plans_for_modes,
    resolve_plan,
    validate_plan_payload,
)

WORKFLOW = "default"

STATUS_FOR_CODE = {
    "config_unreadable": 409,
    "config_conflict": 409,
    "config_write_failed": 500,
}


def _ok(payload: dict) -> tuple[int, dict]:
    return 200, {"status": 200, "payload": payload}


def _bad(fields: Mapping[str, Any], reason: str = "invalid_agent_plan") -> tuple:
    return 400, {"status": 400, "error": reason, "fields": dict(fields)}


def _refusal(exc: ConfigError) -> tuple:
    code = STATUS_FOR_CODE.get(exc.code, 400)
    return code, {"status": code, "error": exc.code,
                  "fields": dict(exc.fields) or {"plan": exc.detail or exc.code}}


def _config() -> dict:
    from adverge.config.loader import load_global_config

    return load_global_config() or {}


def _snapshot(config: Mapping[str, Any]) -> tuple[List[Dict[str, Any]], List[str]]:
    """The roster with its health, and the schedulable harnesses in roster order.

    A matrix cell is schedulable when the matrix says it is eligible *and*
    ``agents.yaml`` declares a runnable command. The two facts stay separate in
    the row so the page can say which one is missing.
    """
    state = MatrixState.from_config(dict(config or {}))
    resolutions = {row.harness: row for row in state.effective(WORKFLOW)}
    specs: Dict[str, Any] = {}
    registry_error = ""
    try:
        registry = load_registry(dict(config or {}))
        specs = {str(spec.harness): spec for spec in registry.specs()}
    except (RegistryError, ValueError, OSError, UnicodeDecodeError) as exc:
        registry_error = str(exc)

    rows: List[Dict[str, Any]] = []
    schedulable: List[str] = []
    for harness in ROSTER:
        resolution = resolutions.get(harness)
        spec = specs.get(harness)
        matrix_ok = bool(resolution and resolution.eligible)
        registry_ok = bool(spec is not None and spec.available)
        if not matrix_ok:
            status = str(getattr(resolution, "reason", "") or "inactive")
        elif not registry_ok:
            status = "unavailable"
        else:
            status = "available"
        ok = matrix_ok and registry_ok
        if ok:
            schedulable.append(harness)
        rows.append({
            "id": harness,
            "harness": harness,
            "schedulable": ok,
            "status": status,
            "matrix_reason": str(getattr(resolution, "reason", "") or ""),
            "registry_error": registry_error if not registry_ok else "",
        })
    # The engine's legacy eligible order is the store's sorted order; an absent
    # plan must preview exactly that order, not a re-ordered roster.
    return rows, sorted(schedulable)


def _frozen_plan(plan: Any) -> Dict[str, Any] | None:
    if not isinstance(plan, Mapping):
        return None
    selected = [str(name) for name in (plan.get("selected") or []) if name]
    return {
        "selected": selected,
        "min_agents": plan.get("min_agents"),
        "max_agents": plan.get("max_agents"),
        "preferred": plan.get("preferred_agent") or plan.get("preferred"),
        "fallback": [str(name) for name in
                     (plan.get("fallback_agents") or plan.get("fallback") or [])
                     if name],
        "source": str(plan.get("source") or ""),
    }


def _attempt(row: Mapping[str, Any]) -> Dict[str, str]:
    agent = str(row.get("agent") or row.get("harness") or row.get("id") or "")
    outcome = row.get("outcome") or row.get("status")
    if not outcome and "ok" in row:
        outcome = "ok" if row.get("ok") else "failed"
    detail = row.get("detail") or row.get("reason") or row.get("error") or ""
    return {"agent": agent, "outcome": str(outcome or "recorded"),
            "detail": str(detail)}


def _result_attempts(data: Mapping[str, Any]) -> List[Dict[str, str]]:
    rows: List[Mapping[str, Any]] = []
    for key in ("agent_attempts", "attempts"):
        value = data.get(key)
        if isinstance(value, list):
            rows.extend(row for row in value if isinstance(row, Mapping))
    if not rows:
        stages = data.get("stages")
        if isinstance(stages, list):
            for stage in stages:
                if not isinstance(stage, Mapping):
                    continue
                value = stage.get("agent_attempts") or stage.get("attempts")
                if isinstance(value, list):
                    rows.extend(row for row in value if isinstance(row, Mapping))
    return [_attempt(row) for row in rows if _attempt(row)["agent"]]


def _last_run() -> Dict[str, Any] | None:
    """The newest run record's frozen plan and actual attempts (AG6)."""
    root = find_tasks_root()
    latest = latest_run(root)
    last = latest.get("last_run")
    if not isinstance(last, Mapping):
        return None
    task_id = str(last.get("task_id") or "")
    data: Dict[str, Any] = {}
    try:
        data = json.loads((Path(str(latest.get("root") or root)) / task_id /
                           "result.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        data = {}
    if not isinstance(data, Mapping):
        data = {}
    plan = data.get("agent_plan") or data.get("plan")
    if plan is None:
        stages = data.get("stages")
        if isinstance(stages, list):
            for stage in stages:
                if isinstance(stage, Mapping) and (stage.get("agent_plan") or stage.get("plan")):
                    plan = stage.get("agent_plan") or stage.get("plan")
                    break
    frozen = _frozen_plan(plan)
    attempts = _result_attempts(data)
    if not attempts:
        members = data.get("members")
        if isinstance(members, list):
            attempts = [_attempt(row) for row in members
                        if isinstance(row, Mapping) and
                        (row.get("harness") or row.get("agent"))]
    actual = [row["agent"] for row in attempts if row["agent"]]
    seen: List[str] = []
    for name in actual:
        if name not in seen:
            seen.append(name)
    planned = list((frozen or {}).get("selected") or [])
    return {
        "task_id": task_id,
        "updated_at": last.get("updated_at"),
        "mode": str(data.get("mode") or ""),
        "status": str(data.get("status") or last.get("status") or ""),
        "plan_available": frozen is not None,
        "planned": frozen,
        "actual": {"attempts": attempts, "agents": seen, "count": len(attempts)},
        "match": {
            "identical": bool(frozen) and planned == seen,
            "missing": [name for name in planned if name not in seen],
            "extra": [name for name in seen if name not in planned],
        },
    }


def _route_snapshot(config: Mapping[str, Any]) -> tuple[Dict[str, Any], str]:
    """The harness route table the Agents page shows beside role slots.

    No provider route carries a key value; the rows carry provider id, model,
    bound/schedulable state and last error only. A route read failure is
    returned as a sentence and never hides the plan editor.
    """
    try:
        try:
            from gui.backend.providers_routes import route_rows
        except ImportError:  # pragma: no cover - package layout drift
            from providers_routes import route_rows  # type: ignore

        return dict(route_rows(config=config)), ""
    except Exception as exc:  # noqa: BLE001 - a route read must not break the editor
        return {}, "%s: %s" % (type(exc).__name__, exc)


def h_agent_plan_get(_body):
    config = _config()
    roster, eligible = _snapshot(config)
    routes, routes_error = _route_snapshot(config)
    return _ok({
        "roster": roster,
        "schedulable": eligible,
        "modes": plans_for_modes(config, roster=ROSTER,
                                 eligible=eligible),
        "routes": routes,
        "routes_error": routes_error,
        "last_run": _last_run(),
    })


def h_agent_plan_post(body):
    payload = body if isinstance(body, Mapping) else {}
    if not isinstance(body, Mapping):
        return _bad({"plan": "a JSON object is required"})
    mode = str(payload.get("mode") or "")
    if not mode:
        return _bad({"mode": "mode is required"})

    config = _config()
    roster, eligible = _snapshot(config)
    try:
        from adverge.modes.aliases import normalize_mode

        canonical = str(normalize_mode(mode))
        from adverge.modes.registry import PORTED_MODES

        if canonical not in PORTED_MODES:
            raise PlanError("unknown_mode", {"mode": "unknown or unported mode %r" % canonical})
        if payload.get("reset") is True:
            mode_block: Dict[str, Any] = {}
            plan = resolve_plan(canonical, config, roster=ROSTER, eligible=eligible)
        else:
            mode_block, plan = validate_plan_payload(
                canonical, payload, roster=ROSTER, eligible=eligible)
    except PlanError as exc:
        return _bad(exc.fields, exc.code)

    try:
        result = write_mode_plan(canonical, mode_block)
    except ConfigError as exc:
        return _refusal(exc)

    saved = _config()
    # Re-resolve after the write so the response is the plan the next run reads,
    # not an echo of the request. The writer's own cache refresh is explicit.
    try:
        from adverge.config.loader import load_global_config

        saved = load_global_config(force_reload=True) or saved
    except Exception:  # noqa: BLE001 - the write already succeeded; the echo may be stale
        pass
    plan = resolve_plan(canonical, saved, roster=ROSTER, eligible=eligible)
    return _ok({
        "mode": canonical,
        "plan": plan,
        "saved": True,
        "unchanged": bool(result.get("unchanged")),
        "config_path": result.get("config_path"),
        "receipt": result.get("receipt"),
    })


ROUTES_EXTENSION = {
    "agent-plan": {"method": "GET", "path": "/api/v3/agent-plan",
                   "handler": h_agent_plan_get},
    "agent-plan/save": {"method": "POST", "path": "/api/v3/agent-plan",
                        "handler": h_agent_plan_post},
}
