"""Mutant, specificity and positive-ablation checks for deterministic gates.

These tests are the anti-vacuity harness for the adversarial and verification
gates: each gate must kill a real mutant, stay silent on a benign specificity
control, and change output when the evidence target is ablated.
"""
from __future__ import annotations

import hashlib
import json

from adverge.adversarial import contract, evidence, workflow
from adverge.pipeline import final_verification, substantive_evidence


def _diff(added_line: str, path: str = "app.py") -> str:
    return (
        "diff --git a/%s b/%s\n"
        "--- a/%s\n"
        "+++ b/%s\n"
        "@@ -1 +1 @@\n"
        "-old = 1\n"
        "+%s\n" % (path, path, path, path, added_line)
    )


def _lane_json(lane: str) -> str:
    return json.dumps({
        "lane": lane,
        "verdict": "PASS",
        "violations": [],
        "notes": [],
        "gaps": [],
    })


def test_contract_gate_kills_forbidden_mutant_and_keeps_specificity_control():
    parsed = contract.load_contract(
        spec_text="MUST NOT import `dangerous_module`.")
    benign = _diff("safe_value = 2  # harmless whitespace/comment control")
    assert contract.check_diff(benign, parsed) == []
    mutant = _diff("import dangerous_module")
    found = contract.check_diff(mutant, parsed)
    assert found and any(row["category"] == "spec_negation" for row in found)
    assert all(row["deterministic"] is True for row in found)


def test_required_term_positive_ablation_changes_gate_output():
    parsed = contract.load_contract(
        contract={"title": "feature", "required_terms": ["feature_flag"]})
    baseline = _diff("feature_flag = True")
    assert contract.check_diff(baseline, parsed) == []
    ablated = _diff("other_flag = True")
    found = contract.check_diff(ablated, parsed)
    assert any(row["category"] == "required_term" for row in found)


def test_substantive_gate_positive_ablation_and_benign_specificity(tmp_path):
    good = tmp_path / "report.md"
    text = (
        "This report evaluates the proposed treatment across a controlled cohort "
        "and reports the observed outcome with transparent methods, limitations "
        "and explicit quantitative measurements for every included sample [1].\n"
    )
    good.write_text(text, encoding="utf-8")
    baseline = substantive_evidence.evaluate_substantive_evidence(
        artifact_path=good, task_dir=tmp_path, config={}, session_config={})
    assert baseline["ok"] is True
    assert baseline["metrics"]["citations"] >= 1

    benign = tmp_path / "report-benign.md"
    benign.write_text("  \n" + text + "\n", encoding="utf-8")
    control = substantive_evidence.evaluate_substantive_evidence(
        artifact_path=benign, task_dir=tmp_path, config={}, session_config={})
    assert control["ok"] is True

    ablated = tmp_path / "report-ablated.md"
    ablated.write_text(text.replace("[1]", ""), encoding="utf-8")
    killed = substantive_evidence.evaluate_substantive_evidence(
        artifact_path=ablated, task_dir=tmp_path, config={}, session_config={})
    assert killed["ok"] is False
    assert any("concrete evidence" in reason for reason in killed["reasons"])

    stub = tmp_path / "stub.md"
    stub.write_text("TBD placeholder", encoding="utf-8")
    assert substantive_evidence.evaluate_substantive_evidence(
        artifact_path=stub, task_dir=tmp_path, config={}, session_config={})["ok"] is False


def test_axiom_verification_kills_sorry_mutant_and_passes_standard_axioms():
    harmless = "'main' depends on axioms: [propext, Classical.choice, Quot.sound]"
    assert final_verification.check_axioms_text(harmless) == []
    mutant = "'main' depends on axioms: [propext, sorryAx]"
    errors = final_verification.check_axioms_text(mutant)
    assert any("non-standard axiom" in err and "sorryAx" in err for err in errors)
    ablated = final_verification.check_axioms_text("(no report emitted)")
    assert any("no `#print axioms` report found" in err for err in ablated)


def test_evidence_receipt_roundtrip_and_tamper_detection(tmp_path):
    receipt = evidence.bind_receipt(
        check="demo_check",
        cmd="in-process:demo",
        rc=0,
        payload={"value": 42, "ok": True},
        task_dir=tmp_path,
        name="demo",
    )
    assert receipt["log_path"].startswith("gate_receipts/")
    assert evidence.validate_receipt(receipt, tmp_path)["ok"] is True
    (tmp_path / receipt["log_path"]).write_text('{"value": 7}\n', encoding="utf-8")
    broken = evidence.validate_receipt(receipt, tmp_path)
    assert broken["ok"] is False
    assert any("digest mismatch" in err for err in broken["errors"])

    inline = evidence.bind_receipt(
        check="inline", cmd="in-process:demo", rc=1,
        payload={"value": 1}, task_dir=None)
    assert inline["storage"] == "inline"
    assert evidence.validate_receipt(inline)["ok"] is True


def test_workflow_gate_emits_verifiable_evidence_receipts(tmp_path, monkeypatch):
    monkeypatch.delenv("ADVERGE_ADVERSARIAL_AUTO", raising=False)
    path = tmp_path / "report.md"
    path.write_text(
        "This report presents a reproducible evaluation of the proposed method "
        "with explicit methods, limitations and quantitative measurements for "
        "every included sample, including baseline comparison and sensitivity "
        "checks across the full cohort [1].\n",
        encoding="utf-8",
    )
    original = path.read_bytes()
    result = {
        "task_id": "task-evidence",
        "status": "completed",
        "final_output": str(path),
    }
    out = workflow.apply_workflow_gate(
        "task-evidence",
        "Produce a substantive report with explicit evidence.",
        result,
        config={},
        task_dir=tmp_path,
        invoke=lambda lane, prompt, context: _lane_json(lane),
        timeout=5,
    )
    report = out["adversarial_review"]
    receipts = report.get("evidence_receipts") or []
    checks = {row.get("check") for row in receipts}
    assert {"adversarial_review", "substantive_evidence",
            "formal_strictness", "final_verification"} == checks
    assert len(receipts) == 4
    assert report["evidence_bound"]["ok"] is True
    assert report["evidence_bound"]["receipt_count"] == 4
    for receipt in receipts:
        assert evidence.validate_receipt(receipt, tmp_path)["ok"] is True
        assert receipt["log_path"].startswith("gate_receipts/")
        assert receipt["artifact_sha256"] == hashlib.sha256(
            path.read_bytes()).hexdigest()
    assert "## Evidence receipts" in (tmp_path / "adversarial_review.md").read_text(
        encoding="utf-8")
    assert path.read_bytes() == original
    assert hashlib.sha256(original).hexdigest() == report["artifact"]["sha256"]
