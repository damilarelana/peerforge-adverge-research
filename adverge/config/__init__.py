"""Adverge unified configuration package.

Absolute path:
    /opt/peerforge

Re-exports the unified budget schema so callers have one import site.
Hardware envelope: at most 4 concurrent agents anywhere in the process.
"""

from adverge.config.budgets import (
    DEFAULT_TIME_MS_PER_SUBSYSTEM,
    DEFAULT_TOKEN_CAP,
    DEFAULT_TOKENS_PER_SUBSYSTEM,
    DEFAULT_VRAM_MB,
    DEFAULT_VRAM_MB_PER_SUBSYSTEM,
    GLOBAL_AGENT_CAP,
    SUBSYSTEMS,
    BudgetLedger,
    BudgetOverdrawError,
)

__all__ = [
    "DEFAULT_TIME_MS_PER_SUBSYSTEM",
    "DEFAULT_TOKEN_CAP",
    "DEFAULT_TOKENS_PER_SUBSYSTEM",
    "DEFAULT_VRAM_MB",
    "DEFAULT_VRAM_MB_PER_SUBSYSTEM",
    "GLOBAL_AGENT_CAP",
    "SUBSYSTEMS",
    "BudgetLedger",
    "BudgetOverdrawError",
]
