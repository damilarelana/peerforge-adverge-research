"""Unified budget schema for the twelve Adverge subsystems.

Absolute path:
    /opt/peerforge

:class:`BudgetLedger` consolidates token, agent, VRAM and time budgets in
one place. Per-module scattered constants (for example the
``MAX_CONCURRENT_AGENTS`` / ``MAX_WORKERS`` values kept inside the
observability, collaboration and inference-scaling modules) remain owned
by those modules; this ledger references them by name and enforces the
same hardware envelope globally without editing any other module:

* global agent cap: 4 concurrent agents (matches every subsystem cap),
* global VRAM cap: 8192 MiB (8 GiB),
* global token cap: shared pool with per-subsystem allocations.

Consumption is fail-closed: :meth:`BudgetLedger.consume` validates every
argument first and raises :class:`BudgetOverdrawError` naming the exact
exhausted budget (global token pool, global agent pool, global VRAM
pool, or the per-subsystem allocation) without mutating any balance.

This module is self-contained and imports only the Python standard library.
"""

from __future__ import annotations

import copy
import threading
from collections.abc import Sequence

GLOBAL_AGENT_CAP = 4
DEFAULT_TOKEN_CAP = 200000
DEFAULT_VRAM_MB = 8192
DEFAULT_TIME_MS = 600000

SUBSYSTEMS: Sequence[str] = (
    "observability",
    "research",
    "collab",
    "security",
    "distributed",
    "dx",
    "chaos",
    "docs",
    "testing",
    "deployment",
    "admission",
    "scheduled-compaction",
)

DEFAULT_TOKENS_PER_SUBSYSTEM: dict[str, int] = {
    "observability": 20000,
    "research": 30000,
    "collab": 20000,
    "security": 15000,
    "distributed": 20000,
    "dx": 15000,
    "chaos": 10000,
    "docs": 8000,
    "testing": 15000,
    "deployment": 10000,
    "admission": 8000,
    "scheduled-compaction": 9000,
}

DEFAULT_VRAM_MB_PER_SUBSYSTEM: dict[str, int] = {
    "observability": 512,
    "research": 1024,
    "collab": 512,
    "security": 512,
    "distributed": 2048,
    "dx": 512,
    "chaos": 256,
    "docs": 256,
    "testing": 768,
    "deployment": 512,
    "admission": 256,
    "scheduled-compaction": 512,
}

DEFAULT_TIME_MS_PER_SUBSYSTEM: dict[str, int] = {
    "observability": 60000,
    "research": 90000,
    "collab": 60000,
    "security": 45000,
    "distributed": 90000,
    "dx": 45000,
    "chaos": 30000,
    "docs": 20000,
    "testing": 45000,
    "deployment": 30000,
    "admission": 20000,
    "scheduled-compaction": 25000,
}


class BudgetOverdrawError(ValueError):
    """Raised when a consume request would exceed a named budget cap."""

    def __init__(self, budget: str, requested: str, limit: str) -> None:
        self.budget = budget
        super().__init__(
            "budget overdraw rejected: '%s' exhausted (requested %s, limit %s)"
            % (budget, requested, limit)
        )


def _check_number(value: object, label: str, allow_zero: bool = True) -> float:
    if isinstance(value, bool):
        raise TypeError("%s must be numeric, got bool" % label)
    if not isinstance(value, (int, float)):
        raise TypeError("%s must be numeric" % label)
    amount = float(value)
    if amount != amount or amount in (float("inf"), float("-inf")):
        raise ValueError("%s must be finite" % label)
    if amount < 0 or (amount == 0 and not allow_zero):
        raise ValueError("%s must be %s" % (label, "non-negative" if allow_zero else "positive"))
    return amount


