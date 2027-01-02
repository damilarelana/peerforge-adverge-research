"""Tests for :mod:`adverge.assurance.artifact_provenance`."""

from __future__ import annotations

import pytest

from adverge.assurance import artifact_provenance as provenance


def _bind(root, *paths, verdict="pass"):
    checker = {"identity": "fake-checker", "verdict": verdict,
               "command": ["fake-checker", "check"]}
    return provenance.bind(root, list(paths) or ["Main.lean"], checker)


def test_bind_records_hashes_and_checker(artifact):
    root = artifact({"Main.lean": "theorem t : True := by trivial\n",
                     "Helper.lean": "def h := 1\n"})
    receipt = _bind(root, "Main.lean", "Helper.lean")
    assert [entry["path"] for entry in receipt["files"]] == ["Helper.lean", "Main.lean"]
    assert all(len(entry["sha256"]) == 64 for entry in receipt["files"])
    assert receipt["source_tree_sha256"] == receipt["artifact_sha256"]
    assert receipt["checker"]["identity"] == "fake-checker"
    assert receipt["checker"]["verdict"] == "pass"
    assert receipt["verdict"] == "pass"
    assert receipt["bound_at"]
    assert receipt["task_dir_manifest"]
    assert provenance.receipt_digest(receipt) == provenance.receipt_digest(dict(receipt))


def test_validate_unchanged_receipt(artifact):
    root = artifact({"Main.lean": "theorem t : True := by trivial\n"})
    receipt = _bind(root)
    result = provenance.validate(receipt)
    assert result["ok"] is True
    assert result["changed_paths"] == []
    assert result["verdict"] == "pass"


def test_validate_detects_modified_file(artifact):
    root = artifact({"Main.lean": "theorem t : True := by trivial\n"})
    receipt = _bind(root)
    (root / "Main.lean").write_text("theorem t : False := by sorry\n")
    result = provenance.validate(receipt)
    assert result["ok"] is False
    assert "Main.lean" in result["changed_paths"]
    assert {"path": "Main.lean", "change": "modified"} in result["changes"]
    assert result["verdict"] == "unverified"


def test_validate_detects_missing_file(artifact):
    root = artifact({"Main.lean": "theorem t : True := by trivial\n"})
    receipt = _bind(root)
    (root / "Main.lean").unlink()
    result = provenance.validate(receipt)
    assert result["ok"] is False
    assert "Main.lean" in result["changed_paths"]
    assert {"path": "Main.lean", "change": "missing"} in result["changes"]


def test_validate_detects_added_file(artifact):
    root = artifact({"Main.lean": "theorem t : True := by trivial\n"})
    receipt = _bind(root)
    (root / "Sneaky.lean").write_text("axiom bad : False\n")
    result = provenance.validate(receipt)
    assert result["ok"] is False
    assert "Sneaky.lean" in result["changed_paths"]
    assert {"path": "Sneaky.lean", "change": "added"} in result["changes"]


def test_validate_refuses_verdict_upgrade(artifact):
    root = artifact({"Main.lean": "theorem t : True := by sorry\n"})
    receipt = _bind(root, verdict="fail")
    result = provenance.validate(receipt, current_verdict="pass")
    assert result["ok"] is False
    assert result["upgrade_attempt"] is True
    assert result["verdict"] == "fail"


def test_validate_downgrade_is_allowed(artifact):
    root = artifact({"Main.lean": "theorem t : True := by trivial\n"})
    receipt = _bind(root, verdict="pass")
    result = provenance.validate(receipt, current_verdict="unavailable")
    assert result["verdict"] == "unavailable"
    assert result["downgraded"] is True
    assert result["ok"] is True


def test_downgrade_receipt_and_history(artifact):
    root = artifact({"Main.lean": "theorem t : True := by trivial\n"})
    receipt = _bind(root, verdict="pass")
    downgraded = provenance.downgrade(receipt, "checker disagreement")
    assert downgraded["verdict"] == "unverified"
    assert downgraded["verdict_rank"] == 0
    assert downgraded["downgrade_history"][-1]["from"] == "pass"
    assert downgraded["downgrade_history"][-1]["reason"] == "checker disagreement"
    assert receipt["verdict"] == "pass"  # original not mutated
    with pytest.raises(ValueError):
        provenance.downgrade(receipt, "   ")


