"""Claim status vocabulary, closure and retraction receipts."""
from __future__ import annotations

import hashlib
import json

import pytest

from adverge.adversarial import evidence
from adverge.literature import repair
from adverge.pipeline import provenance_ledger, strategy_lead


def _valid_receipt(tmp_path, name="retraction"):
    return evidence.bind_receipt(
        check="claim_check",
        cmd="in-process:claim-check",
        rc=0,
        payload={"observed": "counterexample", "value": 0},
        task_dir=tmp_path,
        name=name,
    )


def test_status_vocabulary_derives_weakest_input_and_closes_provenance():
    assert provenance_ledger.derive_status(
        ["LIVE_ACCEPTED", "LOCAL_MEASURED", "UNREVIEWED"]) == "UNREVIEWED"
    ledger = provenance_ledger.new_ledger()
    provenance_ledger.add_claim(ledger, provenance_ledger.make_claim(
        "source", value="1", instrument="local", scope="demo",
        status="LOCAL_MEASURED"))
    provenance_ledger.add_claim(ledger, provenance_ledger.make_claim(
        "derived", value="2", instrument="derive", scope="demo",
        inputs=["source"], status="LOCAL_MEASURED"))
    assert provenance_ledger.validate_ledger(ledger) == []

    bad = provenance_ledger.new_ledger()
    provenance_ledger.add_claim(bad, provenance_ledger.make_claim(
        "source", value="1", instrument="local", scope="demo",
        status="LOCAL_MEASURED"))
    provenance_ledger.add_claim(bad, provenance_ledger.make_claim(
        "derived", value="2", instrument="derive", scope="demo",
        inputs=["source"], status="STAGED_AUDITED"))
    errors = provenance_ledger.validate_ledger(bad)
    assert any("outranks its weakest input" in err for err in errors)


def test_retraction_requires_valid_receipt_and_rejects_causal_story(tmp_path):
    receipt = _valid_receipt(tmp_path)
    row = provenance_ledger.make_retraction(
        "claim-1", reason_code="counterexample", receipt=receipt,
        previous_status="LOCAL_MEASURED", reopening_condition="new data",
        task_dir=tmp_path)
    assert row["status"] == "KILLED"
    assert row["reason_code"] == "counterexample"
    assert provenance_ledger.validate_retraction(row, tmp_path) == []

    with pytest.raises(ValueError):
        provenance_ledger.make_retraction(
            "claim-2", reason_code="not_a_real_code", receipt=receipt,
            task_dir=tmp_path)
    bad = dict(row)
    bad["cause"] = "the model guessed this was caused by a stale cache"
    assert any("forbidden narrative field" in err
               for err in provenance_ledger.validate_retraction(bad, tmp_path))

    tampered = dict(receipt)
    (tmp_path / tampered["log_path"]).write_text('{"observed": "changed"}\n',
                                                 encoding="utf-8")
    with pytest.raises(ValueError):
        provenance_ledger.make_retraction(
            "claim-3", reason_code="counterexample", receipt=tampered,
            task_dir=tmp_path)


def test_strategy_lead_acceptance_record_carries_closed_claim_ledger(tmp_path):
    path = tmp_path / "report.md"
    path.write_text(
        "This report presents a reproducible evaluation of the proposed method "
        "with explicit methods, limitations and quantitative measurements for "
        "every included sample, including baseline comparison and sensitivity "
        "checks across the full cohort [1].\n",
        encoding="utf-8",
    )
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    receipt = {
        "verdict": "PASS",
        "artifact": {"path": str(path), "name": path.name, "sha256": digest},
    }
    out = strategy_lead.apply_strategy_lead(
        "acceptance-demo",
        {"status": "completed", "final_output": str(path),
         "adversarial_review": receipt},
        config={}, session_config={}, task_dir=tmp_path)
    record = out["strategy_lead"]
    ledger = record["claim_ledger"]
    assert ledger["schema"] == provenance_ledger.SCHEMA
    assert provenance_ledger.validate_ledger(ledger, tmp_path) == []
    artifact = next(row for row in ledger["claims"] if row["id"] == "artifact")
    assert artifact["status"] == "STAGED_AUDITED"
    assert record["decision"] == "approve"


def test_strategy_lead_holds_on_tampered_gate_evidence_receipt(tmp_path):
    path = tmp_path / "report.md"
    path.write_text(
        "This report presents a reproducible evaluation of the proposed method "
        "with explicit methods, limitations and quantitative measurements for "
        "every included sample, including baseline comparison and sensitivity "
        "checks across the full cohort [1].\n",
        encoding="utf-8",
    )
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    receipt = evidence.bind_receipt(
        check="adversarial_review",
        cmd="in-process:adverge.adversarial.workflow.apply_workflow_gate",
        rc=0,
        payload={"task_id": "tamper-demo", "verdict": "PASS"},
        task_dir=tmp_path,
        artifact_sha256=digest,
        name="tamper-demo",
    )
    gate_receipt = {
        "verdict": "PASS",
        "artifact": {"path": str(path), "name": path.name, "sha256": digest},
        "evidence_receipts": [receipt],
        "evidence_bound": evidence.summarize_receipts([receipt], tmp_path),
    }
    (tmp_path / receipt["log_path"]).write_text('{"tampered": true}\n',
                                                 encoding="utf-8")
    out = strategy_lead.apply_strategy_lead(
        "tamper-demo",
        {"status": "completed", "final_output": str(path),
         "adversarial_review": gate_receipt},
        config={}, session_config={}, task_dir=tmp_path)
    assert out["strategy_lead"]["decision"] == "hold"
    assert any("gate evidence receipt" in reason
               for reason in out["strategy_lead"]["reasons"])


def test_repair_lineage_records_retraction_receipt_for_rejected_stage(tmp_path):
    def evaluate(artifact):
        if "MUTANT" in artifact or "BAD" in artifact:
            return {
                "verdict": "FAIL",
                "blocking_count": 1,
                "tickets": [{
                    "id": "t1", "stage": "claims", "repairable": True,
                    "title": "bad claim", "clause": "claim must be supported",
                    "evidence": "unsupported", "remediation": "fix claim",
                }],
            }
        return {"verdict": "PASS", "blocking_count": 0, "tickets": []}

    result = repair.run_repair_loop(
        task="demo", contract="claim must be supported",
        upstream={}, stages={"claims": "BAD"},
        assemble=lambda stages: stages["claims"],
        evaluate=evaluate,
        stage_handlers={"claims": lambda packet: {"artifact": "MUTANT"}},
        stage_order=["claims"],
        validate_stage=lambda stage, before, after, packet: ["broken candidate"],
        max_rounds=1,
        workdir=tmp_path,
    )
    ledger = result["claim_ledger"]
    assert provenance_ledger.validate_ledger(ledger, tmp_path) == []
    retractions = ledger["retractions"]
    assert len(retractions) == 1
    assert retractions[0]["status"] == "KILLED"
    assert retractions[0]["reason_code"] == "validation_rejected"
    assert retractions[0]["evidence_receipt"]["log_sha256"]
    assert result.get("claim_ledger_errors") in (None, [])
    saved = json.loads((tmp_path / "repair_lineage.json").read_text(encoding="utf-8"))
    assert saved["claim_ledger"]["retractions"][0]["claim_id"] == "stage:claims:round1"
