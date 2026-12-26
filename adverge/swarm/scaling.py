"""Swarm scaling estimates (Toby Ord, "Swarm Scaling", 2026).

A swarm of ``N`` agents behaves like one agent working ``N ** lambda`` times
longer, where ``lambda`` is the task's parallelisability / "stepping on toes"
parameter.  The remaining ``N ** (1 - lambda)`` is the compute penalty.  Ord's
measured range from public 2026 swarm curves is ``0.48 .. 0.68``; this module
keeps that range explicit rather than baking in one number.

The practical rule from the same source is: push per-agent thinking tokens to
their useful limit *before* increasing swarm size, because duration scaling is
more token-efficient than swarm scaling.  ``scaling_guidance`` records that
ordering; nothing here spends tokens or dispatches agents.

Stdlib-only and deterministic, so the same file ships byte-identical in every
harness.
"""
from __future__ import annotations

import math
from typing import Any, Dict

#: Measured range reported by Ord (2026): ``DEFAULT_LAMBDA`` is the midpoint
#: point estimate used for planning.
DEFAULT_LAMBDA = 0.57
LAMBDA_RANGE = (0.48, 0.68)
#: The conservative planning value (worst-case parallelisability).
CONSERVATIVE_LAMBDA = 0.48


def _check(n_agents: int, lam: float) -> tuple:
    n = int(n_agents)
    if n < 1:
        raise ValueError("n_agents must be >= 1")
    value = float(lam)
    if not (0.0 < value <= 1.0):
        raise ValueError("lambda must be in (0, 1]")
    return n, value


def effective_multiplier(n_agents: int, lam: float = DEFAULT_LAMBDA) -> float:
    """Effective duration multiplier ``N ** lambda`` of an N-agent swarm."""
    n, value = _check(n_agents, lam)
    return float(n) ** value


def duration_multiplier(n_agents: int, lam: float = DEFAULT_LAMBDA) -> float:
    """Alias for :func:`effective_multiplier` (one agent duration equivalent)."""
    return effective_multiplier(n_agents, lam)


def compute_penalty(n_agents: int, lam: float = DEFAULT_LAMBDA) -> float:
    """Wasted-compute factor ``N ** (1 - lambda)`` for an N-agent swarm."""
    n, value = _check(n_agents, lam)
    return float(n) ** (1.0 - value)


def minimum_agents(target_ratio: float, lam: float = DEFAULT_LAMBDA) -> int:
    """Smallest ``N`` with ``N ** lambda >= target_ratio`` (at least 1).

    The rounding guard keeps exact boundary ratios such as ``4 ** 0.5 == 2``
    from jumping to 3 on floating-point noise.
    """
    ratio = float(target_ratio)
    if ratio <= 0:
        raise ValueError("target_ratio must be > 0")
    if ratio <= 1.0:
        return 1
    exponent = float(lam)
    if not (0.0 < exponent <= 1.0):
        raise ValueError("lambda must be in (0, 1]")
    candidate = max(1, int(math.ceil(ratio ** (1.0 / exponent) - 1e-12)))
    # Verify the integer boundary directly; avoids ceil noise above.
    while candidate > 1 and (candidate - 1) ** exponent >= ratio - 1e-12:
        candidate -= 1
    while candidate ** exponent < ratio - 1e-12:
        candidate += 1
    return candidate


def agents_for_scaleup(scale_factor: float,
                       lam: float = DEFAULT_LAMBDA) -> int:
    """Agents needed for a ``scale_factor`` duration multiplier (N**λ)."""
    return minimum_agents(scale_factor, lam)


def target_swarm_size(current_index: float, target_index: float,
                      lam: float = DEFAULT_LAMBDA) -> Dict[str, Any]:
    """Size needed for a mid-tier swarm to match a target model index.

    Example from Ord's worked example: current 35, target 65 gives ratio
    1.857 and ``minimum_agents(1.857, 0.48) == 4``.
    """
    current = float(current_index)
    target = float(target_index)
    if current <= 0 or target <= 0:
        raise ValueError("current_index and target_index must be > 0")
    ratio = target / current
    return {
        "current_index": current,
        "target_index": target,
        "ratio": ratio,
        "lambda": float(lam),
        "minimum_agents": minimum_agents(ratio, lam),
    }


def scaling_report(n_agents: int, lam: float = DEFAULT_LAMBDA,
                   per_agent_thinking_tokens: int = 0) -> Dict[str, Any]:
    """One compact scaling-cost vocabulary for a swarm of ``n_agents``."""
    n, value = _check(n_agents, lam)
    effective = effective_multiplier(n, value)
    penalty = compute_penalty(n, value)
    tokens = max(0, int(per_agent_thinking_tokens or 0))
    return {
        "n_agents": n,
        "lambda": value,
        "effective_multiplier": effective,
        "duration_multiplier": effective,
        "compute_penalty": penalty,
        "efficiency_fraction": (1.0 / penalty) if penalty else 0.0,
        "per_agent_thinking_tokens": tokens,
        "total_thinking_tokens": tokens * n if tokens else 0,
        "source": "Toby Ord, Swarm Scaling (2026); lambda range 0.48..0.68",
    }


def scaling_guidance(n_agents: int = 4, lam: float = DEFAULT_LAMBDA,
                     per_agent_thinking_tokens: int = 0) -> Dict[str, Any]:
    """Recommended scaling order and the measured trade-off for a swarm.

    The ordering is intentionally data, not an automatic knob: the operator
    decides when extra thinking tokens stop helping before adding agents.
    """
    report = scaling_report(n_agents, lam, per_agent_thinking_tokens)
    report["priority_order"] = ["thinking_tokens_per_agent", "swarm_size"]
    report["rule"] = (
        "duration scaling (more thinking tokens per agent) is more "
        "token-efficient than swarm scaling; exhaust useful per-agent "
        "thinking tokens before increasing swarm size"
    )
    report["lambda_range"] = list(LAMBDA_RANGE)
    report["conservative_lambda"] = CONSERVATIVE_LAMBDA
    return report


__all__ = [
    "CONSERVATIVE_LAMBDA",
    "DEFAULT_LAMBDA",
    "LAMBDA_RANGE",
    "agents_for_scaleup",
    "compute_penalty",
    "duration_multiplier",
    "effective_multiplier",
    "minimum_agents",
    "scaling_guidance",
    "scaling_report",
    "target_swarm_size",
]
