#!/usr/bin/env python3
# ── PART 281 backward-compat shim (append-only) ──
# Canonical definitions live in adverge.bus.events; this module re-exports them
# so every pre-PART-281 `from adverge.gui.sse_bus import publish` keeps working.
# Invariants: INV-4882 (re-export), INV-4883 (zero caller edits).
"""SSE bus shim (PART 281 §281.5.3). Pure re-export, no behaviour."""

from adverge.bus.events import publish, emit_event  # noqa: F401

__all__ = ["publish", "emit_event"]
