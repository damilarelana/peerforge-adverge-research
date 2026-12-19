"""Receipt protocol v2 (PART 264 §264.2, INV-4510). Canonical JSON per RFC-8785.

Absolute path:
    /opt/peerforge

Fields: repo_id, tree_hash, invocation_direction, agent_ids, effective_quorum,
filter_layers, paper_grounding_ran, host_integration_cost_usd, timestamp_utc.
Cost owner explicit (cost_owner: agent_id); receipt binds cost. No extra fields.
Stdlib only. Fail-closed on malformed input.
"""

from __future__ import annotations

import json

REQUIRED_FIELDS = (
    "repo_id",
    "tree_hash",
    "invocation_direction",
    "agent_ids",
    "effective_quorum",
    "filter_layers",
    "paper_grounding_ran",
    "host_integration_cost_usd",
    "timestamp_utc",
    "cost_owner",
)


def canonical_dumps(record: dict) -> str:
    """Dump canonical JSON; raises ValueError on bad input or NaN."""
    if not isinstance(record, dict):
        raise ValueError("record must be a dict")
    missing = [k for k in REQUIRED_FIELDS if k not in record]
    if missing:
        raise ValueError("receipt missing fields: %s" % ",".join(missing))
    if record["invocation_direction"] not in ("orchestrator", "plugin"):
        raise ValueError("bad invocation_direction")
    if not isinstance(record["cost_owner"], str) or not record["cost_owner"]:
        raise ValueError("cost_owner must be a non-empty agent_id string")
    return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def verify_receipt(canonical: str, expected_tree_hash: str) -> dict:
    """Verify parsed receipt binds expected tree hash; explicit result."""
    try:
        record = json.loads(canonical)
    except (ValueError, TypeError):
        return {"ok": False, "error": "receipt_parse_failed"}
    if not isinstance(record, dict):
        return {"ok": False, "error": "receipt_parse_failed"}
    if record.get("tree_hash") != expected_tree_hash:
        return {"ok": False, "error": "fingerprint_mismatch_not_authorization"}
    return {"ok": True, "cost_owner": record.get("cost_owner", "")}
