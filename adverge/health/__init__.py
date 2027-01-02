"""Health primitives for PART 317: failure classification, provider circuits, composite.

Three modules, deliberately small and dependency-free:

    adverge.health.failure_codes   which axis failed, from evidence only
    adverge.health.route_circuit   one circuit per LLM, shared by every harness bound to it
    adverge.health.composite       one number and one categorical state for the operator

Nothing here imports a mode, a phase, or the GUI. Nothing here mutates configuration.
"""

from adverge.health.failure_codes import (  # noqa: F401
    ALL_CODES,
    AXIS_DRAFT,
    AXIS_HARNESS,
    AXIS_LLM,
    AXIS_UNKNOWN,
    FailureCode,
    axis_of,
    classify_spawn,
)
from adverge.health.route_circuit import (  # noqa: F401
    STATE_CLOSED,
    STATE_HALF_OPEN,
    STATE_OPEN,
    ProviderCircuit,
    RouteHealth,
)

__all__ = [
    "ALL_CODES",
    "AXIS_DRAFT",
    "AXIS_HARNESS",
    "AXIS_LLM",
    "AXIS_UNKNOWN",
    "FailureCode",
    "axis_of",
    "classify_spawn",
    "STATE_CLOSED",
    "STATE_HALF_OPEN",
    "STATE_OPEN",
    "ProviderCircuit",
    "RouteHealth",
]
