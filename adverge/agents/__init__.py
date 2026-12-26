"""Agent registry: `agents.yaml` as objects, not strings (PART 318 §318.1)."""

from adverge.agents.registry import (  # noqa: F401
    AgentRegistry,
    AgentSpec,
    Invocation,
    invocation_for,
    load_registry,
    provider_for,
)

__all__ = [
    "AgentRegistry",
    "AgentSpec",
    "Invocation",
    "invocation_for",
    "load_registry",
    "provider_for",
    "provider_for_harness",
]
