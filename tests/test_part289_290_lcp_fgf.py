"""CHK-306..345 (representative executable subset): PART 289 LCP + PART 290 FGF."""
from __future__ import annotations

VER = {"pytest": 0, "coverage_line": 0.9, "coverage_branch": 0.8,
       "canary_all_failed": True, "mypy_exit": 0, "ruff_exit": 0}


def test_confidence_and_capture(monkeypatch, tmp_path):
    import adverge.learning.lesson_capture as lc
    monkeypatch.setattr(lc, "LEDGER", tmp_path / "lessons.jsonl")
    assert lc._confidence(VER) == 1.0
    # SHR-05 gave the ledger a recurrence search, and a search needs a line long
    # enough to be a signal: the old two-word fixture is now refused by design
    # (`no_recurrence_spec`), so the probe uses code-shaped evidence.
    les = lc.capture_lesson("t1", "catA", "w",
                            "    if retries > 3: give_up()\n    return ok\n",
                            ["    return ok\n"], VER)
    assert les and "give_up" in les["lesson"]
    assert (les.get("search") or {}).get("scope") == "tree"
    assert lc.capture_lesson("t1", "catA", "w", "same\n", ["same\n"], VER) is None
    assert lc._has_banned("uses [REMOVED:[REMOVED:codex]] harness") is True


def test_coverage_missing_bounded():
    from adverge.learning.coverage_injection import check_coverage, format_coverage_note
    assert check_coverage("draft mentions alpha", {"output": ["alpha", "beta"]}) == ["beta"]
    assert check_coverage("", {"output": ["x"]}) == []
    note = format_coverage_note("a1", ["beta"])
    assert "beta" in note and format_coverage_note("a1", []) == ""


def test_entropy_and_determinism(monkeypatch, tmp_path):
    import adverge.calibration.tracker as tr
    import adverge.calibration.reporter as rp
    monkeypatch.setattr(tr, "LEDGER", tmp_path / "cal.jsonl")
    assert rp._info(0.5) == 1.0 and rp._info(0.0) == 0.0 and rp._info(1.0) == 0.0
    for _ in range(5):
        tr.record_run("taskS", "catA", VER)
    rep = rp.compute_report()
    stale = [t for t in rep["tasks"] if t["task_id"] == "taskS"]
    assert stale and stale[0]["flag"] == "stale"
    r1, r2 = rp.compute_report(), rp.compute_report()
    r1.pop("generated_at", None)
    r2.pop("generated_at", None)
    assert r1 == r2


def test_bridge_absent_atlas(monkeypatch, tmp_path):
    import adverge.calibration.research_bridge as rb
    monkeypatch.setattr(rb, "ATLAS_PATH", tmp_path / "no_atlas.json")
    assert rb.get_failure_topics() == []
