"""ReAct proposer wiring (PART 269). Enforces invocation direction.

Absolute path:
    /opt/peerforge

Stdlib only, fail-closed. Unknown action returns explicit error, never raises.
"""

from __future__ import annotations


def propose(action: str, direction: str) -> dict:
    """Propose wired action under direction contract."""
    if direction not in ("orchestrator", "plugin"):
        return {"ok": False, "error": "bad_direction"}
    if action not in ("lookup", "compose", "cite"):
        return {"ok": False, "error": "unknown_action", "action": action}
    return {"ok": True, "action": action, "direction": direction}