def test_downgraded_receipt_still_validates_unchanged_files(artifact):
    root = artifact({"Main.lean": "theorem t : True := by trivial\n"})
    receipt = provenance.downgrade(_bind(root, verdict="pass"), "verifier recused")
    result = provenance.validate(receipt)
    assert result["ok"] is True
    assert result["verdict"] == "unverified"


def test_bind_rejects_empty_or_outside_or_missing_paths(artifact, tmp_path):
    root = artifact({"Main.lean": "def a := 1\n"})
    with pytest.raises(ValueError):
        provenance.bind(root, [], {"verdict": "pass"})
    outside = tmp_path / "outside.lean"
    outside.write_text("def b := 1\n")
    with pytest.raises(ValueError):
        provenance.bind(root, [str(outside)], {"verdict": "pass"})
    with pytest.raises(FileNotFoundError):
        provenance.bind(root, ["Missing.lean"], {"verdict": "pass"})
    with pytest.raises(FileNotFoundError):
        provenance.bind(tmp_path / "missing-task", ["Main.lean"], {"verdict": "pass"})


def test_checker_wording_normalisation_is_never_upgraded():
    assert provenance.normalize_verdict("PASSED") == "pass"
    assert provenance.normalize_verdict("accepted") == "pass"
    assert provenance.normalize_verdict("error") == "fail"
    assert provenance.normalize_verdict("unavailable") == "unavailable"
    assert provenance.normalize_verdict("totally fine, trust me") == "unknown"
    assert provenance.normalize_verdict(None) == "unknown"


def test_non_mapping_checker_result_is_unknown_not_pass(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    receipt = provenance.bind(root, ["Main.lean"], "looks good")
    assert receipt["verdict"] == "unknown"
    assert receipt["checker"]["identity"] == "unknown"


def test_malformed_receipt_fails_closed(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    receipt = _bind(root)
    broken = dict(receipt)
    broken["root"] = ""
    result = provenance.validate(broken)
    assert result["ok"] is False
    assert any("no root" in reason for reason in result["reasons"])


def test_bind_rejects_symlinked_artifact_path(artifact, tmp_path):
    root = artifact({"Main.lean": "def a := 1\n"})
    target = tmp_path / "outside.lean"
    target.write_text("def b := 1\n")
    (root / "Link.lean").symlink_to(target)
    with pytest.raises(ValueError):
        provenance.bind(root, ["Link.lean"], {"verdict": "pass"})


def test_bind_deduplicates_paths_and_joins_list_identity(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    receipt = provenance.bind(root, ["Main.lean", "./Main.lean"],
                              {"identity": ["fake", "checker"], "verdict": "pass"})
    assert len(receipt["files"]) == 1
    assert receipt["checker"]["identity"] == "fake checker"


def test_validate_without_task_dir_manifest_still_rehashes(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    receipt = _bind(root)
    legacy = dict(receipt)
    legacy.pop("task_dir_manifest")
    legacy.pop("task_dir_sha256")
    assert provenance.validate(legacy)["ok"] is True


def test_validate_malformed_file_entry(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    receipt = _bind(root)
    receipt = dict(receipt)
    receipt["files"] = [{"path": "Main.lean"}]
    result = provenance.validate(receipt)
    assert result["ok"] is False
    assert "Main.lean" in result["changed_paths"]


def test_validate_detects_symlink_replacement(artifact, tmp_path):
    root = artifact({"Main.lean": "def a := 1\n"})
    receipt = _bind(root)
    target = tmp_path / "replacement.lean"
    target.write_text("def a := 1\n")
    (root / "Main.lean").unlink()
    (root / "Main.lean").symlink_to(target)
    result = provenance.validate(receipt)
    assert result["ok"] is False
    assert "Main.lean" in result["changed_paths"]
    assert any(change["change"] == "symlink" for change in result["changes"])
