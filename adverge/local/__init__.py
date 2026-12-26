"""Local engine package: disabled-by-default on-box execution adapter.

Absolute path:
    /opt/peerforge

Exports the local-engine adapter and the Ollama HTTP client. Both are
opt-in and report explicit disabled/absent status; neither fabricates
availability. This package never imports from ``adverge/core`` and uses
only the Python standard library.
"""

from __future__ import annotations

from adverge.local.local_engine import MAX_CONCURRENT_AGENTS, LocalEngine
from adverge.local.ollama_client import OllamaClient

__all__ = ["MAX_CONCURRENT_AGENTS", "LocalEngine", "OllamaClient"]
