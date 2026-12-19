"""Tests for :mod:`adverge.assurance.hidden_assumptions`."""

from __future__ import annotations

from adverge.assurance import hidden_assumptions

CLEAN = "theorem main_thm : True := by\n  trivial\n"


def test_clean_artifact_is_ok_and_names_what_was_not_checked(artifact):
    root = artifact({"Main.lean": CLEAN + "\n#print axioms main_thm\n"})
    report = hidden_assumptions.scan(root, main_theorem="main_thm",
                                     require_axiom_receipt=True)
    assert report["ok"] is True
    assert report["verdict"] == "ok"
    assert report["counts"] == {"BLOCKER": 0, "WARNING": 0, "INFO": 0}
    assert report["receipt_present"] is True
    assert any("kernel replay" in item for item in report["not_checked"])
    assert any("mathematical correctness" in item for item in report["not_checked"])


def test_sorry_is_a_blocker(artifact):
    root = artifact({"Main.lean": "theorem t : True := by\n  sorry\n"})
    report = hidden_assumptions.scan(root)
    assert report["ok"] is False
    assert report["verdict"] == "blockers"
    blockers = [f for f in report["findings"] if f["severity"] == "BLOCKER"]
    assert [f["kind"] for f in blockers] == ["disallowed_trust_token"]
    assert blockers[0]["token"] == "sorry"


def test_kernel_bypass_is_a_warning_not_a_blocker(artifact):
    root = artifact({"Main.lean": (
        "theorem main_thm : True := by\n"
        "  kexactB\n"
        "def x := Lean.addDecl\n")})
    report = hidden_assumptions.scan(root)
    assert report["ok"] is True
    assert report["counts"]["WARNING"] == 2
    assert report["counts"]["BLOCKER"] == 0
    warnings = [f for f in report["findings"] if f["severity"] == "WARNING"]
    assert {f["kind"] for f in warnings} == {"kernel_bypass_marker"}
    assert all("second checker" in f["remediation"] or "replay" in f["remediation"]
               for f in warnings)


def test_required_axiom_receipt_absent_is_a_blocker(artifact):
    root = artifact({"Main.lean": CLEAN})
    report = hidden_assumptions.scan(root, main_theorem="main_thm",
                                     require_axiom_receipt=True)
    assert report["ok"] is False
    kinds = {f["kind"] for f in report["findings"] if f["severity"] == "BLOCKER"}
    assert "axiom_receipt_missing" in kinds


def test_required_axiom_receipt_present(artifact):
    root = artifact({"Main.lean": CLEAN + "\n#print axioms main_thm\n"})
    report = hidden_assumptions.scan(root, main_theorem="Main.main_thm",
                                     require_axiom_receipt=True)
    assert report["ok"] is True
    assert report["receipt_present"] is True


def test_required_receipt_without_theorem_name_is_a_blocker(artifact):
    root = artifact({"Main.lean": CLEAN + "\n#print axioms main_thm\n"})
    report = hidden_assumptions.scan(root, require_axiom_receipt=True)
    assert report["ok"] is False
    kinds = {f["kind"] for f in report["findings"] if f["severity"] == "BLOCKER"}
    assert "axiom_receipt_undeclared" in kinds


def test_receipt_present_without_requirement_is_reported(artifact):
    root = artifact({"Main.lean": CLEAN + "\n#print axioms main_thm\n"})
    report = hidden_assumptions.scan(root, main_theorem="main_thm")
    assert report["ok"] is True
    assert report["receipt_present"] is True
    assert report["axiom_receipts"]


def test_no_sources_is_cannot_determine(artifact):
    root = artifact({"README.md": "not formal\n"})
    report = hidden_assumptions.scan(root)
    assert report["ok"] is False
    assert report["verdict"] == "cannot_determine"
    assert any(f["kind"] == "cannot_determine" for f in report["findings"])


def test_blockers_sort_before_warnings(artifact):
    root = artifact({"Main.lean": (
        "def k := Lean.addDecl\n"
        "theorem t : True := by\n"
        "  sorry\n")})
    report = hidden_assumptions.scan(root)
    severities = [finding["severity"] for finding in report["findings"]]
    assert severities == sorted(severities, key=lambda value: value != "BLOCKER")


def test_blockers_and_warnings_aliases(artifact):
    root = artifact({"Main.lean": "theorem t : True := by\n  sorry\n"})
    report = hidden_assumptions.scan(root)
    assert report["blockers"] == [f for f in report["findings"] if f["severity"] == "BLOCKER"]
    assert report["warnings"] == []


def test_missing_receipt_without_requirement_is_a_warning(artifact):
    root = artifact({"Main.lean": CLEAN})
    report = hidden_assumptions.scan(root, main_theorem="main_thm")
    assert report["ok"] is True
    assert report["verdict"] == "ok"
    assert report["counts"] == {"BLOCKER": 0, "WARNING": 1, "INFO": 0}
    warnings = report["warnings"]
    assert [finding["kind"] for finding in warnings] == ["axiom_receipt_missing"]
    assert warnings[0]["severity"] == "WARNING"
    assert report["receipt_present"] is False


def test_manifest_reuse_matches_a_fresh_scan(artifact):
    from adverge.assurance import proof_manifest
    root = artifact({"Main.lean": (
        "def k := Lean.addDecl\n"
        "theorem main_thm : True := by\n"
        "  sorry\n")})
    fresh = hidden_assumptions.scan(root, main_theorem="main_thm",
                                    require_axiom_receipt=True)
    reused = hidden_assumptions.scan(
        root, main_theorem="main_thm", require_axiom_receipt=True,
        manifest=proof_manifest.scan(root))
    assert fresh == reused
    assert reused["counts"]["BLOCKER"] >= 2  # sorry + missing receipt


def test_axiom_section_label_is_not_a_blocker(artifact):
    # Regression from the real RH artifact: `section Axiom` / `end Axiom` and
    # `theorem classFieldAxiom_units` must not be reported as axiom use, so a
    # clean tree with such a section stays ok.
    root = artifact({"Main.lean": (
        "section Axiom\n"
        "theorem classFieldAxiom_units : True := by trivial\n"
        "end Axiom\n")})
    report = hidden_assumptions.scan(root)
    assert report["ok"] is True
    assert report["verdict"] == "ok"
    assert report["blockers"] == []
