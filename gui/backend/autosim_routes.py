#!/usr/bin/env python3
"""Program discovery: the console's four calls to the AutoSim broker.

AutoSim is a local program-synthesis loop (``@sakana-ai/autosim``) whose runtime
this repository does not vendor, install or download. A broker process owns it
and the console talks to that broker over loopback:

    GET  /api/v3/autosim/status     is a broker reachable and ready? + the runs
    POST /api/v3/autosim/discover   start one search (app, dataset, iterations)
    POST /api/v3/autosim/viewer     start or stop the warmed viewer for a run
    POST /api/v3/autosim/handoff    write a completed run as a Library task

Four rules:

1. **No auto-run.** ``GET`` never starts a search; only ``POST /discover`` does,
   and only when the operator pressed the button.
2. **No path from the browser.** The form sends an application *name*; the name
   resolves under the configured apps root and the resolved path is re-checked
   against that root. A separator, ``..`` or a symlinked escape is refused.
3. **No token in any payload.** The token is read by the backend and sent to the
   broker in a header; the page learns the *path* and the broker URL only.
4. **Fail closed and name the gap.** Without a token, a broker or a runtime the
   card says which one is missing and where the operator path is documented.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple

from adverge import autosim_client

DOC = autosim_client.DOC


def _ok(payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    return 200, {"status": 200, "payload": payload}


def _created(payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    return 201, {"status": 201, "payload": payload}


def _error(status: int, code: str, reason: str,
           **fields: Any) -> Tuple[int, Dict[str, Any]]:
    body: Dict[str, Any] = {"status": status, "error": code, "reason": reason,
                            "operator_path": DOC}
    body.update({key: value for key, value in fields.items() if value is not None})
    return status, body


def _body(body: Any) -> Mapping[str, Any]:
    return body if isinstance(body, Mapping) else {}


def _tasks_root() -> Path:
    """The one tasks root the Library reads (`session.tasks_root`)."""
    from adverge.retrieval.session import tasks_root

    return Path(tasks_root())


def _workflow_provider() -> str:
    """The provider the workflow binds to ``pi`` — what ``inherit`` follows."""
    try:
        from gui.backend.providers_routes import provider_status

        for row in (provider_status().get("harnesses") or []):
            if row.get("harness") == "pi":
                return str(row.get("llm") or "")
    except Exception:  # noqa: BLE001 - a status read must not blank the page
        return ""
    return ""


def _agent_view() -> Dict[str, Any]:
    pin = autosim_client.agent_pin()
    resolved = autosim_client.resolve_agent(pin, workflow_provider=_workflow_provider())
    try:
        from adverge.routing import provider_store

        records = provider_store.view_effective_records()
    except Exception:  # noqa: BLE001
        records = []
    return {"pin": pin, "resolved": resolved,
            "options": autosim_client.agent_options(records)}


def _state_dir() -> Optional[Path]:
    override = str(os.environ.get("ADVERGE_STATE_DIR", "") or "").strip()
    return Path(override).expanduser() if override else None


def h_status(_body: Any):
    """The Program discovery card's one read.

    Names, never values: the broker URL, which token file was read, the runtime
    version, the agent, the current viewer and the bounded run list.
    """
    try:
        view = autosim_client.availability()
    except Exception as exc:  # noqa: BLE001 - a page read must not blank the page
        return _ok({"available": False, "ready": False, "runs": [], "apps": [],
                    "reason": "the AutoSim availability probe failed: %s" % exc,
                    "operator_path": DOC, "missing": ["broker"]})
    try:
        roots = autosim_client.apps_roots(state_dir=_state_dir())
        rows = autosim_client.apps(roots)
    except Exception:  # noqa: BLE001 - an unreadable root is "no apps"
        rows = []
    view["apps"] = [{"name": row["name"], "path": row["path"]} for row in rows]
    view["apps_root"] = [str(root) for root in
                          autosim_client.apps_roots(state_dir=_state_dir())]
    view["limits"] = {"iterations": [1, autosim_client.MAX_ITERATIONS]}
    view.update(_agent_view())
    view["notes"] = [
        "A run uses the agent below: the workflow model when the pin is inherit.",
        "Nothing starts until you press Start discovery; this page never runs one on load.",
        "The viewer opens in a separate window; it is not framed by this console.",
    ]
    return _ok(view)


def h_discover(body: Any):
    """Start exactly one search. The browser sends a name, dataset and count."""
    data = _body(body)
    view = autosim_client.availability()
    if not view["available"] or not view["ready"]:
        return _error(503, "autosim_unavailable",
                      view["reason"] or "the AutoSim broker is not available",
                      missing=view["missing"], broker=view["broker"],
                      token_source=view["token_source"])
    roots = autosim_client.apps_roots(state_dir=_state_dir())
    name = str(data.get("app") or "").strip()
    try:
        app = autosim_client.resolve_app(name, roots)
    except ValueError as exc:
        return _error(400, "app_unknown", str(exc),
                      apps=[row["name"] for row in autosim_client.apps(roots)])
    dataset = str(data.get("dataset") or "").strip()
    if not dataset:
        return _error(400, "dataset_required",
                      "dataset is the AutoSim dataset id to model; it is not guessed")
    try:
        iterations = int(data.get("iterations", 2))
    except (TypeError, ValueError):
        return _error(400, "bad_iterations", "iterations must be an integer")
    if iterations < 1 or iterations > autosim_client.MAX_ITERATIONS:
        return _error(400, "bad_iterations",
                      "iterations must be between 1 and %d"
                      % autosim_client.MAX_ITERATIONS)
    agent_view = _agent_view()
    resolved = agent_view["resolved"]
    if not resolved.get("ok"):
        return _error(409, "agent_unresolved",
                      str(resolved.get("reason") or "no agent could be resolved"),
                      agent_source=resolved.get("source"))
    status, reply = autosim_client.start(None, app, dataset, iterations,
                                         agent=resolved["agent"])
    if status in (200, 201):
        return _created({"run_id": reply.get("id"), "status": reply.get("status"),
                         "app": name, "app_dir": str(app), "dataset": dataset,
                         "iterations": iterations, "kb": reply.get("kb"),
                         "agent": reply.get("agent") or resolved["agent"],
                         "agent_source": resolved["source"],
                         "started_at": reply.get("started_at")})
    return _error(status if status >= 400 else 502, "broker_refused",
                  str(reply.get("error") or "the broker refused the run"))


def h_viewer(body: Any):
    """Start or stop the warmed viewer. A read never does this."""
    data = _body(body)
    view = autosim_client.availability()
    if not view["available"]:
        return _error(503, "autosim_unavailable",
                      view["reason"] or "the AutoSim broker is not available",
                      missing=view["missing"], broker=view["broker"])
    run_id = str(data.get("run_id") or "").strip()
    if not run_id:
        return _error(400, "run_required", "run_id is required")
    action = str(data.get("action") or "start").strip().lower()
    status, reply = autosim_client.viewer(None, run_id, action)
    if status == 200:
        return _ok({"action": action, "url": reply.get("url"),
                    "run_dir": reply.get("run_dir")})
    return _error(status if status >= 400 else 502, "broker_refused",
                  str(reply.get("error") or "the broker refused the viewer request"))


def h_handoff(body: Any):
    """Write one completed run as a normal task; the Library then opens it."""
    data = _body(body)
    view = autosim_client.availability()
    if not view["available"]:
        return _error(503, "autosim_unavailable",
                      view["reason"] or "the AutoSim broker is not available",
                      missing=view["missing"], broker=view["broker"])
    run_id = str(data.get("run_id") or "").strip()
    if not run_id:
        return _error(400, "run_required", "run_id is required")
    try:
        root = _tasks_root()
    except Exception as exc:  # noqa: BLE001
        return _error(500, "tasks_root_unavailable", str(exc))
    status, reply = autosim_client.handoff(None, run_id, root)
    if status in (200, 201):
        return _created(reply)
    return _error(status if status >= 400 else 502, "handoff_refused",
                  str(reply.get("error") or "the run could not be handed off"),
                  task_id=reply.get("task_id"))


def h_agent(_body: Any):
    """The agent pin and the agent a run would use right now."""
    return _ok(_agent_view())


def _unknown_model(view: Dict[str, Any], provider: str, model: str) -> Optional[str]:
    """Why this model has no confirmed capability, or None when it has one."""
    for row in view.get("options") or []:
        if row.get("provider") == provider and row.get("model") == model:
            if not row.get("verified"):
                return "this model has never been probed"
            return None
    return "this model is not in any provider record"


def h_agent_save(body: Any):
    """Save the pin. Never touches provider records or the AC configuration."""
    data = _body(body)
    if str(data.get("mode") or "") == "model" and not data.get("allow_unverified"):
        why = _unknown_model(_agent_view(), str(data.get("provider") or ""),
                             str(data.get("model") or ""))
        if why:
            return _error(409, "unverified_model", why + "; tick Allow unverified models")
    try:
        pin = autosim_client.save_agent_pin({
            "mode": data.get("mode"),
            "provider": data.get("provider"),
            "model": data.get("model"),
            "allow_unverified": data.get("allow_unverified"),
        })
    except ValueError as exc:
        return _error(400, "bad_pin", str(exc))
    view = _agent_view()
    view["pin"] = pin
    return _ok(view)


ROUTES_EXTENSION = {
    "autosim/status": {
        "method": "GET", "path": "/api/v3/autosim/status", "handler": h_status,
    },
    "autosim/discover": {
        "method": "POST", "path": "/api/v3/autosim/discover",
        "handler": h_discover,
    },
    "autosim/viewer": {
        "method": "POST", "path": "/api/v3/autosim/viewer", "handler": h_viewer,
    },
    "autosim/agent": {
        "method": "GET", "path": "/api/v3/autosim/agent", "handler": h_agent,
    },
    "autosim/agent/save": {
        "method": "POST", "path": "/api/v3/autosim/agent",
        "handler": h_agent_save,
    },
    "autosim/handoff": {
        "method": "POST", "path": "/api/v3/autosim/handoff",
        "handler": h_handoff,
    },
}
