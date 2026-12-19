"""Capacity lock (PART 264, INV-4508). Service-held lock is authoritative.

Absolute path:
    /opt/peerforge

``max_concurrent_agents`` default 4. Service-held ``capacity.lock`` state
is authoritative, not environment variables. Missing lock file falls back
to ``PEERFORGE_GLOBAL_MAX_CONCURRENCY`` with audit event
``capacity_lock_missing``. Stdlib only, fail-closed.
"""

from __future__ import annotations

import os

DEFAULT_MAX_CONCURRENT = 4


def resolve_capacity(lock_count: int | None) -> dict:
    """Resolve effective capacity; lock value wins when present."""
    if lock_count is None:
        fallback_raw = os.environ.get("PEERFORGE_GLOBAL_MAX_CONCURRENCY", "")
        try:
            fallback = int(fallback_raw) if fallback_raw.strip() else DEFAULT_MAX_CONCURRENT
        except ValueError:
            fallback = DEFAULT_MAX_CONCURRENT
        if fallback < 1 or fallback > 4:
            fallback = DEFAULT_MAX_CONCURRENT
        return {"max_concurrent_agents": fallback, "source": "fallback", "audit": "capacity_lock_missing"}
    if not isinstance(lock_count, int) or lock_count < 1 or lock_count > 4:
        raise ValueError("capacity lock must be int in [1, 4]")
    return {"max_concurrent_agents": lock_count, "source": "capacity.lock", "audit": ""}


def can_admit(active: int, capacity: int) -> bool:
    """Return True only when active < capacity; explicit on bad input."""
    if not isinstance(active, int) or not isinstance(capacity, int):
        raise ValueError("active and capacity must be ints")
    if active < 0 or capacity < 1:
        return False
    return active < capacity
