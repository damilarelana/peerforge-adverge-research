"""Formal/math strictness inside the workflow adversarial gate."""
from pathlib import Path

from adverge.adversarial import formal_strictness as formal
from adverge.adversarial import workflow


def _passing_invoke(lane_id, prompt, context):
    return {"lane": lane_id, "verdict": "PASS", "violations": [], "notes": [], "gaps": []}


def test_non_math_work_passes_through():
    result = formal.evaluate_formal_strictness(
        artifact_text="A plain literature summary with no mathematical source.",
        task_dir=None,
        task_description="Summarise the uploaded policy notes.")
    assert result["applicable"] is False
    assert result["status"] == "not_applicable"
    assert result["violations"] == []


def test_lean_scan_is_comment_and_string_aware(tmp_path):
    safe = tmp_path / "Safe.lean"
    safe.write_text('-- zero sorry here\n/-- no native_decide -/\n'
                    'theorem ok : True := by\n  trivial\n', encoding="utf-8")
    clean = formal.evaluate_formal_strictness(task_dir=tmp_path)
    assert clean["status"] == "passed"
    assert clean["applicable"] is True

    bad = tmp_path / "Bad.lean"
    bad.write_text("theorem bad : False := by\n  sorry\n", encoding="utf-8")
    found = formal.evaluate_formal_strictness(task_dir=tmp_path)
    assert found["status"] == "findings"
    assert found["violations"][0]["category"] == "formal_lean_escape"
    assert found["violations"][0]["file"].endswith("Bad.lean")
    assert found["violations"][0]["line"] == 2


def test_python_verifier_exact_arithmetic_audit(tmp_path):
    clean = tmp_path / "verify_clean.py"
    clean.write_text("from fractions import Fraction\n"
                     "if Fraction(1, 2) != Fraction(2, 4):\n"
                     "    raise SystemExit(1)\n", encoding="utf-8")
    ok = formal.evaluate_formal_strictness(task_dir=tmp_path)
    assert ok["status"] == "passed"

    bad = tmp_path / "verify_bad.py"
    bad.write_text("ratio = 1 / 3\nassert ratio > 0\n", encoding="utf-8")
    found = formal.evaluate_formal_strictness(task_dir=tmp_path)
    assert found["status"] == "findings"
    titles = " ".join(v["title"] for v in found["violations"])
    assert "true division" in titles
    assert "bare assert" in titles


def test_latex_hygiene_detects_em_dash_and_typo(tmp_path):
    tex = tmp_path / "paper.tex"
    tex.write_text("\\documentclass{amsart}\n"
                   "A result---with an em dash.\n"
                   "Text\\begin{proof}\n", encoding="utf-8")
    result = formal.evaluate_formal_strictness(task_dir=tmp_path)
    assert result["status"] == "findings"
    titles = " ".join(v["title"] for v in result["violations"])
    assert "em dash" in titles.lower()
    assert "missing space" in titles


def test_workflow_gate_compounds_math_finding_over_critic_pass(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_ADVERSARIAL_AUTO", "1")
    (tmp_path / "Bad.lean").write_text(
        "theorem bad : False := by\n  sorry\n", encoding="utf-8")
    artifact = tmp_path / "report.md"
    artifact.write_text("We prove the theorem.\n\\begin{theorem}\nFalse\n\\end{theorem}\n",
                        encoding="utf-8")
    result = {
        "status": "completed",
        "final_output": str(artifact),
        "adversarial_review": None,
    }
    result.pop("adversarial_review")
    out = workflow.apply_workflow_gate(
        "task-math", "Prove the theorem.", result,
        task_dir=tmp_path, invoke=_passing_invoke)
    review = out["adversarial_review"]
    assert review["formal_strictness"]["status"] == "findings"
    assert review["verdict"] == "FAIL"
    assert out["status"] == "blocked"
    assert out["adversarial_review_blocked"] is True
    assert any(v["lane"] == "formal_strictness" for v in review["violations"])


def test_workflow_gate_non_math_receipt_is_not_modified(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_ADVERSARIAL_AUTO", "1")
    artifact = tmp_path / "report.md"
    artifact.write_text(
        "A policy summary with no math. The policy applies to all sites [1] and "
        "requires an annual audit with 12 checks recorded in the public register.\n\n"
        "| Measure | Value |\n|---|---:|\n| Sites | 12 |\n\n"
        "Source: [1] https://example.test/policy\n",
        encoding="utf-8")
    result = {"status": "completed", "final_output": str(artifact)}
    out = workflow.apply_workflow_gate(
        "task-plain", "Summarise the policy.", result,
        task_dir=tmp_path, invoke=_passing_invoke)
    review = out["adversarial_review"]
    assert review["formal_strictness"]["status"] == "not_applicable"
    assert out["status"] == "completed"
    assert out.get("adversarial_review_blocked") is not True
