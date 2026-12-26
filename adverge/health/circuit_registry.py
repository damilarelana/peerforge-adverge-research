#!/usr/bin/env python3
"""One process-wide circuit, built from configuration (PART 317 §317.4.3).

The registry exists so the round hook, the GUI routes and the CLI observe the
same breaker state inside one process. It is a factory plus a handle: it holds
no configuration of its own and never re-reads config on its own initiative.
`reset_circuit()` is called by a configuration reload and by tests.
"""

from __future__ import annotations

import threading
from typing import Callable, Optional

from adverge.health.route_circuit import ProviderCircuit

_LOCK = threading.Lock()
_REGISTRY: Optional[ProviderCircuit] = None


def build_circuit(config: dict, clock: Optional[Callable[[], float]] = None) -> ProviderCircuit:
    """Build a circuit from `agent_membership.llm_circuit` with documented defaults.

    A missing block is not an error: the defaults (3 failures, 60 s cooldown, one
    half-open probe) are the shipped behaviour, so an unconfigured tree still has
    correlated-outage protection.
    """
    block = (config or {}).get("agent_membership", {}) or {}
    circuit_cfg = block.get("llm_circuit", {}) or {}
    return ProviderCircuit(
        failure_threshold=int(circuit_cfg.get("failure_threshold", 3)),
        cooldown_seconds=float(circuit_cfg.get("cooldown_seconds", 60)),
        half_open_probes=int(circuit_cfg.get("half_open_probes", 1)),
        clock=clock,
    )


def get_circuit(config: dict, clock: Optional[Callable[[], float]] = None) -> ProviderCircuit:
    """Return the process circuit, building it on first use."""
    global _REGISTRY
    with _LOCK:
        if _REGISTRY is None:
            _REGISTRY = build_circuit(config, clock)
        return _REGISTRY


def reset_circuit() -> None:
    """Drop the handle (tests, or a configuration reload)."""
    global _REGISTRY
    with _LOCK:
        _REGISTRY = None
