"""Hermetic spawn guard (PART 264). Spawn inherits service-held direction.

Absolute path:
    /opt/peerforge

Stdlib only. Spawn is denied when direction record is invalid.
"""

from __future__ import annotations

from .direction_contract import check_immutable


def authorize_spawn(record: dict, attempted_direction: str) -> dict:
    """Authorize worker spawn under immutable direction contract."""
    result = check_immutable(record, attempted_direction)
    if not result.get("ok"):
        return {"ok": False, "error": result.get("error", "spawn_denied")}
    return {"ok": True, "direction": result["direction"], "hermetic": True}
