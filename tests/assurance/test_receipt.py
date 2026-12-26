"""Tests for portable assurance receipts and the standalone second-host verifier.

No network, no Lean toolchain and no writes outside ``tmp_path``: the checker
evidence is a plain mapping and the artifact bytes are tiny test files.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from adverge.assurance import receipt, statement_fidelity, _util

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


REPO_ROOT = _repo_root(2)
STANDALONE = REPO_ROOT / "development" / "code" / "scripts" / "verify_assurance_receipt.py"
CLEAN_LEAN = "theorem main_thm : True := by trivial\n"


def _checker(verdict="pass", exit_code=0, identity="tiny-checker"):
    return {
        "identity": identity,
        "command": ["/bin/sh", "verify.sh"],
        "exit": exit_code,
        "verdict": verdict,
    }


def _artifact(artifact, *, files=None):
    payload = {
        "Main.lean": CLEAN_LEAN,
        "verify.sh": "#!/bin/sh\nexit 0\n",
    }
    payload.update(files or {})
    return artifact(payload)


def _build(artifact, *, verdict="pass", checker=None, **kwargs):
    root = _artifact(artifact)
    record = receipt.build_receipt(root, checker or _checker(), verdict, **kwargs)
    return root, record


def _cli(*argv):
    return subprocess.run(
        [sys.executable, "-m", "adverge.assurance.receipt", *argv],
        capture_output=True, text=True, cwd=str(REPO_ROOT))


def _standalone(*argv, cwd):
    return subprocess.run([sys.executable, "-I", str(STANDALONE), *argv],
                          capture_output=True, text=True, cwd=str(cwd))


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def test_build_receipt_has_required_fields_and_schema(artifact):
    root, record = _build(artifact, main_theorem="main_thm")
    for field in receipt.REQUIRED_FIELDS:
        assert field in record, field
    assert record["schema"] == receipt.RECEIPT_SCHEMA
    # artifact binding: file list + sha256 map + tree sha256
    artifact_block = record["artifact"]
    assert artifact_block["file_count"] == 2
    assert [entry["path"] for entry in artifact_block["files"]] == [
        "Main.lean", "verify.sh"]
    assert set(artifact_block["sha256"]) == {"Main.lean", "verify.sh"}
    assert artifact_block["tree_sha256"] == _util.manifest_digest(
        _util.tree_manifest(root))
    # checker identity / argv hash / exit / verdict
    checker = record["checker"]
    assert checker["identity"] == "tiny-checker"
    assert checker["exit"] == 0
    assert checker["verdict"] == "pass"
    assert checker["argv_sha256"] == receipt._sha256_text(
        receipt._canonical_json(["/bin/sh", "verify.sh"]))
    # toolchain, timestamp, host fingerprint, self integrity
    assert isinstance(record["toolchain"], dict)
    assert record["created_at"]
    host = record["host_fingerprint"]
    assert receipt._is_sha256(host["hostname_sha256"])
    assert host["kernel"]
    assert host["machine_id_sha256"] is None or receipt._is_sha256(
        host["machine_id_sha256"])
    assert receipt._is_sha256(record["receipt_sha256"])
    assert record["limits"] == list(receipt.LIMITS)
    assert record["verdict"] == "pass"


def test_receipt_records_no_absolute_paths_or_raw_host_identity(artifact):
    root, record = _build(artifact)
    blob = json.dumps(record, sort_keys=True)
    assert str(root) not in blob
    assert os.uname().nodename not in blob
    assert all(not entry["path"].startswith("/")
               for entry in record["artifact"]["files"])
    assert record["artifact"]["root_name"] == os.path.basename(str(root))


def test_payload_is_deterministic_and_excludes_the_timestamp(artifact):
    root, first = _build(artifact)
    _, second = _build(artifact)
    assert first["receipt_sha256"] == second["receipt_sha256"]
    payload = receipt.canonical_payload(first)
    assert "created_at" not in payload
    assert "receipt_sha256" not in payload
    mutated = copy.deepcopy(first)
    mutated["created_at"] = "2000-01-01T00:00:00+00:00"
    assert receipt.compute_receipt_sha256(mutated) == first["receipt_sha256"]
    assert receipt.compute_receipt_sha256(first) == first["receipt_sha256"]


def test_statement_fidelity_hash_is_recorded(artifact):
    root, record = _build(artifact, main_theorem="main_thm")
    fidelity = record["statement_fidelity"]
    assert fidelity["found"] is True
    located = statement_fidelity.find_declaration(str(root), "main_thm")
    frozen = statement_fidelity.freeze(located["statement_text"])
    assert fidelity["sha256"] == frozen["sha256"]
    assert fidelity["path"] == "Main.lean"
    assert receipt.verify_receipt(record, root)["ok"] is True


def test_missing_statement_is_recorded_as_a_warning_not_invented(artifact):
    root, record = _build(artifact, main_theorem="not_here")
    assert record["statement_fidelity"]["found"] is False
    assert record["statement_fidelity"]["sha256"] is None
    assert any("not found" in warning for warning in record["warnings"])


def test_axiom_receipts_are_derived_and_can_be_supplied(artifact):
    source = CLEAN_LEAN + "#print axioms main_thm\n"
    root = artifact({"Main.lean": source})
    derived = receipt.build_receipt(root, _checker(), "pass")
    assert derived["axiom_receipts"] == [
        {"path": "Main.lean", "line": 2, "theorem": "main_thm"}]
    supplied = [{"path": "Other.lean", "line": 9, "theorem": "other"}]
    record = receipt.build_receipt(root, _checker(), "pass", receipts=supplied)
    assert record["axiom_receipts"] == supplied


def test_environment_pins_are_recorded_and_never_read_from_process(artifact,
                                                                  monkeypatch):
    monkeypatch.setenv("ASSURANCE_FAKE_SECRET", "leak-me")
    root, record = _build(artifact, environment={"lean": "v4.33.1",
                                                 "judge": "nanoda 0.4.2"})
    assert record["environment"] == {"judge": "nanoda 0.4.2", "lean": "v4.33.1"}
    assert "leak-me" not in json.dumps(record)


def test_checker_isolation_is_copied_into_the_receipt(artifact):
    checker = _checker()
    checker["isolation"] = {"used": True, "kind": "bwrap", "network": "unshared",
                            "version": "bubblewrap 0.9.0"}
    root, record = _build(artifact, checker=checker)
    assert record["checker"]["isolation"] == checker["isolation"]
    assert receipt.verify_receipt(record, root)["ok"] is True


def test_build_rejects_a_nonexistent_artifact(tmp_path):
    with pytest.raises(FileNotFoundError):
        receipt.build_receipt(tmp_path / "absent", _checker(), "pass")


# ---------------------------------------------------------------------------
# Verify: artifact binding
# ---------------------------------------------------------------------------

def test_verify_ok_with_artifact(artifact):
    root, record = _build(artifact)
    result = receipt.verify_receipt(record, root)
    assert result["ok"] is True
    assert result["mismatches"] == []
    assert result["artifact_checked"] is True
    assert result["self_hash_ok"] is True
    assert result["schema_ok"] is True
    assert result["artifact"]["tree_sha256_observed"] == \
        record["artifact"]["tree_sha256"]


def test_verify_without_artifact_checks_self_integrity_only(artifact):
    _, record = _build(artifact)
    result = receipt.verify_receipt(record)
    assert result["ok"] is True
    assert result["artifact_checked"] is False
    assert any("artifact was not supplied" in warning
               for warning in result["warnings"])


@pytest.mark.parametrize("change,kind", [
    ("modified", "modified"),
    ("missing", "missing"),
    ("added", "added"),
])
def test_verify_detects_artifact_changes(artifact, change, kind):
    root, record = _build(artifact)
    if change == "modified":
        (root / "Main.lean").write_text(CLEAN_LEAN + "-- tampered\n")
    elif change == "missing":
        (root / "verify.sh").unlink()
    else:
        (root / "extra.lean").write_text("theorem extra : True := by trivial\n")
    result = receipt.verify_receipt(record, root)
    assert result["ok"] is False
    kinds = [entry["kind"] for entry in result["mismatches"]]
    assert kind in kinds
    assert "tree-digest-mismatch" in kinds
    assert result["artifact"][kind]


def test_verify_detects_a_receipt_field_tamper(artifact):
    _, record = _build(artifact)
    tampered = copy.deepcopy(record)
    tampered["checker"]["exit"] = 1
    result = receipt.verify_receipt(tampered)
    assert result["ok"] is False
    assert result["self_hash_ok"] is False
    assert "self-hash-mismatch" in [entry["kind"] for entry in result["mismatches"]]


def test_verify_reports_required_and_type_errors(artifact):
    _, record = _build(artifact)
    broken = copy.deepcopy(record)
    del broken["artifact"]
    broken["checker"] = "not-an-object"
    result = receipt.verify_receipt(broken)
    kinds = [entry["kind"] for entry in result["mismatches"]]
    assert result["ok"] is False
    assert "missing-field" in kinds
    assert "malformed-field" in kinds


def test_verify_rejects_unknown_schema(artifact):
    _, record = _build(artifact)
    record = copy.deepcopy(record)
    record["schema"] = "adverge.assurance.receipt/999"
    result = receipt.verify_receipt(record)
    assert result["ok"] is False
    assert "schema-unsupported" in [entry["kind"] for entry in result["mismatches"]]


def test_verify_invalid_timestamp_is_a_schema_mismatch(artifact):
    _, record = _build(artifact)
    record = copy.deepcopy(record)
    record["created_at"] = "not-a-timestamp"
    result = receipt.verify_receipt(record)
    assert "timestamp-invalid" in [entry["kind"] for entry in result["mismatches"]]


# ---------------------------------------------------------------------------
# Verify: verdict semantics (never upgrades)
# ---------------------------------------------------------------------------

def test_receipt_cannot_claim_a_stronger_verdict_than_its_checker(artifact):
    root = _artifact(artifact)
    record = receipt.build_receipt(
        root, _checker(verdict="fail", exit_code=1), "pass")
    result = receipt.verify_receipt(record, root)
    assert result["ok"] is False
    kinds = [entry["kind"] for entry in result["mismatches"]]
    assert "verdict-contradicts-checker" in kinds
    assert "verdict-contradicts-exit" in kinds
    assert result["verdict"] == "fail"
    assert result["verdict"] != "pass"


def test_verify_never_upgrades_a_supplied_stronger_checker(artifact):
    root = _artifact(artifact)
    record = receipt.build_receipt(
        root, _checker(verdict="fail", exit_code=1), "fail")
    result = receipt.verify_receipt(
        record, root, checker=_checker(verdict="pass", exit_code=1))
    assert result["ok"] is True
    assert result["verdict"] == "fail"
    assert any("no upgrade" in warning for warning in result["warnings"])


def test_verify_downgrades_on_a_weaker_supplied_checker(artifact):
    root, record = _build(artifact)
    result = receipt.verify_receipt(
        record, root, checker=_checker(verdict="fail", exit_code=1))
    assert result["ok"] is False
    kinds = [entry["kind"] for entry in result["mismatches"]]
    assert "supplied-checker-weaker" in kinds
    assert "checker-exit-mismatch" in kinds
    assert result["verdict"] == "fail"


def test_verify_accepts_matching_supplied_checker(artifact):
    root, record = _build(artifact)
    result = receipt.verify_receipt(record, root, checker=_checker())
    assert result["ok"] is True
    assert result["checker_checked"] is True
    assert result["supplied_checker"]["exit"] == 0


def test_verify_refuses_a_claimed_verdict_upgrade(artifact):
    root = _artifact(artifact)
    record = receipt.build_receipt(
        root, _checker(verdict="fail", exit_code=1), "fail")
    result = receipt.verify_receipt(record, root, claimed_verdict="pass")
    assert result["ok"] is False
    assert result["upgrade_attempt"] is True
    assert "refused-verdict-upgrade" in [
        entry["kind"] for entry in result["mismatches"]]
    assert result["verdict"] == "fail"


def test_verify_allows_a_weaker_claimed_verdict(artifact):
    root, record = _build(artifact)
    result = receipt.verify_receipt(
        record, root, claimed_verdict="unavailable")
    assert result["ok"] is True
    assert result["downgraded"] is True
    assert result["verdict"] == "unavailable"


def test_verify_missing_receipt_file(tmp_path):
    result = receipt.verify_receipt(tmp_path / "absent.json")
    assert result["ok"] is False
    assert result["mismatches"][0]["kind"] == "receipt-file-missing"


def test_verify_invalid_json(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json")
    result = receipt.verify_receipt(path)
    assert result["ok"] is False
    assert result["mismatches"][0]["kind"] == "invalid-json"


# ---------------------------------------------------------------------------
# Export / import
# ---------------------------------------------------------------------------

def test_export_import_roundtrip_preserves_unknown_fields(artifact, tmp_path):
    root, record = _build(artifact)
    record["transport"] = {"copied_with": "scp"}   # unknown to the verifier
    record["future_field"] = [1, 2, 3]
    target = receipt.export_receipt(record, tmp_path)
    assert os.path.basename(target) == receipt.DEFAULT_RECEIPT_NAME
    loaded = receipt.import_receipt(target)
    assert loaded["transport"] == {"copied_with": "scp"}
    assert loaded["future_field"] == [1, 2, 3]
    assert loaded["receipt_sha256"] == record["receipt_sha256"]
    result = receipt.verify_receipt(loaded, root)
    assert result["ok"] is True


def test_export_refuses_a_tampered_receipt(artifact, tmp_path):
    _, record = _build(artifact)
    record["verdict"] = "unavailable"
    with pytest.raises(receipt.ReceiptError):
        receipt.export_receipt(record, tmp_path / "receipt.json")


def test_export_requires_an_existing_directory(artifact, tmp_path):
    _, record = _build(artifact)
    with pytest.raises(FileNotFoundError):
        receipt.export_receipt(record, tmp_path / "absent" / "receipt.json")


def test_import_rejects_non_object_json(tmp_path):
    path = tmp_path / "list.json"
    path.write_text("[]")
    with pytest.raises(receipt.ReceiptFormatError):
        receipt.import_receipt(path)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def test_cli_verify_ok_then_mismatch(artifact, tmp_path):
    root, record = _build(artifact)
    path = receipt.export_receipt(record, tmp_path / "assurance_receipt.json")
    ok = _cli("verify", str(path), "--artifact-dir", str(root))
    assert ok.returncode == 0, ok.stderr
    assert "result:        OK" in ok.stdout
    assert str(root) not in ok.stdout            # no full host paths
    assert str(path) not in ok.stdout
    (root / "Main.lean").write_text(CLEAN_LEAN + "-- tampered\n")
    bad = _cli("verify", str(path), "--artifact-dir", str(root))
    assert bad.returncode == 1, bad.stderr
    assert "MISMATCH" in bad.stdout
    assert "modified [Main.lean]" in bad.stdout


def test_cli_verify_json_output(artifact, tmp_path):
    root, record = _build(artifact)
    path = receipt.export_receipt(record, tmp_path / "assurance_receipt.json")
    run = _cli("verify", str(path), "--artifact-dir", str(root), "--json")
    assert run.returncode == 0
    payload = json.loads(run.stdout)
    assert payload["ok"] is True
    assert payload["artifact"]["observed"] == 2


def test_cli_verify_defaults_to_a_sibling_artifact(artifact, tmp_path):
    # receipt and artifact beside each other: the artifact root is found by name
    root, record = _build(artifact)
    path = receipt.export_receipt(record, tmp_path / "assurance_receipt.json")
    run = _cli("verify", str(path))
    assert run.returncode == 0, run.stderr
    assert "artifact:      2 file(s) checked" in run.stdout


def test_cli_usage_errors(artifact, tmp_path):
    assert _cli().returncode == 2
    assert _cli("verify", str(tmp_path / "absent.json")).returncode == 2
    root, record = _build(artifact)
    path = receipt.export_receipt(record, tmp_path / "assurance_receipt.json")
    assert _cli("verify", str(path), "--artifact-dir",
                str(tmp_path / "absent")).returncode == 2


def test_cli_checker_result_comparison(artifact, tmp_path):
    root, record = _build(artifact)
    path = receipt.export_receipt(record, tmp_path / "assurance_receipt.json")
    checker_path = tmp_path / "checker.json"
    checker_path.write_text(json.dumps(_checker(verdict="fail", exit_code=1)))
    run = _cli("verify", str(path), "--artifact-dir", str(root),
               "--checker-result", str(checker_path))
    assert run.returncode == 1
    assert "supplied-checker-weaker" in run.stdout


# ---------------------------------------------------------------------------
# Standalone second-host verifier (no repo import)
# ---------------------------------------------------------------------------

def test_standalone_verifies_without_the_repository(artifact, tmp_path):
    root, record = _build(artifact)
    path = receipt.export_receipt(record, tmp_path / "assurance_receipt.json")
    second_host = tmp_path / "second-host"
    second_host.mkdir()
    run = _standalone(str(path), "--artifact-dir", str(root), cwd=second_host)
    assert run.returncode == 0, run.stderr
    assert "tree match:    YES" in run.stdout
    assert "result:        OK" in run.stdout
    assert str(root) not in run.stdout
    # the standalone copy re-hashes the same bytes: identical digest
    in_repo = receipt.verify_receipt(path, root)
    assert in_repo["observed_receipt_sha256"] in run.stdout or \
        in_repo["observed_receipt_sha256"][:16] in run.stdout


def test_standalone_detects_a_tampered_artifact(artifact, tmp_path):
    root, record = _build(artifact)
    path = receipt.export_receipt(record, tmp_path / "assurance_receipt.json")
    (root / "verify.sh").unlink()
    run = _standalone(str(path), "--artifact-dir", str(root), cwd=tmp_path)
    assert run.returncode == 1
    assert "MISMATCH" in run.stdout
    assert "missing:      verify.sh" in run.stdout
    assert "tree match:    NO" in run.stdout


def test_standalone_usage_and_mismatch_exit_codes(artifact, tmp_path):
    root, record = _build(artifact)
    path = receipt.export_receipt(record, tmp_path / "assurance_receipt.json")
    assert _standalone(cwd=tmp_path).returncode == 2
    assert _standalone(str(tmp_path / "absent.json"), cwd=tmp_path).returncode == 2
    assert _standalone(str(path), "--artifact-dir",
                       str(tmp_path / "absent"), cwd=tmp_path).returncode == 2
    tampered = copy.deepcopy(record)
    tampered["checker"]["exit"] = 7
    bad_path = tmp_path / "tampered_receipt.json"
    bad_path.write_text(json.dumps(tampered, indent=2))
    run = _standalone(str(bad_path), cwd=tmp_path)
    assert run.returncode == 1
    assert "self-hash-mismatch" in run.stdout or "MISMATCH" in run.stdout


def test_standalone_reports_a_different_host_honestly(artifact, tmp_path):
    root, record = _build(artifact)
    path = receipt.export_receipt(record, tmp_path / "assurance_receipt.json")
    # Simulate a receipt generated by another machine: keep the self-hash
    # valid by editing an unhashed move, then change the host fingerprint and
    # reseal the payload the way a different-host producer would.
    other = copy.deepcopy(record)
    other["host_fingerprint"]["hostname_sha256"] = "0" * 64
    other["host_fingerprint"]["machine_id_sha256"] = "1" * 64
    other["receipt_sha256"] = receipt.compute_receipt_sha256(other)
    other_path = receipt.export_receipt(other, tmp_path / "other_receipt.json")
    run = _standalone(str(other_path), "--artifact-dir", str(root), cwd=tmp_path)
    assert run.returncode == 0, run.stderr
    assert "a DIFFERENT host" in run.stdout
