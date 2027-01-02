"""Executable math-scoped final verification and referee receipt contracts."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from adverge.adversarial import workflow
from adverge.pipeline import final_verification as final


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _passing_invoke(lane, prompt, context):
    return {"lane": lane, "verdict": "PASS", "violations": [], "notes": [], "gaps": []}


def test_non_math_passes_through_without_effect(tmp_path):
    result = final.evaluate_final_verification(
        artifact_text="A plain literature summary with no math.",
        task_dir=tmp_path, task_description="Summarise the uploaded policy notes.")
    assert result["applicable"] is False
    assert result["status"] == "not_applicable"
    assert result["violations"] == []
    assert result["ok"] is True


def test_python_verifier_replay_passes_and_detects_mode_mismatch(tmp_path):
    good = tmp_path / "verify_good.py"
    good.write_text("from fractions import Fraction\nprint(Fraction(1, 2))\n",
                    encoding="utf-8")
    passed = final.replay_python_verifier(good, timeout_s=10)
    assert passed["ok"] is True
    assert len(passed["modes"]) == 2

    bad = tmp_path / "verify_bad.py"
    bad.write_text("print('normal' if __debug__ else 'optimized')\n",
                   encoding="utf-8")
    failed = final.replay_python_verifier(bad, timeout_s=10)
    assert failed["ok"] is False
    assert any("stdout mismatch" in err for err in failed["errors"])


def test_python_replay_json_float_guard(tmp_path):
    script = tmp_path / "verify_json.py"
    script.write_text("import json\nprint(json.loads('{\"x\": 1.5}'))\n",
                      encoding="utf-8")
    result = final.replay_python_verifier(script, timeout_s=10)
    assert result["ok"] is False
    assert any("JSON" in err or "float" in err for err in result["errors"])


def test_lean_missing_toolchain_fails_closed(tmp_path, monkeypatch):
    (tmp_path / "Proof.lean").write_text("theorem t : True := by trivial\n",
                                         encoding="utf-8")
    monkeypatch.setattr(final.shutil, "which", lambda name: None)
    result = final.check_lean_project(tmp_path, require_lake=True)
    assert result["applicable"] is True
    assert result["status"] == "failed"
    assert any("lake" in err for err in result["errors"])


def test_axiom_allowlist_requires_report_and_standard_axioms():
    ok = ("'main' does not depend on any axioms\n")
    assert final.check_axioms_text(ok) == []
    standard = ("'main' depends on axioms: [propext, Classical.choice, Quot.sound]\n")
    assert final.check_axioms_text(standard) == []
    assert final.check_axioms_text("") != []
    bad = ("'main' depends on axioms: [propext, sorryAx]\n")
    assert any("sorryAx" in err for err in final.check_axioms_text(bad))


def _math_project(tmp_path: Path, *, same_family: bool = False,
                  mutation_rejected: int = 10) -> str:
    (tmp_path / "paper.tex").write_text(
        "\\documentclass{amsart}\n\\begin{theorem}An exact bound holds [1].\\end{theorem}\n",
        encoding="utf-8")
    (tmp_path / "data.csv").write_text("n,value\n1,1/2\n", encoding="utf-8")
    verifier = tmp_path / "verify_ok.py"
    verifier.write_text(
        "from fractions import Fraction\n"
        "if Fraction(1, 2) != Fraction(2, 4):\n"
        "    raise SystemExit(1)\n"
        "print('ok')\n", encoding="utf-8")
    clean = tmp_path / "clean_room.py"
    clean.write_text("from fractions import Fraction\nprint(Fraction(1, 2))\n",
                     encoding="utf-8")
    hostile = {
        "verdict": "PASS",
        "builder_family": "family-a",
        "model_family": "family-a" if same_family else "family-b",
        "verifier_path": "verify_ok.py",
        "verifier_sha256": _sha(verifier),
        "mutation_controls": {"total": 10, "rejected": mutation_rejected},
    }
    blind = {
        "verdict": "ACCEPT",
        "independent_of_author": True,
        "author_code_visible": False,
        "isolated_inputs": ["paper.tex", "data.csv"],
        "clean_room_script": "clean_room.py",
        "checker_sha256": _sha(clean),
        "reproduced_margins": ["1/2"],
        "negative_controls": {"total": 5, "rejected": 5},
    }
    (tmp_path / "hostile_striker.json").write_text(
        json.dumps(hostile), encoding="utf-8")
    (tmp_path / "blind_referee.json").write_text(
        json.dumps(blind), encoding="utf-8")
    return "family-a"


def test_valid_hostile_and_blind_receipts_pass_final_verification(tmp_path):
    builder = _math_project(tmp_path)
    config = {"final_verification": {"require_lake": False, "timeout_s": 10}}
    result = final.evaluate_final_verification(
        artifact_text="An exact bound holds.", task_dir=tmp_path,
        config=config, task_description="Prove the exact bound.",
        builder_family=builder)
    assert result["applicable"] is True
    assert result["status"] == "passed"
    assert result["ok"] is True


def test_referee_requires_cross_family_and_full_mutation_rejection(tmp_path):
    builder = _math_project(tmp_path, same_family=True, mutation_rejected=9)
    config = {"final_verification": {"require_lake": False, "timeout_s": 10}}
    result = final.evaluate_final_verification(
        artifact_text="An exact bound holds.", task_dir=tmp_path,
        config=config, task_description="Prove the exact bound.",
        builder_family=builder)
    assert result["status"] == "findings"
    titles = " ".join(row["title"] for row in result["violations"])
    assert "different model family" in titles
    assert "mutation controls" in titles


def test_blind_referee_rejects_author_code_in_isolated_inputs(tmp_path):
    builder = _math_project(tmp_path)
    receipt = json.loads((tmp_path / "blind_referee.json").read_text())
    receipt["isolated_inputs"] = ["paper.tex", "solve.py"]
    (tmp_path / "blind_referee.json").write_text(json.dumps(receipt), encoding="utf-8")
    config = {"final_verification": {"require_lake": False, "timeout_s": 10}}
    result = final.evaluate_final_verification(
        artifact_text="An exact bound holds.", task_dir=tmp_path,
        config=config, task_description="Prove the exact bound.",
        builder_family=builder)
    assert result["status"] == "findings"
    assert any("non-paper/raw" in row["title"] for row in result["violations"])


def test_workflow_gate_runs_math_verification_and_content_gate(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_ADVERSARIAL_AUTO", "1")
    artifact = tmp_path / "paper.tex"
    artifact.write_text(
        "\\documentclass{amsart}\n\\begin{theorem}An exact bound holds [1].\\end{theorem}\n",
        encoding="utf-8")
    (tmp_path / "verify_bad.py").write_text(
        "print('normal' if __debug__ else 'optimized')\n", encoding="utf-8")
    result = {"status": "completed", "final_output": str(artifact)}
    out = workflow.apply_workflow_gate(
        "task-math-final", "Prove the exact bound.", result,
        config={"final_verification": {"require_lake": False, "require_referee": False}},
        task_dir=tmp_path, invoke=_passing_invoke)
    review = out["adversarial_review"]
    assert review["verdict"] == "FAIL"
    assert review["final_verification"]["status"] == "findings"
    assert any(v["category"] == "final_verification" for v in review["violations"])
    assert out["status"] == "blocked"


def test_workflow_gate_content_gate_blocks_stub_and_empty_artifacts(tmp_path,
                                                                  monkeypatch):
    monkeypatch.setenv("ADVERGE_ADVERSARIAL_AUTO", "1")
    for index, text in enumerate(("verified candidate", "")):
        path = tmp_path / "report.md"
        path.write_text(text, encoding="utf-8")
        result = {"status": "completed", "final_output": str(path)}
        out = workflow.apply_workflow_gate(
            "task-content-%d" % index, "Deliver a report.", result,
            config={}, task_dir=tmp_path, invoke=_passing_invoke)
        review = out["adversarial_review"]
        assert review["verdict"] == "FAIL"
        assert review["substantive_evidence"]["status"] == "fail"
        assert any(v["category"] == "content_evidence" for v in review["violations"])
        assert out["status"] == "blocked"
