"""Context lifecycle management (PART 267, INV-4567..4569).

Absolute path:
    /opt/peerforge

Edit hash deterministic sha256(content_bytes). Transitions
queued -> running -> kept/failed/cancelled. Append-only JSONL ledger
shape enforced. Retention: experiments 90d, research 30d; deletions logged
to docs/audit/cleanup_ledger.jsonl by caller. Stdlib only, fail-closed.
"""

from __future__ import annotations

import hashlib
import json

TRANSITIONS = {
    "queued": ("running", "cancelled"),
    "running": ("kept", "failed", "cancelled"),
    "kept": (),
    "failed": (),
    "cancelled": (),
}
RETENTION_DAYS = {"experiment": 90, "research": 30}


def edit_hash(content: bytes) -> str:
    """Deterministic sha256 hex of content bytes."""
    if not isinstance(content, (bytes, bytearray)):
        raise ValueError("content must be bytes")
    return hashlib.sha256(bytes(content)).hexdigest()


def transition(state: str, event: str) -> dict:
    """Validate lifecycle transition; explicit result."""
    allowed = TRANSITIONS.get(state)
    if allowed is None:
        return {"ok": False, "error": "unknown_state"}
    if event not in allowed:
        return {"ok": False, "error": "illegal_transition", "state": state, "event": event}
    return {"ok": True, "state": event}


def ledger_line(task_id: str, state: str, digest: str) -> str:
    """Build append-only JSONL line; canonical key order."""
    if not task_id or state not in TRANSITIONS or not digest:
        raise ValueError("invalid ledger fields")
    return json.dumps({"digest": digest, "state": state, "task_id": task_id}, sort_keys=True, separators=(",", ":"))
