#!/usr/bin/env python3
"""Activation-matrix and membership API for the stdlib router (PART 317 §317.9).

`gui/backend/main.py` is a stdlib-only router: every route is a handler that
takes a parsed JSON body (or None) and returns `(status, payload)`. This module
supplies the matrix, health and membership routes in that shape and exports
`ROUTES_EXTENSION`, which `main.py` merges into `ROUTES` at import time.

Contract notes, each a deliberate choice:

* **No path parameters.** The router matches `(method, exact path)`, so anything
  that needs an argument is a POST body. `/api/v3/membership/state` takes
  `{"task_id": ...}` rather than embedding an id in the path, and the same
  handler works behind any router that hands it a dict.
* **Matrix edits are configuration edits.** Each mutation loads
  `adverge/config.json`, replaces only the `agent_matrix` block, and writes
  atomically. A reader of any other section sees no change.
* **Health never returns a boolean where an axis is known.** `/agents/health`
  keeps its legacy `{harness: bool}` shape; the axis detail is a separate route.
* **No secrets.** Provider records are read for ids only; `api_key_env` is a
  variable *name* and is returned, an API key value never is.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from adverge.health import composite
from adverge.health.circuit_registry import get_circuit
from adverge.matrix.cells import (
    ROSTER,
    MatrixState,
    freeze_at_dispatch,
)
from adverge.membership import store as membership
from adverge.membership.policy import LossPolicy, policy_from_session


def _ok(payload: dict) -> tuple:
    return 200, {"status": 200, "payload": payload}


def _bad(fields, reason: str = "validation_failed") -> tuple:
    return 400, {"status": 400, "error": reason, "fields": list(fields)}


def _missing(ident: str) -> tuple:
    return 404, {"status": 404, "error": "not_found", "fields": [ident]}


def _conflict(reason: str) -> tuple:
    return 409, {"status": 409, "error": reason}


def _config() -> dict:
    from adverge.config.loader import load_global_config

    return load_global_config() or {}


def _state() -> MatrixState:
    return MatrixState.from_config(_config())


def _runtime(store: membership.MembershipStore, circuit) -> dict:
    from adverge.membership.hook import runtime_view

    return runtime_view(store, circuit)


def _task_store(task_id: str) -> Optional[membership.MembershipStore]:
    task_dir = Path("tasks") / str(task_id)
    if not task_dir.exists():
        return None
    store = membership.MembershipStore(task_dir, str(task_id)).load()
    return store


# ── matrix ────────────────────────────────────────────────────────────────
def h_matrix(body):
    """The matrix as the operator sees it: every cell, its layer, its reason."""
    state = _state()
    circuit = get_circuit(_config())
    workflow = str((body or {}).get("workflow") or "default")
    runtime = {}
    task_id = (body or {}).get("task_id")
    if task_id:
        store = _task_store(task_id)
        if store is not None and store.frozen:
            runtime = _runtime(store, circuit)
    rows = [r.to_dict() for r in state.inventory(workflow, runtime)]
    schedulable = [r.harness for r in state.effective(workflow, runtime) if r.eligible]
    # Provider records, ids only: the editor needs the list to offer a binding,
    # and a key value is never part of this payload (INV-5516).
    #
    # The records live on the provider seam (`provider_records.json`), not in
    # `adverge/config.json`; reading only `routing_overrides.providers` left the
    # editor with an empty list and every already-bound cell rendering as
    # "— none —" (measured on /settings#matrix-config, 2026-11-23). Merge both
    # sources, seam wins, and keep the payload to id/provider/model.
    provider_by_id: dict[str, dict] = {}
    for record in (((_config().get("routing_overrides") or {})
                    .get("providers")) or []):
        if isinstance(record, dict) and record.get("id"):
            provider_by_id[str(record["id"])] = record
    try:
        from adverge.routing import provider_store

        for record in provider_store.effective_records():
            if isinstance(record, dict) and record.get("id"):
                provider_by_id[str(record["id"])] = record
    except Exception:  # noqa: BLE001 - a store that cannot be read is not a crash
        pass
    providers = [{"id": ident, "provider": record.get("provider"),
                  "model": record.get("model")}
                 for ident, record in sorted(provider_by_id.items())]
    return _ok({"mode": state.mode(), "revision": state.revision,
                "roster": list(ROSTER), "workflow": workflow,
                "cells": rows, "schedulable": schedulable,
                "providers": providers,
                "summary": state.summary(workflow, runtime)})


def _mutate(body, fn):
    harness = str((body or {}).get("harness") or "")
    if not harness:
        return _bad(["harness"], "harness_required")
    state = _state()
    try:
        cell = fn(state, harness, body or {})
    except ValueError as exc:
        return _bad(["harness"], str(exc))
    except KeyError as exc:
        return _missing(str(exc))
    state.save()
    return _ok({"cell": cell.to_dict(), "revision": state.revision,
                "mode": state.mode()})


def h_assign(body):
    return _mutate(body, lambda state, harness, b: state.assign(harness, b.get("llm")))


def h_unassign(body):
    return _mutate(body, lambda state, harness, b: state.unassign(harness))


def h_enable(body):
    """The switch. A legacy cell that has never been materialised is created
    first: refusing with 404 made the only usable control on a fresh matrix
    look broken, while the same gesture on a configured cell worked."""
    payload = body or {}
    harness = str(payload.get("harness") or "")
    if not harness:
        return _bad(["harness"], "harness_required")
    enabled = bool(payload.get("enabled", True))
    state = _state()
    if state.cell(harness) is None:
        try:
            state.add_harness(harness)
        except ValueError as exc:
            return _bad(["harness"], str(exc))
    try:
        cell = state.set_enabled(harness, enabled)
    except KeyError as exc:
        return _missing(str(exc))
    state.save()
    return _ok({"cell": cell.to_dict(), "revision": state.revision,
                "mode": state.mode()})


def h_add(body):
    return _mutate(body, lambda state, harness, b: state.add_harness(harness, b.get("llm")))


def h_remove(body):
    harness = str((body or {}).get("harness") or "")
    if not harness:
        return _bad(["harness"], "harness_required")
    state = _state()
    if not state.remove_harness(harness):
        return _missing(harness)
    state.save()
    return _ok({"removed": harness, "revision": state.revision, "mode": state.mode()})


def h_matrix_seed(body):
    """Explicit operator action: assign blank cells from harness mappings.

    Existing operator assignments are preserved unless ``overwrite`` is true.
    Mismatched/disabled mappings are reported, never silently substituted.
    """
    payload = body or {}
    overwrite = bool(payload.get("overwrite", False))
    try:
        from adverge.routing import provider_store
        mappings = provider_store.load_mappings()
    except Exception as exc:  # noqa: BLE001 - unreadable mapping is a refusal
        return _conflict("mapping_store_unavailable: %s" % exc)
    state = _state()
    assigned: list = []
    skipped: dict = {}
    for harness in ROSTER:
        route = mappings.get(harness)
        if not isinstance(route, dict):
            skipped[harness] = "harness_unmapped"
            continue
        if route.get("enabled", True) is False:
            skipped[harness] = "harness_disabled"
            continue
        problems = provider_store.mapping_problems(harness)
        if problems:
            skipped[harness] = "route_unavailable: " + "; ".join(problems)
            continue
        existing = state.cell(harness)
        if existing is not None and existing.assigned and not overwrite:
            skipped[harness] = "already_assigned"
            continue
        provider_id = str(route.get("provider_id") or "").strip()
        if not provider_id:
            skipped[harness] = "provider_unbound"
            continue
        try:
            state.assign(harness, provider_id)
        except ValueError as exc:
            skipped[harness] = str(exc)
            continue
        assigned.append(harness)
    if assigned:
        state.save()
    return _ok({"assigned": assigned, "skipped": skipped,
                "revision": state.revision, "mode": state.mode()})


def h_workflow(body):
    """Membership: add, remove (drain), remove-now, or activate one cell."""
    payload = body or {}
    workflow = str(payload.get("workflow") or "default")
    harness = str(payload.get("harness") or "")
    action = str(payload.get("action") or "add")
    if not harness:
        return _bad(["harness"], "harness_required")
    if action not in ("add", "remove", "remove_now", "activate"):
        return _bad(["action"], "action_must_be_add_remove_remove_now_or_activate")
    state = _state()
    try:
        if action == "add":
            result = state.add_member(workflow, harness)
        elif action == "remove":
            result = state.remove_member(workflow, harness, mode="drain")
        elif action == "remove_now":
            result = state.remove_member(workflow, harness, mode="now")
        else:
            result = state.set_member(workflow, harness, "active")
    except ValueError as exc:
        return _bad(["harness"], str(exc))
    state.save()
    return _ok({"workflow": workflow, "harness": harness, "state": result,
                "revision": state.revision})


# ── health ────────────────────────────────────────────────────────────────
def h_health_axes(body):
    """Per-axis health plus the composite. Never collapses the two axes."""
    config = _config()
    circuit = get_circuit(config)
    state = MatrixState.from_config(config)
    workflow = str((body or {}).get("workflow") or "default")
    runtime = {}
    task_id = (body or {}).get("task_id")
    store = _task_store(task_id) if task_id else None
    if store is not None and store.frozen:
        runtime = _runtime(store, circuit)
    rows = state.effective(workflow, runtime)
    policy = LossPolicy.from_config(config, (body or {}).get("mode") or "swarm_convergence")
    health = composite.from_resolutions(
        [dict(r.to_dict(), harness_ok=r.harness_ok, llm_ok=r.llm_ok) for r in rows],
        floor=policy.quorum_floor)
    return _ok({"health": health,
                "cells": [r.to_dict() for r in rows],
                "llms": circuit.snapshot(),
                "workflow": workflow,
                "revision": state.revision,
                "mode": state.mode()})


# ── membership ────────────────────────────────────────────────────────────
def h_state(body):
    task_id = str((body or {}).get("task_id") or "")
    if not task_id:
        return _bad(["task_id"], "task_id_required")
    store = _task_store(task_id)
    if store is None:
        return _missing(task_id)
    return _ok({"task_id": task_id, "summary": store.summary(),
                "members": [m.to_dict() for m in store.members()],
                "durable": sorted(membership.load_withdrawals())})


def h_withdraw(body):
    payload = body or {}
    task_id = str(payload.get("task_id") or "")
    harness = str(payload.get("harness") or "")
    if not task_id or not harness:
        return _bad([k for k, v in (("task_id", task_id), ("harness", harness)) if not v],
                    "task_id_and_harness_required")
    store = _task_store(task_id)
    if store is None:
        return _missing(task_id)
    if store.find(harness) is None:
        return _missing(harness)
    scope = str(payload.get("scope") or membership.SCOPE_RUN)
    mode = str(payload.get("mode") or "drain")
    member = store.withdraw(harness, str(payload.get("reason") or "operator_request"),
                            scope=scope, mode=mode)
    if scope == membership.SCOPE_GLOBAL:
        membership.save_withdrawal(harness, str(payload.get("reason") or "operator_request"))
    return _ok({"harness": harness, "state": member.state, "cause": member.cause,
                "scope": scope})


def h_restore(body):
    payload = body or {}
    task_id = str(payload.get("task_id") or "")
    harness = str(payload.get("harness") or "")
    if not task_id or not harness:
        return _bad(["task_id", "harness"], "task_id_and_harness_required")
    store = _task_store(task_id)
    if store is None:
        return _missing(task_id)
    member = store.restore(harness)
    cleared = membership.clear_withdrawal(harness)
    return _ok({"harness": harness, "state": member.state, "durable_cleared": cleared})


def h_withdrawals(body):
    return _ok({"withdrawals": membership.load_withdrawals()})


def h_withdraw_durable(body):
    payload = body or {}
    harness = str(payload.get("harness") or "")
    if not harness:
        return _bad(["harness"], "harness_required")
    record = membership.save_withdrawal(harness,
                                        str(payload.get("reason") or "operator_request"))
    return _ok({"harness": harness, "withdrawal": record})


def h_clear_durable(body):
    harness = str((body or {}).get("harness") or "")
    if not harness:
        return _bad(["harness"], "harness_required")
    if not membership.clear_withdrawal(harness):
        return _missing(harness)
    return _ok({"harness": harness, "cleared": True})


def h_decision(body):
    """continue | pause | abort, recorded once and applied to the pool."""
    payload = body or {}
    task_id = str(payload.get("task_id") or "")
    action = str(payload.get("action") or "")
    if not task_id:
        return _bad(["task_id"], "task_id_required")
    if action not in ("continue", "pause", "abort"):
        return _bad(["action"], "action_must_be_continue_pause_or_abort")
    store = _task_store(task_id)
    if store is None:
        return _missing(task_id)
    if action == "pause":
        store.pause_all("operator_pause")
    elif action == "continue":
        store.resume_all()
    record = membership.record_decision(Path("tasks") / task_id, task_id, action)
    return _ok({"task_id": task_id, "action": action, "status": "recorded",
                "record": record, "summary": store.summary()})


def h_hold(body):
    """The hold record, so a GUI can show why a run is waiting without guessing."""
    from adverge.membership.hook import read_blocked

    task_id = str((body or {}).get("task_id") or "")
    if not task_id:
        return _bad(["task_id"], "task_id_required")
    held = read_blocked(Path("tasks") / task_id)
    return _ok({"task_id": task_id, "held": held is not None, "hold": held})


def h_activation(body):
    """Freeze (or re-read) the activation snapshot for a task, without spawning."""
    payload = body or {}
    task_id = str(payload.get("task_id") or "")
    if not task_id:
        return _bad(["task_id"], "task_id_required")
    task_dir = Path("tasks") / task_id
    if not task_dir.exists():
        return _missing(task_id)
    snapshot = freeze_at_dispatch(task_dir, _config(), dict(payload, task_id=task_id))
    return _ok(snapshot)


ROUTES_EXTENSION = {
    "agents/matrix": {"method": "POST", "path": "/api/v3/agents/matrix",
                      "handler": h_matrix},
    "agents/matrix/assign": {"method": "POST", "path": "/api/v3/agents/matrix/assign",
                             "handler": h_assign},
    "agents/matrix/unassign": {"method": "POST", "path": "/api/v3/agents/matrix/unassign",
                               "handler": h_unassign},
    "agents/matrix/enable": {"method": "POST", "path": "/api/v3/agents/matrix/enable",
                             "handler": h_enable},
    "agents/matrix/add": {"method": "POST", "path": "/api/v3/agents/matrix/add",
                          "handler": h_add},
    "agents/matrix/remove": {"method": "POST", "path": "/api/v3/agents/matrix/remove",
                             "handler": h_remove},
    "agents/matrix/seed": {"method": "POST", "path": "/api/v3/agents/matrix/seed",
                           "handler": h_matrix_seed},
    "workflows/members": {"method": "POST", "path": "/api/v3/workflows/members",
                          "handler": h_workflow},
    "agents/health/axes": {"method": "POST", "path": "/api/v3/agents/health/axes",
                           "handler": h_health_axes},
    "agents/activation": {"method": "POST", "path": "/api/v3/agents/activation",
                          "handler": h_activation},
    "membership/state": {"method": "POST", "path": "/api/v3/membership/state",
                         "handler": h_state},
    "membership/withdraw": {"method": "POST", "path": "/api/v3/membership/withdraw",
                            "handler": h_withdraw},
    "membership/restore": {"method": "POST", "path": "/api/v3/membership/restore",
                           "handler": h_restore},
    "membership/withdrawals": {"method": "POST",
                               "path": "/api/v3/membership/withdrawals",
                               "handler": h_withdrawals},
    "membership/withdrawals/add": {"method": "POST",
                                   "path": "/api/v3/membership/withdrawals/add",
                                   "handler": h_withdraw_durable},
    "membership/withdrawals/clear": {"method": "POST",
                                     "path": "/api/v3/membership/withdrawals/clear",
                                     "handler": h_clear_durable},
    "membership/decision": {"method": "POST", "path": "/api/v3/membership/decision",
                            "handler": h_decision},
    "membership/hold": {"method": "POST", "path": "/api/v3/membership/hold",
                        "handler": h_hold},
}
