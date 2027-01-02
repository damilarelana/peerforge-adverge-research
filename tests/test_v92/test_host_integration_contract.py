"""v9.2 conformance: host-integration direction + capacity + nesting (T-HI)."""

from __future__ import annotations

import pytest

from adverge.host_integration.direction_contract import create_task_record, check_immutable
from adverge.host_integration.capacity_lock import resolve_capacity, can_admit
from adverge.host_integration.nested_invocation_guard import check_depth
from adverge.host_integration.receipt_protocol_v2 import canonical_dumps, verify_receipt


def test_direction_immutable():
    rec = create_task_record("t1", "orchestrator")
    assert rec["invocation_direction"] == "orchestrator"
    assert check_immutable(rec, "plugin")["ok"] is False


def test_plugin_requires_ack():
    with pytest.raises(ValueError):
        create_task_record("t2", "plugin")
    rec = create_task_record("t2", "plugin", plugin_ack=True)
    assert "best-effort" in rec["banner"]


def test_capacity_lock_authoritative():
    assert resolve_capacity(4)["source"] == "capacity.lock"
    assert resolve_capacity(None)["audit"] == "capacity_lock_missing"
    assert can_admit(3, 4) is True
    assert can_admit(4, 4) is False


def test_nesting_cap():
    assert check_depth(0)["ok"] is True
    assert check_depth(2) == {"ok": False, "error": "nested_invocation_denied", "max_depth": 2}


def test_receipt_binds_cost():
    rec = {
        "repo_id": "r", "tree_hash": "abc", "invocation_direction": "orchestrator",
        "agent_ids": ["a"], "effective_quorum": 1, "filter_layers": [],
        "paper_grounding_ran": False, "host_integration_cost_usd": 0.0,
        "timestamp_utc": "2026-01-01T00:00:00Z", "cost_owner": "a",
    }
    canon = canonical_dumps(rec)
    assert verify_receipt(canon, "abc")["ok"] is True
    assert verify_receipt(canon, "zzz")["ok"] is False
