"""Host-integration direction contract (PART 264, INV-4506, INV-4507).

Absolute path:
    /opt/peerforge

Every task records immutable ``invocation_direction`` at creation:
``orchestrator`` (PeerForge owns AC loop) or ``plugin`` (host owns loop,
PeerForge best-effort). Plugin mode requires explicit acknowledgment and
prints best-effort banner. Service-held state is authoritative; environment
variables are never trusted for direction decisions.

Stdlib only. Fail-closed. No agent names referenced.
"""

from __future__ import annotations

VALID_DIRECTIONS = ("orchestrator", "plugin")
PLUGIN_BANNER = "PLUGIN-MODE: workflow guarantees are best-effort."


def create_task_record(task_id: str, direction: str, plugin_ack: bool = False) -> dict:
    """Create immutable task direction record; errors are explicit."""
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("task_id must be a non-empty string")
    if direction not in VALID_DIRECTIONS:
        raise ValueError("invocation_direction must be one of %s" % (VALID_DIRECTIONS,))
    if direction == "plugin" and plugin_ack is not True:
        raise ValueError("plugin mode refuses to start unless plugin_mode_acknowledges_best_effort is true")
    return {
        "task_id": task_id,
        "invocation_direction": direction,
        "plugin_mode_acknowledges_best_effort": bool(plugin_ack) if direction == "plugin" else False,
        "banner": PLUGIN_BANNER if direction == "plugin" else "",
        "immutable": True,
    }


def check_immutable(record: dict, attempted_direction: str) -> dict:
    """Enforce immutability; returns ok dict or explicit denial."""
    if not isinstance(record, dict) or "invocation_direction" not in record:
        return {"ok": False, "error": "invalid_task_record"}
    if attempted_direction != record["invocation_direction"]:
        return {"ok": False, "error": "direction_immutable", "expected": record["invocation_direction"]}
    return {"ok": True, "direction": record["invocation_direction"]}
