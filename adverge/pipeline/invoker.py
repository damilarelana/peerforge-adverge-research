#!/usr/bin/env python3
# adverge/pipeline/invoker.py — v9.2 PART 281
# PipelineInvoker protocol. Modes at L4 call get_invoker().run(...) instead
# of importing the pipeline entry or the orchestrator.
# Invariants: INV-4859 (canonical location), INV-4860 (leaf: imports only stdlib + L0)

from typing import Any, Dict, Optional, Protocol, runtime_checkable


@runtime_checkable
class PipelineInvoker(Protocol):
    """Protocol any pipeline entry must satisfy to be registered as the invoker."""
    def run(self, task_id: str, task_description: str, session_config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        ...


_INVOKER: Optional[PipelineInvoker] = None


def set_invoker(invoker: PipelineInvoker) -> None:
    """Register the process-wide pipeline invoker. Called once at boot."""
    global _INVOKER
    _INVOKER = invoker


def get_invoker() -> PipelineInvoker:
    """
    Retrieve the current invoker. If none is registered, raises RuntimeError
    with an explicit message — this is a *programming error*, not a runtime
    condition, because the entry point must have registered itself before any
    mode is dispatched.
    """
    if _INVOKER is None:
        raise RuntimeError(
            "PipelineInvoker not registered. Import adverge.pipeline.entry "
            "at process start (this happens automatically when the pipeline "
            "entry module is imported by the top-level application)."
        )
    return _INVOKER


def has_invoker() -> bool:
    """Return True if an invoker is registered. Used by tests and diagnostics."""
    return _INVOKER is not None