class BudgetLedger:
    """Thread-safe ledger enforcing global and per-subsystem budgets."""

    def __init__(
        self,
        token_cap: int = DEFAULT_TOKEN_CAP,
        vram_mb_cap: int = DEFAULT_VRAM_MB,
        time_ms_cap: int = DEFAULT_TIME_MS,
        tokens_per_subsystem: dict[str, int] | None = None,
        vram_mb_per_subsystem: dict[str, int] | None = None,
        time_ms_per_subsystem: dict[str, int] | None = None,
    ) -> None:
        token_cap_value = _check_number(token_cap, "token_cap", allow_zero=False)
        vram_value = _check_number(vram_mb_cap, "vram_mb_cap", allow_zero=False)
        time_value = _check_number(time_ms_cap, "time_ms_cap", allow_zero=False)
        self._token_cap = int(token_cap_value)
        self._vram_mb_cap = int(vram_value)
        self._time_ms_cap = int(time_value)
        self._tokens_per_subsystem = self._normalise_allocation(
            tokens_per_subsystem, DEFAULT_TOKENS_PER_SUBSYSTEM, "tokens_per_subsystem", self._token_cap
        )
        self._vram_per_subsystem = self._normalise_allocation(
            vram_mb_per_subsystem, DEFAULT_VRAM_MB_PER_SUBSYSTEM, "vram_mb_per_subsystem", self._vram_mb_cap
        )
        self._time_per_subsystem = self._normalise_allocation(
            time_ms_per_subsystem, DEFAULT_TIME_MS_PER_SUBSYSTEM, "time_ms_per_subsystem", self._time_ms_cap
        )
        self._lock = threading.RLock()
        self._used_tokens: dict[str, int] = {name: 0 for name in SUBSYSTEMS}
        self._used_vram_mb: dict[str, int] = {name: 0 for name in SUBSYSTEMS}
        self._used_time_ms: dict[str, int] = {name: 0 for name in SUBSYSTEMS}
        self._used_agents: dict[str, int] = {name: 0 for name in SUBSYSTEMS}

    @staticmethod
    def _normalise_allocation(
        provided: dict[str, int] | None, defaults: dict[str, int], label: str, cap: int
    ) -> dict[str, int]:
        if provided is None:
            return dict(defaults)
        if not isinstance(provided, dict):
            raise TypeError("%s must be a dict or None" % label)
        unknown = sorted(set(provided.keys()) - set(SUBSYSTEMS))
        if unknown:
            raise ValueError("%s has unknown subsystems: %s" % (label, ", ".join(unknown)))
        missing = sorted(set(SUBSYSTEMS) - set(provided.keys()))
        if missing:
            raise ValueError("%s is missing subsystems: %s" % (label, ", ".join(missing)))
        allocation: dict[str, int] = {}
        for name in SUBSYSTEMS:
            allocation[name] = int(_check_number(provided[name], "%s[%s]" % (label, name)))
        if sum(allocation.values()) > cap:
            raise ValueError(
                "%s sums to %d which exceeds the global cap %d" % (label, sum(allocation.values()), cap)
            )
        return allocation

    @staticmethod
    def _check_subsystem(subsystem: object) -> str:
        if not isinstance(subsystem, str) or subsystem not in SUBSYSTEMS:
            raise ValueError(
                "subsystem must be one of: %s" % ", ".join(SUBSYSTEMS)
            )
        return subsystem

    @property
    def token_cap(self) -> int:
        """Global token pool size."""
        return self._token_cap

    @property
    def vram_mb_cap(self) -> int:
        """Global VRAM pool size in MiB."""
        return self._vram_mb_cap

    @property
    def time_ms_cap(self) -> int:
        """Global time pool size in milliseconds."""
        return self._time_ms_cap

    @property
    def agent_cap(self) -> int:
        """Global concurrent-agent cap (always 4, the hardware envelope)."""
        return GLOBAL_AGENT_CAP

    def total_used_tokens(self) -> int:
        """Total tokens consumed across all subsystems."""
        with self._lock:
            return sum(self._used_tokens.values())

    def total_used_agents(self) -> int:
        """Total agents currently held across all subsystems."""
        with self._lock:
            return sum(self._used_agents.values())

    def total_used_vram_mb(self) -> int:
        """Total VRAM currently held across all subsystems in MiB."""
        with self._lock:
            return sum(self._used_vram_mb.values())

    def total_used_time_ms(self) -> int:
        """Total time consumed across all subsystems in milliseconds."""
        with self._lock:
            return sum(self._used_time_ms.values())

    def remaining(self, subsystem: str) -> dict[str, int]:
        """Remaining per-subsystem and global budgets for one subsystem."""
        name = self._check_subsystem(subsystem)
        with self._lock:
            return {
                "subsystem_tokens": self._tokens_per_subsystem[name] - self._used_tokens[name],
                "subsystem_agents": GLOBAL_AGENT_CAP - self._used_agents[name],
                "subsystem_vram_mb": self._vram_per_subsystem[name] - self._used_vram_mb[name],
                "subsystem_time_ms": self._time_per_subsystem[name] - self._used_time_ms[name],
                "global_tokens": self._token_cap - sum(self._used_tokens.values()),
                "global_agents": GLOBAL_AGENT_CAP - sum(self._used_agents.values()),
                "global_vram_mb": self._vram_mb_cap - sum(self._used_vram_mb.values()),
                "global_time_ms": self._time_ms_cap - sum(self._used_time_ms.values()),
            }

    def consume(
        self,
        subsystem: str,
        tokens: int = 0,
        agents: int = 0,
        vram_mb: int = 0,
        time_ms: int = 0,
    ) -> dict[str, int]:
        """Consume budget; fail-closed with :class:`BudgetOverdrawError`.

        Every limit is checked before any balance is mutated, so a
        rejected request leaves the ledger untouched. The error names
        the exact exhausted budget.
        """
        name = self._check_subsystem(subsystem)
        need_tokens = int(_check_number(tokens, "tokens"))
        need_agents = int(_check_number(agents, "agents"))
        need_vram = int(_check_number(vram_mb, "vram_mb"))
        need_time = int(_check_number(time_ms, "time_ms"))
        with self._lock:
            if self._used_agents[name] + need_agents > GLOBAL_AGENT_CAP:
                raise BudgetOverdrawError(
                    "agents[%s]" % name,
                    "%d held by %s plus %d requested" % (self._used_agents[name], name, need_agents),
                    "%d (hardware envelope)" % GLOBAL_AGENT_CAP,
                )
            if sum(self._used_agents.values()) + need_agents > GLOBAL_AGENT_CAP:
                raise BudgetOverdrawError(
                    "agents[global]",
                    "%d held globally plus %d requested" % (sum(self._used_agents.values()), need_agents),
                    "%d (hardware envelope)" % GLOBAL_AGENT_CAP,
                )
            if self._used_tokens[name] + need_tokens > self._tokens_per_subsystem[name]:
                raise BudgetOverdrawError(
                    "tokens[%s]" % name,
                    "%d" % need_tokens,
                    "%d remaining of %d allocated"
                    % (
                        self._tokens_per_subsystem[name] - self._used_tokens[name],
                        self._tokens_per_subsystem[name],
                    ),
                )
            if sum(self._used_tokens.values()) + need_tokens > self._token_cap:
                raise BudgetOverdrawError(
                    "tokens[global]",
                    "%d" % need_tokens,
                    "%d remaining of %d global cap"
                    % (self._token_cap - sum(self._used_tokens.values()), self._token_cap),
                )
            if self._used_vram_mb[name] + need_vram > self._vram_per_subsystem[name]:
                raise BudgetOverdrawError(
                    "vram[%s]" % name,
                    "%d MiB" % need_vram,
                    "%d MiB remaining of %d MiB allocated"
                    % (
                        self._vram_per_subsystem[name] - self._used_vram_mb[name],
                        self._vram_per_subsystem[name],
                    ),
                )
            if sum(self._used_vram_mb.values()) + need_vram > self._vram_mb_cap:
                raise BudgetOverdrawError(
                    "vram[global]",
                    "%d MiB" % need_vram,
                    "%d MiB remaining of %d MiB (8 GiB envelope)"
                    % (self._vram_mb_cap - sum(self._used_vram_mb.values()), self._vram_mb_cap),
                )
            if self._used_time_ms[name] + need_time > self._time_per_subsystem[name]:
                raise BudgetOverdrawError(
                    "time[%s]" % name,
                    "%d ms" % need_time,
                    "%d ms remaining of %d ms allocated"
                    % (
                        self._time_per_subsystem[name] - self._used_time_ms[name],
                        self._time_per_subsystem[name],
                    ),
                )
            if sum(self._used_time_ms.values()) + need_time > self._time_ms_cap:
                raise BudgetOverdrawError(
                    "time[global]",
                    "%d ms" % need_time,
                    "%d ms remaining of %d ms global cap"
                    % (self._time_ms_cap - sum(self._used_time_ms.values()), self._time_ms_cap),
                )
            self._used_tokens[name] += need_tokens
            self._used_agents[name] += need_agents
            self._used_vram_mb[name] += need_vram
            self._used_time_ms[name] += need_time
            return self.remaining(name)

    def release(self, subsystem: str, agents: int = 0, vram_mb: int = 0) -> dict[str, int]:
        """Return held agents and VRAM; balances never go below zero."""
        name = self._check_subsystem(subsystem)
        free_agents = int(_check_number(agents, "agents"))
        free_vram = int(_check_number(vram_mb, "vram_mb"))
        with self._lock:
            if free_agents > self._used_agents[name]:
                raise ValueError(
                    "cannot release %d agents from %s holding %d"
                    % (free_agents, name, self._used_agents[name])
                )
            if free_vram > self._used_vram_mb[name]:
                raise ValueError(
                    "cannot release %d MiB from %s holding %d MiB"
                    % (free_vram, name, self._used_vram_mb[name])
                )
            self._used_agents[name] -= free_agents
            self._used_vram_mb[name] -= free_vram
            return self.remaining(name)

    def to_dict(self) -> dict:
        """Serialise caps, allocations and current usage deterministically."""
        with self._lock:
            return {
                "token_cap": self._token_cap,
                "vram_mb_cap": self._vram_mb_cap,
                "time_ms_cap": self._time_ms_cap,
                "agent_cap": GLOBAL_AGENT_CAP,
                "tokens_per_subsystem": {name: self._tokens_per_subsystem[name] for name in SUBSYSTEMS},
                "vram_mb_per_subsystem": {name: self._vram_per_subsystem[name] for name in SUBSYSTEMS},
                "time_ms_per_subsystem": {name: self._time_per_subsystem[name] for name in SUBSYSTEMS},
                "used_tokens": {name: self._used_tokens[name] for name in SUBSYSTEMS},
                "used_agents": {name: self._used_agents[name] for name in SUBSYSTEMS},
                "used_vram_mb": {name: self._used_vram_mb[name] for name in SUBSYSTEMS},
                "used_time_ms": {name: self._used_time_ms[name] for name in SUBSYSTEMS},
            }

    @classmethod
    def from_dict(cls, data: dict) -> "BudgetLedger":
        """Rebuild a ledger from :meth:`to_dict` output with validation."""
        if not isinstance(data, dict):
            raise TypeError("data must be a dict")
        for field in ("token_cap", "vram_mb_cap", "time_ms_cap"):
            if field not in data:
                raise ValueError("data is missing required field '%s'" % field)
        for field in ("tokens_per_subsystem", "vram_mb_per_subsystem", "time_ms_per_subsystem"):
            if field not in data:
                raise ValueError("data is missing required field '%s'" % field)
        if data.get("agent_cap", GLOBAL_AGENT_CAP) != GLOBAL_AGENT_CAP:
            raise ValueError(
                "agent_cap must equal the hardware envelope %d" % GLOBAL_AGENT_CAP
            )
        ledger = cls(
            token_cap=data["token_cap"],
            vram_mb_cap=data["vram_mb_cap"],
            time_ms_cap=data["time_ms_cap"],
            tokens_per_subsystem=data["tokens_per_subsystem"],
            vram_mb_per_subsystem=data["vram_mb_per_subsystem"],
            time_ms_per_subsystem=data["time_ms_per_subsystem"],
        )
        for usage_field, store_name in (
            ("used_tokens", "_used_tokens"),
            ("used_agents", "_used_agents"),
            ("used_vram_mb", "_used_vram_mb"),
            ("used_time_ms", "_used_time_ms"),
        ):
            usage = data.get(usage_field, {})
            if not isinstance(usage, dict):
                raise TypeError("%s must be a dict" % usage_field)
            unknown = sorted(set(usage.keys()) - set(SUBSYSTEMS))
            if unknown:
                raise ValueError("%s has unknown subsystems: %s" % (usage_field, ", ".join(unknown)))
            for name in SUBSYSTEMS:
                amount = int(_check_number(usage.get(name, 0), "%s[%s]" % (usage_field, name)))
                getattr(ledger, store_name)[name] = amount
        with ledger._lock:
            if sum(ledger._used_tokens.values()) > ledger._token_cap:
                raise ValueError("used_tokens exceed token_cap")
            if sum(ledger._used_agents.values()) > GLOBAL_AGENT_CAP:
                raise ValueError("used_agents exceed the 4-agent hardware envelope")
            if sum(ledger._used_vram_mb.values()) > ledger._vram_mb_cap:
                raise ValueError("used_vram_mb exceed vram_mb_cap")
            if sum(ledger._used_time_ms.values()) > ledger._time_ms_cap:
                raise ValueError("used_time_ms exceed time_ms_cap")
            for name in SUBSYSTEMS:
                if ledger._used_tokens[name] > ledger._tokens_per_subsystem[name]:
                    raise ValueError("used_tokens[%s] exceed allocation" % name)
                if ledger._used_agents[name] > GLOBAL_AGENT_CAP:
                    raise ValueError("used_agents[%s] exceed the 4-agent envelope" % name)
                if ledger._used_vram_mb[name] > ledger._vram_per_subsystem[name]:
                    raise ValueError("used_vram_mb[%s] exceed allocation" % name)
                if ledger._used_time_ms[name] > ledger._time_per_subsystem[name]:
                    raise ValueError("used_time_ms[%s] exceed allocation" % name)
        return ledger

    def snapshot(self) -> dict:
        """Return a deep copy of the serialised ledger state."""
        return copy.deepcopy(self.to_dict())
