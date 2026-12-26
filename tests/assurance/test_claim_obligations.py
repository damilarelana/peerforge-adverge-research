"""Claim-level formal obligations and commit-boundary gate."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from adverge import rocq4all_client
from adverge.assurance import claim_obligations, commit_gate, pipeline_gate


def _task(tmp_path: Path, claims, name="task") -> Path:
    root = tmp_path / name
    root.mkdir(parents=True, exist_ok=True)
    (root / "claims.json").write_text(json.dumps({"claim_source_map": claims}),
                                      encoding="utf-8")
    return root


def _checker_accept(path, dialect, timeout):
    return {"verdict": "ACCEPT", "accepted": True, "exit": 0,
            "input_sha256": "x"}


def _checker_reject(path, dialect, timeout):
    return {"verdict": "REJECT", "accepted": False, "exit": 1,
            "error": "kernel_rejected"}


def test_unformalized_claims_are_not_verified(tmp_path):
    task = _task(tmp_path, [
        {"claim_id": "c1", "text": "a prose claim"},
        {"claim_id": "c2", "text": "a second prose claim"},
    ])
    report = claim_obligations.verify_claim_obligations(task)
    assert report["status"] == "unverified"
    assert report["counts"]["total"] == 2
    assert report["counts"]["unformalized"] == 2
    assert report["ok"] is False
    assert report["residual_trust"]


def test_formal_export_is_checked_by_the_kernel(tmp_path):
    task = _task(tmp_path, [
        {"claim_id": "c1", "text": "x = 2",
         "formal_proof_export": "proofs/c1.ndjson", "formal_dialect": "lean"},
    ])
    (task / "proofs").mkdir()
    (task / "proofs/c1.ndjson").write_text("proof-bytes", encoding="utf-8")
    report = claim_obligations.verify_claim_obligations(task, checker=_checker_accept)
    assert report["status"] == "clean"
    assert report["counts"]["verified"] == 1
    assert report["claims"][0]["formal_export"] == "proofs/c1.ndjson"
    assert report["claims"][0]["kernel"]["accepted"] is True


def test_rejected_export_is_failed_and_unavailable_is_named(tmp_path):
    task = _task(tmp_path, [{"claim_id": "c1", "text": "x",
                             "formal_proof_export": "proofs/c1.ndjson"}])
    (task / "proofs").mkdir()
    (task / "proofs/c1.ndjson").write_text("bad", encoding="utf-8")
    rejected = claim_obligations.verify_claim_obligations(task, checker=_checker_reject)
    assert rejected["status"] == "failed"
    assert rejected["counts"]["failed"] == 1

    def unavailable(*_args, **_kwargs):
        raise rocq4all_client.Rocq4AllUnavailable("service absent")

    missing = claim_obligations.verify_claim_obligations(task, checker=unavailable)
    assert missing["status"] == "unavailable"
    assert missing["counts"]["unavailable"] == 1


def test_path_escape_is_refused(tmp_path):
    task = _task(tmp_path, [{"claim_id": "c1", "text": "x",
                             "formal_proof_export": "../outside.ndjson"}])
    report = claim_obligations.verify_claim_obligations(task, checker=_checker_accept)
    assert report["status"] == "unverified"
    assert report["claims"][0]["status"] == "invalid"
    assert report["claims"][0]["reason"] == "outside_task"


def test_pipeline_gate_blocks_unformalized_claims_when_requested(tmp_path, monkeypatch):
    task = _task(tmp_path, [{"claim_id": "c1", "text": "plain prose"}])
    result = {"status": "completed"}
    out = pipeline_gate.apply_assurance_gate(
        task, result, {"assurance": {"enabled": True},
                       "claim_assurance": {"enabled": True}})
    assert out["status"] == "failed"
    assert out["assurance"]["state"] == "failed"
    assert out["assurance"]["blocked"] is True
    assert out["assurance"]["claim_obligations"]["status"] == "unverified"


def test_pipeline_gate_attaches_verified_claims_and_commit_gate(tmp_path, monkeypatch):
    task = _task(tmp_path, [{"claim_id": "c1", "text": "x",
                             "formal_proof_export": "proofs/c1.ndjson"}])
    (task / "proofs").mkdir()
    (task / "proofs/c1.ndjson").write_text("proof-bytes", encoding="utf-8")

    def accept(path, **kwargs):
        return {"verdict": "ACCEPT", "accepted": True, "exit": 0}

    monkeypatch.setattr(rocq4all_client, "check_file", accept)
    result = {"status": "completed"}
    config = {"assurance": {"enabled": True},
              "claim_assurance": {"enabled": True,
                                  "require_formal_claims": True}}
    out = commit_gate.apply_commit_gate(task, result, config)
    assert out["status"] == "completed"
    assert out["assurance"]["claim_obligations"]["status"] == "clean"
    assert out["commit_gate"]["allowed"] is True
    assert out["commit_gate"]["blocked"] is False
    assert out["commit_gate"]["state"] == "no_formal_artifact"


def test_commit_gate_blocks_before_handoff(tmp_path):
    task = _task(tmp_path, [{"claim_id": "c1", "text": "plain prose"}])
    result = {"status": "completed"}
    out = commit_gate.apply_commit_gate(
        task, result, {"assurance": {"enabled": True},
                       "claim_assurance": {"enabled": True,
                                           "require_formal_claims": True}})
    assert out["commit_gate"]["allowed"] is False
    assert out["commit_gate"]["blocked"] is True
    assert out["status"] == "failed"
    assert out["assurance"]["state"] == "failed"
