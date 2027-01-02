"""Adverge research application package.

Absolute path:
    /opt/peerforge
"""

__all__: list[str] = []

# Spec-fenced modules keep their documented bodies; resolve their state paths to
# the application/state roots at import time instead of editing those bodies.
from adverge import state_overrides as _state_overrides  # noqa: E402

_state_overrides.install()
