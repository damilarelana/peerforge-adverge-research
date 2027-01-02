"""CHK-396..410 (representative executable subset): PART 293 offload + branches."""
from __future__ import annotations


def test_threshold_strict(tmp_path):
    from adverge.core.context_offload import should_offload
    assert should_offload("a" * 6000) is False
    assert should_offload("a" * 6001) is True


def test_offload_roundtrip(tmp_path):
    from adverge.core.context_offload import offload_tool_result, materialize_ref
    ref = offload_tool_result("b" * 7000, "s1", tmp_path)
    assert ref["size"] == 7000 and ref["ref"].startswith("tool_result_ref:")
    assert materialize_ref(ref["ref_id"], tmp_path) == b"b" * 7000


def test_offload_missing_traversal(tmp_path):
    from adverge.core.context_offload import materialize_ref
    assert materialize_ref("nope", tmp_path) is None
    assert materialize_ref("../x", tmp_path) is None


def test_offload_dedup(tmp_path):
    from adverge.core.context_offload import offload_tool_result
    a = offload_tool_result("same", "s", tmp_path)
    b = offload_tool_result("same", "s", tmp_path)
    assert a["ref_id"] == b["ref_id"]


def test_compaction_preserves_tail():
    from adverge.core.context_offload import compact_context
    msgs = [{"role": "u", "content": "m%d" % i} for i in range(10)]
    out = compact_context(msgs)
    assert len(out) == 5 and out[-1]["content"] == "m9"
    assert compact_context(msgs[:3]) == msgs[:3]


def test_branch_lifecycle(tmp_path, monkeypatch):
    import adverge.core.session_branch as sb
    monkeypatch.setattr(sb, "BRANCH_LEDGER", tmp_path / "br.jsonl")
    b = sb.create_branch("root", "sess1", "explore")
    assert b["ok"] is True
    assert sb.list_children("root", "sess1") == [b["branch_id"]]
    view = tmp_path / "view.json"
    assert sb.switch_to(b["branch_id"], view)["ok"] is True
    d = sb.diff_against_parent(b["branch_id"], "sess1")
    assert d["ok"] and d["parent_id"] == "root"
    assert sb.diff_against_parent("br_missing", "sess1")["ok"] is False


def test_branch_quota(tmp_path, monkeypatch):
    import adverge.core.session_branch as sb
    monkeypatch.setattr(sb, "BRANCH_LEDGER", tmp_path / "br.jsonl")
    for i in range(32):
        assert sb.create_branch("root", "s", "b%d" % i)["ok"] is True
    assert sb.create_branch("root", "s", "overflow")["ok"] is False
