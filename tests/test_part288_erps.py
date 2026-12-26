"""CHK-276..305 (representative executable subset): PART 288 ERPS."""
from __future__ import annotations

import json


def test_grounding_tiers():
    from adverge.epistemic.grounding_filter import classify_objection
    t, _ = classify_objection({"evidence": "test_login failed AssertionError", "suggestion": "fix"})
    assert t == "grounded"
    t, _ = classify_objection({"evidence": "could fail in theory, might break", "suggestion": "guards"})
    assert t == "hypothetical"
    assert classify_objection("nope")[0] == "malformed"


def test_filter_counts_no_silent_drop(tmp_path):
    from adverge.epistemic.grounding_filter import filter_critique
    crit = tmp_path / "crit.json"
    crit.write_text(json.dumps({"objections": [
        {"evidence": "see file a.py:10 AssertionError", "suggestion": "x"},
        {"evidence": "could potentially fail", "suggestion": "y"}]}))
    summary = filter_critique(crit)
    assert summary["grounded"] == 1 and summary["hypothetical"] == 1


def test_gate_clean_and_unknown_fail_closed(tmp_path):
    from adverge.architecture.invariant_gate import InvariantGate
    (tmp_path / "data.json").write_text(json.dumps({"count": 2}))
    manifest = {"invariants": [
        {"id": "T-MAX", "text": "cap",
         "check": {"type": "max_value", "path": "data.json", "json_pointer": "/count", "max": 4}},
        {"id": "T-PAT", "text": "clean",
         "check": {"type": "no_pattern", "paths": ["*.json"], "forbidden_patterns": ["zzz_nope"]}}]}
    mp = tmp_path / "inv.yaml"
    mp.write_text(json.dumps(manifest))
    ok, viols = InvariantGate(mp, tmp_path).check()
    assert ok is True and viols == []
    manifest["invariants"].append({"id": "T-UNK", "text": "u", "check": {"type": "bogus"}})
    mp.write_text(json.dumps(manifest))
    ok, viols = InvariantGate(mp, tmp_path).check()
    assert ok is False and any(v["id"] == "T-UNK" for v in viols)


def test_gate_missing_manifest_empty_pass(tmp_path):
    from adverge.architecture.invariant_gate import InvariantGate
    ok, viols = InvariantGate(tmp_path / "missing.yaml", tmp_path).check()
    assert ok is True


def test_changeset_dedup_and_overlap(tmp_path, monkeypatch):
    import adverge.epistemic.changesets as cs
    monkeypatch.setattr(cs, "BLOB_ROOT", tmp_path / "b")
    monkeypatch.setattr(cs, "CHANGESET_LEDGER", tmp_path / "c.jsonl")
    (tmp_path / "dp.py").write_text("print('v0')\n")
    (tmp_path / "da.py").write_text("print('v0')\nprint('v1')\n")
    (tmp_path / "db.py").write_text("print('v0')\nprint('v1')\n")
    cp = cs.record_changeset("t", "a", 0, "gen", tmp_path / "dp.py")
    ca = cs.record_changeset("t", "a", 1, "rev", tmp_path / "da.py", cp)
    cb = cs.record_changeset("t", "b", 1, "rev", tmp_path / "db.py", cp)
    assert isinstance(ca, str) and ca != cp
    assert cs.changeset_overlap_score(ca, cb) == 1.0
