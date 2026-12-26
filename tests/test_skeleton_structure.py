"""Part 364 — deterministic skeleton structure layer."""
from __future__ import annotations

import pytest

from adverge.skeleton import (Lifecycle, LifecycleError, SkeletonError,
                             check_draft, parse, score, validate)

GOOD = """
```yaml skeleton
modules:
  - name: math
    functions:
      - name: add
        signature: "def add(a: int, b: int) -> int:"
        requires: ["a >= 0"]
        ensures: ["result >= 0"]
        description: add two integers
```
"""

DRAFT = """
def add(a: int, b: int) -> int:
    return a + b
"""


def test_parse_hash_is_stable_and_validate_passes():
    a = parse(GOOD)
    b = parse(GOOD)
    assert a.hash == b.hash and a.hash
    report = validate(a)
    assert report["ok"] is True and report["function_count"] == 1
    assert 0.0 <= report["quality"]["score"] <= 1.0


def test_missing_contracts_lower_completeness_not_correctness():
    text = GOOD.replace('        requires: ["a >= 0"]\n', "").replace(
        '        ensures: ["result >= 0"]\n', "")
    report = validate(parse(text))
    assert report["quality"]["contract_completeness"] == 0.0


def test_malformed_and_oversized_skeletons_are_refused():
    with pytest.raises(SkeletonError) as exc:
        parse("no fence")
    assert exc.value.code == "SKEL_NO_FENCE"
    with pytest.raises(SkeletonError):
        parse("\n".join(["```yaml skeleton", "modules: []"] + ["# x"] * 210 + ["```"]))


def test_compliance_finds_missing_and_signature_drift():
    skeleton = parse(GOOD)
    assert check_draft(skeleton, DRAFT)["ok"] is True
    missing = check_draft(skeleton, "def other():\n    return 1\n")
    assert missing["ok"] is False and missing["violations"][0]["code"] == "SKEL_MISSING"
    drift = check_draft(skeleton, "def add(a):\n    return a\n")
    assert drift["ok"] is False and drift["violations"][0]["code"] == "SKEL_SIGNATURE"


def test_compliance_refuses_eval_and_syntax_errors():
    skeleton = parse(GOOD)
    insecure = check_draft(skeleton, DRAFT + "\neval('1')\n")
    assert any(v["code"] == "SKEL_SECURITY" for v in insecure["violations"])
    broken = check_draft(skeleton, "def add(:")
    assert broken["violations"][0]["code"] == "SKEL_SYNTAX"


def test_lifecycle_only_active_is_consumable():
    life = Lifecycle()
    assert life.consumable is False
    life.move("REVIEWED"); life.move("ACTIVE")
    assert life.consumable is True
    life.move("SUPERSEDED")
    with pytest.raises(LifecycleError):
        life.move("ACTIVE")


def test_run_plan_refuses_invalid_skeleton_before_generate(tmp_path):
    task = tmp_path / "tasks" / "task"
    task.mkdir(parents=True)
    (task / "skeleton.md").write_text("no fence", encoding="utf-8")
    from adverge.runner.engine import run_plan
    result = run_plan("task", "write add", {}, {}, root=tmp_path)
    assert result["status"] == "failed"
    assert result["error"] == "SKEL_NO_FENCE"


def test_signature_name_must_match_skeleton_name():
    bad = GOOD.replace("signature: \"def add(a: int, b: int) -> int:\"",
                       "signature: \"def sub(a: int, b: int) -> int:\"")
    report = validate(parse(bad))
    assert report["ok"] is False
    assert report["violations"][0]["code"] == "SKEL_SIGNATURE"


def test_duplicate_function_keys_are_refused():
    bad = GOOD.replace('        description: add two integers',
                       '        description: add two integers\n        description: again')
    with pytest.raises(SkeletonError) as exc:
        parse(bad)
    assert exc.value.code == "SKEL_SCHEMA"


def test_contracts_must_be_safe_expressions():
    bad = GOOD.replace('        ensures: ["result >= 0"]',
                       '        ensures: ["eval(1)"]')
    report = validate(parse(bad))
    assert report["ok"] is False
    assert any(v["code"] == "SKEL_SECURITY" for v in report["violations"])
    malformed = GOOD.replace('        ensures: ["result >= 0"]',
                             '        ensures: ["result >="]')
    report = validate(parse(malformed))
    assert any(v["code"] == "SKEL_CONTRACT" for v in report["violations"])


def test_compliance_refuses_attribute_eval():
    skeleton = parse(GOOD)
    result = check_draft(skeleton, DRAFT + "\nimport builtins\nbuiltins.eval('1')\n")
    assert any(v["code"] == "SKEL_SECURITY" for v in result["violations"])
