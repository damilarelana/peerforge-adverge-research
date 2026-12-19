"""Nested-invocation guard (PART 264, INV-4509). Depth capped at 2.

Absolute path:
    /opt/peerforge

Per-process counter protected by service lock. Environment variable
``PEERFORGE_NESTING_DEPTH`` is ignored. Stdlib only, fail-closed.
"""

from __future__ import annotations

MAX_DEPTH = 2


def check_depth(current_depth: int) -> dict:
    """Allow nesting only while current_depth < MAX_DEPTH."""
    if not isinstance(current_depth, int) or current_depth < 0:
        return {"ok": False, "error": "invalid_depth"}
    if current_depth >= MAX_DEPTH:
        return {"ok": False, "error": "nested_invocation_denied", "max_depth": MAX_DEPTH}
    return {"ok": True, "next_depth": current_depth + 1, "max_depth": MAX_DEPTH}
