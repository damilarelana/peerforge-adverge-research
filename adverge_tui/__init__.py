"""PeerForge Adverge Research terminal client (``adverge-tui``).

An additive stdlib-only fourth client over the existing local ``/api/v3``
service. It never imports engine modules, never writes task files and never
sends process signals. Run with ``python3 -m adverge_tui`` (or
``peerforge tui``).
"""
from __future__ import annotations

__version__ = "1.0.0"
__all__ = ["__version__"]
