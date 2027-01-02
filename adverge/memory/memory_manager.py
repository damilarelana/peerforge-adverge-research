"""Memory optimization primitives (PART 268).

Absolute path:
    /opt/peerforge

MemoryBudget, RetentionPolicy, CompactionIndex with explicit failure modes.
run_maintenance(config) implements retention deletion list. Stdlib only.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MemoryBudget:
    """Byte budget; consume is fail-closed."""

    cap_bytes: int
    used_bytes: int = 0

    def consume(self, n: int) -> dict:
        """Consume n bytes; explicit overdraw without mutation."""
        if not isinstance(n, int) or n < 0:
            raise ValueError("n must be a non-negative int")
        if self.used_bytes + n > self.cap_bytes:
            return {"ok": False, "error": "memory_budget_overdraw"}
        self.used_bytes += n
        return {"ok": True, "used_bytes": self.used_bytes}


@dataclass
class RetentionPolicy:
    """Retention in days per kind; unknown kind defaults to 30."""

    days_by_kind: dict = field(default_factory=lambda: {"experiment": 90, "research": 30})

    def days_for(self, kind: str) -> int:
        """Return retention days; explicit on bad input."""
        if not isinstance(kind, str) or not kind:
            raise ValueError("kind must be a non-empty string")
        return int(self.days_by_kind.get(kind, 30))


@dataclass
class CompactionIndex:
    """Indexed action-space compaction registry."""

    entries: dict = field(default_factory=dict)

    def upsert(self, key: str, value: str) -> dict:
        """Insert or replace entry; explicit result."""
        if not key or not isinstance(value, str):
            raise ValueError("invalid compaction entry")
        self.entries[key] = value
        return {"ok": True, "size": len(self.entries)}


def run_maintenance(config: dict, now_day: int, items: list[dict]) -> dict:
    """Compute deletion list per retention; returns kept and expired ids."""
    if not isinstance(config, dict) or not isinstance(items, list):
        raise ValueError("config must be dict and items must be list")
    policy = RetentionPolicy(config.get("retention_days", {"experiment": 90, "research": 30}))
    kept, expired = [], []
    for item in items:
        age = now_day - int(item.get("created_day", now_day))
        if age > policy.days_for(str(item.get("kind", "research"))):
            expired.append(item.get("id"))
        else:
            kept.append(item.get("id"))
    return {"ok": True, "kept": kept, "expired": expired}
