"""Bypass ledger (PART 264). Append-only audit of denied bypass attempts.

Absolute path:
    /opt/peerforge

Stdlib only. In-memory ledger with explicit record shape.
"""

from __future__ import annotations


def record_attempt(ledger: list, kind: str, detail: str) -> dict:
    """Append denied-bypass event; returns stored entry."""
    if not isinstance(ledger, list):
        raise ValueError("ledger must be a list")
    if not isinstance(kind, str) or not kind:
        raise ValueError("kind must be a non-empty string")
    entry = {"kind": kind, "detail": detail, "decision": "denied"}
    ledger.append(entry)
    return entry
