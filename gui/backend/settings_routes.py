#!/usr/bin/env python3
"""Settings route for the stdlib GUI router (PART 323 §323.8).

One read, one path. The page needs the effective configuration and the file it
came from; it does not get a write path for a *key*, because a write without a
schema check, a receipt and a rollback is a way to lose a working configuration.
PART 325 gave provider records exactly those three, in their own module, and this
route says so in `reason` rather than implying the whole file is untouchable.

The file is read on every request rather than cached: an operator who edited
`adverge/config.json` in another window expects a reload to show the change, and
a process-lifetime cache would show the old values until the server restarted.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def config_path() -> Path:
    """The file the page reports. Resolved per request, so ADVERGE_CONFIG (the
    packaged state copy) is honoured without a stale import-time constant."""
    from adverge.config.loader import default_config_path

    return default_config_path()


def _ok(payload: dict) -> tuple[int, dict]:
    return 200, {"status": 200, "payload": payload}


def h_settings_config(_body):
    """Return the effective configuration, read-only.

    `editable` is part of the payload, not an omission: the page states that it
    cannot write, and a UI that has to infer that from a missing control would
    eventually grow a control that does nothing.
    """
    target = config_path()
    if not target.exists():
        return 200, {"status": 200, "payload": {
            "path": str(target), "values": {}, "editable": False,
            "reason": "configuration file not found; nothing is shown rather than defaults"}}
    try:
        values = json.loads(target.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        return 200, {"status": 200, "payload": {
            "path": str(target), "values": {}, "editable": False,
            "reason": "configuration file is not valid JSON: %s" % exc}}
    if not isinstance(values, dict):
        return 200, {"status": 200, "payload": {
            "path": str(target), "values": {}, "editable": False,
            "reason": "configuration file is not a JSON object"}}
    return _ok({
        "path": str(target),
        "values": values,
        # A *key* is still read-only. PART 325 added a writer for one block
        # (`routing_overrides.providers` through /api/v3/providers/records) with
        # the schema check, receipt and rollback a key edit does not have; the
        # reason must name that difference, because a page that says "nothing can
        # be written" while a form below it writes is a page that lies.
        "editable": False,
        "reason": ("a key is read-only in this build: no schema check, no receipt and "
                   "no rollback exist for a key write. Provider records are written "
                   "through /api/v3/providers/records, which has all three."),
    })


def _workspace_payload() -> dict:
    """The active workspace binding, or an explicit error naming the path.

    A broken ``workspace.json`` is reported as ``mode: "error"`` with the
    resolver's message; it is never rendered as if the app had fallen back to
    user data.
    """
    from adverge.paths import state_location
    from adverge.workspace import (
        MARKER_NAME, WorkspaceError, config_path, resolve_workspace,
    )

    cfg = config_path()
    try:
        resolution = resolve_workspace()
    except WorkspaceError as exc:
        return {
            "mode": "error",
            "source": "config",
            "design_workspace": None,
            "active_path": None,
            "config_path": str(cfg),
            "marker": MARKER_NAME,
            "badge": "Workspace error",
            "error": str(exc),
            "path": exc.path,
        }
    if resolution.mode == "design":
        active_path = str(resolution.design_workspace)
    else:
        from adverge.config.loader import load_global_config
        from adverge.references.curated import shelf_root_for
        try:
            active_path = str(shelf_root_for(load_global_config() or {}))
        except WorkspaceError as exc:
            active_path = str(state_location("references"))
            error = str(exc)
            return {
                **resolution.as_dict(),
                "active_path": active_path,
                "marker": MARKER_NAME,
                "badge": "Workspace error",
                "error": error,
                "path": exc.path,
            }
    return {
        **resolution.as_dict(),
        "active_path": active_path,
        "marker": MARKER_NAME,
        "badge": "Local workspace" if resolution.mode == "design" else "User data",
        "error": None,
    }


def h_settings_workspace(_body):
    """GET /api/v3/settings/workspace — active mode, exact path and badge."""
    return _ok(_workspace_payload())


def h_settings_workspace_open(body):
    """Validate a design workspace path and persist mode=design atomically."""
    from adverge.workspace import WorkspaceError, write_config

    raw = body.get("path") if isinstance(body, dict) else None
    if not isinstance(raw, str) or not raw.strip():
        return 400, {"status": 400, "error": "validation_failed",
                     "fields": ["path"], "reason": "path is required"}
    try:
        write_config("design", raw)
    except WorkspaceError as exc:
        return 400, {"status": 400, "error": "invalid_workspace",
                     "fields": ["path"], "reason": str(exc),
                     "path": exc.path}
    payload = _workspace_payload()
    payload["saved"] = True
    return _ok(payload)


def h_settings_workspace_use_user(_body):
    """Switch to user mode; the corpus on disk is untouched."""
    from adverge.workspace import WorkspaceError, write_config

    try:
        write_config("user")
    except WorkspaceError as exc:
        return 400, {"status": 400, "error": "workspace_write_failed",
                     "reason": str(exc), "path": exc.path}
    payload = _workspace_payload()
    payload["saved"] = True
    return _ok(payload)


ROUTES_EXTENSION = {
    "settings/config": {"method": "GET", "path": "/api/v3/settings/config",
                        "handler": h_settings_config},
    "settings/workspace": {"method": "GET", "path": "/api/v3/settings/workspace",
                           "handler": h_settings_workspace},
    "settings/workspace/open": {
        "method": "POST", "path": "/api/v3/settings/workspace/open",
        "handler": h_settings_workspace_open},
    "settings/workspace/use-user": {
        "method": "POST", "path": "/api/v3/settings/workspace/use-user",
        "handler": h_settings_workspace_use_user},
}
