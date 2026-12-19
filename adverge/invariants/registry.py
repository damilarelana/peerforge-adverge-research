#!/usr/bin/env python3
# adverge/invariants/registry.py — v9.2 PART 281
# Check registry extraction. Canonical location for register_check.
# Invariants: INV-4857 (canonical location), INV-4858 (leaf: imports only stdlib + L0)

from typing import Any, Callable, Dict, List, Tuple


_CHECKS: Dict[str, Tuple[str, Callable[..., Any]]] = {}


def register_check(inv_id: str, fn: Callable[..., Any], description: str = "") -> None:
    """
    Register an invariant check. Idempotent per inv_id: a second registration
    with the same inv_id overwrites, which is intentional — the newest
    definition wins. Same signature as the previous `doctor.register_check`.
    """
    _CHECKS[inv_id] = (description, fn)


def get_checks() -> List[Tuple[str, str, Callable[..., Any]]]:
    """Return all registered checks as [(inv_id, description, fn), ...]."""
    return [(inv_id, desc, fn) for inv_id, (desc, fn) in sorted(_CHECKS.items())]


def get_check(inv_id: str) -> Tuple[str, Callable[..., Any]]:
    """Return (description, fn) for a specific inv_id. Raises KeyError if missing."""
    return _CHECKS[inv_id]


def clear_registry() -> None:
    """Clear the registry. Used by tests only."""
    _CHECKS.clear()
