"""CHK-376..395 (representative executable subset): PART 292 autoenv mechanisms."""
from __future__ import annotations

import time

SOL = "def add(a, b):\n    return a + b\n"
GOOD = "def main():\n    import solution\n    return solution.add(2, 3) == 5\n"
TRIVIAL = "def main():\n    return True\n"


def test_grader_validated(tmp_path):
    from adverge.verification.grader_validator import validate_grader
    v = validate_grader(SOL, GOOD, tmp_path)
    assert v["status"] == "VALIDATED" and len(v["grader_hash"]) == 16


def test_grader_trivial_rejected(tmp_path):
    from adverge.verification.grader_validator import validate_grader
    v = validate_grader(SOL, TRIVIAL, tmp_path)
    assert v["status"] == "REJECTED" and "trivial" in v["reason"]


def test_grader_empty_rejected(tmp_path):
    from adverge.verification.grader_validator import validate_grader
    assert validate_grader("", GOOD, tmp_path)["status"] == "REJECTED"


def test_grader_hash_deterministic(tmp_path):
    from adverge.verification.grader_validator import validate_grader
    assert validate_grader(SOL, GOOD, tmp_path)["grader_hash"] == \
        validate_grader(SOL, GOOD, tmp_path)["grader_hash"]


def test_harvest_gates(tmp_path):
    from adverge.core.skill_harvester import propose_skill_harvest
    assert propose_skill_harvest("l", "print(1)", 2, tmp_path)["status"] == "REJECTED"
    r = propose_skill_harvest("evil", "write adverge/core/x", 5, tmp_path)
    assert r["status"] == "REJECTED" and "adverge/core" in r["reason"]
    assert propose_skill_harvest("Bad Name!", "print(1)", 5, tmp_path)["status"] == "REJECTED"


def test_harvest_promote_and_reload(tmp_path):
    from adverge.core.skill_harvester import propose_skill_harvest
    from adverge.core.skill_registry import load_skill
    h = propose_skill_harvest("linter", "print('lint')", 3, tmp_path,
                              ledger_path=tmp_path / "skills_harvest.jsonl")
    assert h["status"] == "PROMOTED"
    assert load_skill("harvested_linter", tmp_path)["name"] == "linter"


def test_frontier_admit_collision_reject(tmp_path, monkeypatch):
    import adverge.observability.frontier_generator as fg
    monkeypatch.chdir(tmp_path)
    now = time.time()
    t = fg.build_frontier_task("trace-A", "catA", GOOD, SOL, now=now)
    assert t["status"] == "ADMITTED"
    t2 = fg.build_frontier_task("trace-A", "catA", GOOD, SOL, now=now)
    assert t2["status"] == "EXISTS" and t2["path"] == t["path"]
    t3 = fg.build_frontier_task("trace-B", "catA", TRIVIAL, SOL, now=now + 1)
    assert t3["status"] == "REJECTED"


def test_frontier_rate_gate():
    from adverge.observability.frontier_generator import due_categories, _task_id
    assert due_categories({}, ["c"]) == ["c"]
    assert due_categories({"c": time.time()}, ["c"]) == []
    assert _task_id("s", 123.0) == _task_id("s", 123.0)
