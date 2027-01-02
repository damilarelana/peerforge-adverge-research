"""RCH verification bridge (PART 278). Routes for tirx summary/history.

Absolute path:
    /opt/peerforge

Stdlib only. Route table is explicit; unknown route returns error mapping.
"""

from __future__ import annotations

ROUTES = ("/tirx/summary/latest-task", "/tirx/history")


def route(path: str, store: dict) -> dict:
    """Serve RCH route from store; explicit errors."""
    if path not in ROUTES:
        return {"ok": False, "error": "unknown_route", "path": path}
    if not isinstance(store, dict):
        return {"ok": False, "error": "bad_store"}
    if path == "/tirx/summary/latest-task":
        latest = store.get("latest_task")
        if latest is None:
            return {"ok": False, "error": "no_tasks"}
        return {"ok": True, "task": latest}
    history = store.get("history", [])
    return {"ok": True, "history": list(history) if isinstance(history, list) else []}
