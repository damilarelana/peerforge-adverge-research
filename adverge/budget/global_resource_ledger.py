#!/usr/bin/env python3
"""Global admission ledger for the fixed 7C/64G/8G-Turing envelope.

Why this exists
---------------
The v9.6-v9.9 body bounds ten subsystems independently (agent slots, thread
pools, queue depth, /dev/shm, RSI budgets, cost, file size, stdout, staleness,
heartbeat). Independently bounded subsystems can collectively exceed the host
envelope. This ledger is the single admission authority every consumer asks
before it executes.

It is *additive*: the existing per-subagent ``ResourceBudget`` dataclass in
``adverge/kernal/resource_governor.py`` is not modified. This class is named
``GlobalResourceLedger`` to avoid shadowing that symbol.

Failure posture
---------------
* Construction fails closed (ConfigError) on an impossible envelope.
* ``try_acquire`` never oversubscribes; it returns False.
* ``release`` floors at zero, so a double release cannot create credit.
* Unknown kinds and non-positive amounts raise (programmer error, not data).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, fields
from typing import Dict, Optional


class ConfigError(RuntimeError):
    """Raised when configuration asks for an impossible hardware envelope."""


@dataclass(frozen=True)
class BudgetLimits:
    """Hard ceilings. Defaults are the normative v9.9.2 envelope."""

    agent_slots: int = 4
    cpu_slots: int = 7
    gpu_memory_mb: int = 8192
    host_memory_mb: int = 65536
    model_calls: int = 10_000
    tool_calls: int = 50_000
    verification_calls: int = 2_000
    wall_time_s: float = 86_400.0


class GlobalResourceLedger:
    """Thread-safe, single-authority resource ledger.

    Parameters
    ----------
    limits:
        Hard ceilings. ``agent_slots`` and ``cpu_slots`` may not exceed the
        envelope (4 and 7 respectively).
    config_max_concurrent_agents:
        The value read from config. It is validated even when ``limits`` is
        stricter, because a config value above 4 is itself a contract breach.
    """

    _KINDS = tuple(f.name for f in fields(BudgetLimits))

    def __init__(
        self,
        limits: Optional[BudgetLimits] = None,
        config_max_concurrent_agents: int = 4,
    ) -> None:
        limits = limits or BudgetLimits()
        if int(config_max_concurrent_agents) > 4:
            raise ConfigError(
                "FREEZE-1 capacity gate violated: max_concurrent_agents="
                f"{config_max_concurrent_agents} > 4"
            )
        if int(limits.agent_slots) > 4:
            raise ConfigError(f"agent_slots must be <= 4; got {limits.agent_slots}")
        if int(limits.agent_slots) < 1:
            raise ConfigError(f"agent_slots must be >= 1; got {limits.agent_slots}")
        if not (1 <= int(limits.cpu_slots) <= 7):
            raise ConfigError(f"cpu_slots must be in 1..7; got {limits.cpu_slots}")
        for name in self._KINDS:
            value = getattr(limits, name)
            if not isinstance(value, (int, float)) or value <= 0:
                raise ConfigError(f"{name} must be a positive number; got {value!r}")
        self._limits = limits
        self._used: Dict[str, float] = {name: 0.0 for name in self._KINDS}
        self._started_at = time.monotonic()
        self._lock = threading.RLock()

    # -- core API ---------------------------------------------------------
    def try_acquire(self, kind: str, amount: float = 1.0, owner: str = "") -> bool:
        """Reserve ``amount`` of ``kind`` if it fits. ``owner`` is diagnostic."""
        if kind not in self._used:
            raise KeyError(f"unknown budget kind {kind!r}")
        if amount <= 0:
            raise ValueError(f"amount must be positive; got {amount}")
        limit = getattr(self._limits, kind)
        with self._lock:
            if self._used[kind] + amount > float(limit) + 1e-9:
                return False
            self._used[kind] += amount
            return True

    def release(self, kind: str, amount: float = 1.0) -> None:
        """Return ``amount``; floors at zero so double-release is harmless."""
        if kind not in self._used:
            raise KeyError(f"unknown budget kind {kind!r}")
        if amount <= 0:
            raise ValueError(f"amount must be positive; got {amount}")
        with self._lock:
            self._used[kind] = max(0.0, self._used[kind] - amount)

    def snapshot(self) -> Dict[str, Dict[str, float]]:
        """Per-kind usage plus a live wall-time row (key ``_wall_time_s``)."""
        with self._lock:
            out: Dict[str, Dict[str, float]] = {}
            for name, used in self._used.items():
                limit = float(getattr(self._limits, name))
                out[name] = {
                    "used": used,
                    "limit": limit,
                    "pct": used / limit if limit else 0.0,
                }
            elapsed = time.monotonic() - self._started_at
            limit = float(self._limits.wall_time_s)
            out["_wall_time_s"] = {
                "used": elapsed,
                "limit": limit,
                "pct": elapsed / limit if limit else 0.0,
            }
            return out

    def over_budget(self) -> Optional[str]:
        """First over-limit kind, or None. Wall time is checked last."""
        snap = self.snapshot()
        for name, row in snap.items():
            if name.startswith("_"):
                continue
            if row["pct"] > 1.0 + 1e-9:
                return name
        if snap["_wall_time_s"]["pct"] > 1.0 + 1e-9:
            return "wall_time_s"
        return None

    @property
    def limits(self) -> BudgetLimits:
        return self._limits

    def audit_aggregate(self, caps=None):
        """Run the R-06 aggregate cap audit against this ledger's envelope."""
        from adverge.budget.aggregate_caps import AggregateCaps, audit_aggregate_caps
        if caps is None:
            caps = AggregateCaps(
                agent_slots=self._limits.agent_slots,
                shm_per_agent_mb=512,
                shm_total_mb=max(4_096, 512 * self._limits.agent_slots * 2),
                timer_ceiling_s=self._limits.wall_time_s,
                wall_time_s=self._limits.wall_time_s,
                retry_budgets={"timeout": 2, "flaky": 3, "rate_limit": 5},
                max_tool_calls=self._limits.tool_calls,
            )
        return audit_aggregate_caps(caps)


def load_from_config(config: Dict) -> GlobalResourceLedger:
    """Build a ledger from the additive ``deployment`` config block."""
    d = (config or {}).get("deployment", {})
    limits = BudgetLimits(
        agent_slots=int(d.get("max_concurrent_agents", 4)),
        cpu_slots=int(d.get("cpu_slots", 7)),
        gpu_memory_mb=int(d.get("gpu_vram_budget_mb", 8192)),
        host_memory_mb=int(d.get("memory_floor_mb", 65536)),
        model_calls=int(d.get("max_model_calls", 10_000)),
        tool_calls=int(d.get("max_tool_calls", 50_000)),
        verification_calls=int(d.get("max_verification_calls", 2_000)),
        wall_time_s=float(d.get("max_wall_time_s", 86_400.0)),
    )
    return GlobalResourceLedger(
        limits,
        config_max_concurrent_agents=int(d.get("max_concurrent_agents", 4)),
    )


def check_resource_ledger(config: Dict) -> Dict[str, object]:
    """Doctor entry point: fail closed, never raise into the doctor loop."""
    if not (config or {}).get("anti_bloat", {}).get("resource_budget", True):
        return {"status": "skipped", "reason": "resource_budget disabled"}
    try:
        ledger = load_from_config(config)
        return {"status": "pass", "kinds": sorted(ledger.snapshot())}
    except (ConfigError, ValueError, TypeError) as exc:
        return {"status": "fail", "error": str(exc)}
