"""Integrity package (PART 280, PART 413). Read-only execution-integrity checks.

`harness_trust` is imported here because it is the package's policy module: every
gate in the tree asks it, and a `from adverge.integrity import harness_trust`
that only worked by submodule resolution would be a quiet coupling. The other
modules stay lazily imported — they are probe-time checks, not run-time ones.
"""

from __future__ import annotations

from adverge.integrity import harness_trust  # noqa: F401  (re-exported policy module)

__all__ = ["harness_trust"]
