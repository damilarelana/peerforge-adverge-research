"""Chaos package: guarded fault injection with a global kill-switch.

Absolute path:
    /opt/peerforge

This module never imports from ``adverge/core``.
"""

from adverge.chaos.fault_injector import (
    FAULT_TYPES,
    KILL_SWITCH_ENV,
    MAX_AFFECTED_WORKERS,
    DeferredError,
    FaultInjector,
    InjectedFaultError,
)

__all__ = [
    "FAULT_TYPES",
    "KILL_SWITCH_ENV",
    "MAX_AFFECTED_WORKERS",
    "DeferredError",
    "FaultInjector",
    "InjectedFaultError",
]
