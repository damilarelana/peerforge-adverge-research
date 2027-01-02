"""Branch diff returns a real bounded delta and ledger defaults use state root."""
from __future__ import annotations

from adverge.paths import state_location


def test_branch_diff_reports_bounded_message_and_ref_delta(tmp_path, monkeypatch):
    import adverge.core.session_branch as sb

    monkeypatch.setattr(sb, "BRANCH_LEDGER", tmp_path / "branches.jsonl")
    parent = sb.create_branch("root", "s1", "parent", message_count=10,
                              refs=["a.py", "b.py"])
    child = sb.create_branch(parent["branch_id"], "s1", "child",
                             message_count=14, refs=["b.py", "c.py"])
    diff = sb.diff_against_parent(child["branch_id"], "s1")
    assert diff["ok"] is True
    assert diff["parent_id"] == parent["branch_id"]
    assert diff["message_count"] == {"branch": 14, "parent": 10, "delta": 4}
    assert diff["message_delta"] == 4
    assert diff["refs_added"] == ["c.py"]
    assert diff["refs_removed"] == ["a.py"]
    assert diff["refs"]["branch_count"] == 2
    assert diff["available"] is True
    assert diff["truncated"] is False
    assert diff["children"] == []


def test_branch_diff_is_honest_without_metadata_and_bounds_large_refs(tmp_path, monkeypatch):
    import adverge.core.session_branch as sb

    monkeypatch.setattr(sb, "BRANCH_LEDGER", tmp_path / "branches.jsonl")
    parent = sb.create_branch("root", "s2", "parent", refs=["ref-%03d" % i for i in range(70)])
    assert len(parent["record"]["refs"]) == sb.MAX_DIFF_REFS
    assert parent["record"]["refs_truncated"] is True
    diff = sb.diff_against_parent(parent["branch_id"], "s2")
    assert diff["message_delta"] is None
    assert diff["message_count"] == {"branch": None, "parent": None, "delta": None}
    assert diff["available"] is True
    assert diff["truncated"] is True

    bare = sb.create_branch("root", "s3", "bare")
    d2 = sb.diff_against_parent(bare["branch_id"], "s3")
    assert d2["available"] is False
    assert d2["message_delta"] is None
    assert d2["refs_added"] == [] and d2["refs_removed"] == []


def test_branch_and_calibration_ledgers_default_outside_the_checkout(monkeypatch, tmp_path):
    import adverge.calibration.tracker as tracker
    import adverge.core.session_branch as sb

    assert sb.BRANCH_LEDGER.is_absolute()
    assert tracker.LEDGER.is_absolute()
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    assert state_location("adverge/ledger/branches.jsonl") == tmp_path / "state" / "ledger" / "branches.jsonl"
    assert state_location("adverge/ledger/calibration.jsonl") == tmp_path / "state" / "ledger" / "calibration.jsonl"
    source = open(sb.__file__, encoding="utf-8").read()
    assert "state_location" in source
    assert 'Path("adverge/ledger/branches.jsonl")' not in source
    from adverge import state_overrides
    assert state_overrides.STATE_ATTRIBUTES["adverge.calibration.tracker"]["LEDGER"] == \
        "adverge/ledger/calibration.jsonl"
    assert state_overrides.STATE_ATTRIBUTES["adverge.core.session_branch"]["BRANCH_LEDGER"] == \
        "adverge/ledger/branches.jsonl"
