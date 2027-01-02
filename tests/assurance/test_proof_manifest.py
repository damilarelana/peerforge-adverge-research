"""Tests for :mod:`adverge.assurance.proof_manifest` (trust-token manifest)."""

from __future__ import annotations

import os

from adverge.assurance import _util, proof_manifest

CLEAN = """import Mathlib

/-- A tiny clean theorem. -/
theorem main_thm : True := by
  trivial
"""


def test_clean_artifact_passes(artifact):
    root = artifact({"Main.lean": CLEAN, "Helper.lean": "import Main\ndef helper := 1\n"},
                    toolchain="leanprover/lean4:v4.33.1\n",
                    manifest={"packages": [{"name": "mathlib", "rev": "0df444a3"}]})
    report = proof_manifest.scan(root)
    assert report["verdict"] == "clean"
    assert report["files"] == 2
    assert report["loc"] > 0
    assert report["findings"] == []
    assert report["kernel_bypass_markers"] == []
    assert proof_manifest.gate(report)["ok"] is True
    assert report["artifact_sha256"] == _util.source_tree_digest(str(root))
    assert report["toolchain"]["lean_toolchain"] == "leanprover/lean4:v4.33.1"
    assert report["toolchain"]["lake_manifest_revs"] == {"mathlib": "0df444a3"}


def test_sorry_fails(artifact):
    root = artifact({"Main.lean": "theorem main_thm : True := by\n  sorry\n"})
    report = proof_manifest.scan(root)
    assert report["verdict"] == "assumptions_present"
    assert report["findings"] == [{"path": "Main.lean", "line": 2, "token": "sorry"}]
    assert proof_manifest.gate(report)["ok"] is False


def test_comment_only_mentions_do_not_false_positive(artifact):
    root = artifact({"Main.lean": (
        "-- sorry, admit, axiom, native_decide, unsafe\n"
        "/- outer comment axiom\n"
        "   /- nested sorry -/\n"
        "   admit -/\n"
        "theorem main_thm : True := by\n"
        "  trivial\n")})
    report = proof_manifest.scan(root)
    assert report["findings"] == []
    assert report["verdict"] == "clean"


def test_axiom_section_label_theorem_name_and_names_are_not_findings(artifact):
    # Regression from the 175,187-file RH artifact: ``section Axiom`` /
    # ``end Axiom`` are section labels and ``classFieldAxiom_units`` is a
    # theorem name; neither declares an axiom.  Comments/strings mentioning
    # the token are not findings either.
    source = (
        "section Axiom\n"
        "\n"
        "theorem classFieldAxiom_units : True := by\n"
        "  trivial\n"
        "\n"
        "def axiomLike : Nat := 1\n"
        "\n"
        "namespace Axiom\n"
        "end Axiom\n"
        "\n"
        "variable (axiomish : True)\n"
        "\n"
        "end Axiom\n"
        "\n"
        "-- axiom commented_out : P\n"
        "/- outer axiom /- nested postulate -/ still a comment -/\n"
        "def message : String := \"axiom postulate sorry\"\n")
    root = artifact({"Main.lean": source})
    report = proof_manifest.scan(root)
    assert report["findings"] == []
    assert report["counts"]["axiom"] == 0
    assert report["counts"]["postulate"] == 0
    assert report["verdict"] == "clean"
    assert proof_manifest.gate(report)["ok"] is True


def test_axiom_declarations_are_caught(artifact):
    source = (
        "axiom foo : P\n"
        "namespace N\n"
        "  axiom indented : Q\n"
        "end N\n"
        "private axiom hidden : R\n"
        "protected axiom protected_axiom : S\n"
        "@[simp] axiom attributed : T\n"
        "noncomputable axiom noncomputable_axiom : U\n"
        "postulate post : V\n"
        "section Axiom\n"
        "end Axiom\n"
        "theorem classFieldAxiom_units : True := trivial\n"
        "def axiomLike := 1\n")
    root = artifact({"Main.lean": source})
    report = proof_manifest.scan(root)
    tokens = [finding["token"] for finding in report["findings"]]
    assert tokens.count("axiom") == 6
    assert tokens.count("postulate") == 1
    assert report["counts"]["axiom"] == 6
    assert report["counts"]["postulate"] == 1
    lines = {finding["line"] for finding in report["findings"]}
    assert lines == {1, 3, 5, 6, 7, 8, 9}
    assert proof_manifest.gate(report)["ok"] is False



def test_string_literal_mentions_do_not_false_positive(artifact):
    root = artifact({"Main.lean": (
        "def message : String := \"sorry axiom unsafe\"\n"
        "theorem main_thm : True := by trivial\n")})
    report = proof_manifest.scan(root)
    assert report["findings"] == []


def test_trust_tokens_caught(artifact):
    source = (
        "unsafe def a : Nat := 1\n"
        "@[extern \"c\"] opaque b : Nat\n"
        "axiom c : True\n"
        "postulate d : True\n"
        "def e : Nat := by native_decide\n"
        "@[implemented_by a] def f : Nat := 1\n"
        "def g := Lean.ofReduceBool\n"
        "def h := skipKernelTC\n"
        "admit\n"
    )
    root = artifact({"Main.lean": source})
    report = proof_manifest.scan(root)
    tokens = {finding["token"] for finding in report["findings"]}
    assert tokens == {
        "unsafe", "extern", "opaque", "axiom", "postulate", "native_decide",
        "implemented_by", "ofReduceBool", "skipKernelTC", "admit",
    }
    assert report["counts"]["sorry"] == 0
    assert proof_manifest.gate(report)["ok"] is False


def test_coq_capitalised_axiom_caught(artifact):
    root = artifact({"Foo.v": "Axiom classic : forall P : Prop, P \\/ ~ P.\n"})
    report = proof_manifest.scan(root)
    assert {finding["token"] for finding in report["findings"]} == {"axiom"}


def test_kernel_bypass_markers_reported(artifact):
    root = artifact({"Main.lean": (
        "theorem main_thm : True := by\n"
        "  kexactB\n"
        "def install := Lean.addDecl\n")})
    report = proof_manifest.scan(root)
    tokens = [marker["token"] for marker in report["kernel_bypass_markers"]]
    assert tokens == ["kexactB", "addDecl"]
    assert report["verdict"] == "assumptions_present"
    # Kernel bypasses are evidence (the kernel/export path is load-bearing),
    # not source-level blockers: the scan gate warns but does not fail.
    gate = proof_manifest.gate(report)
    assert gate["ok"] is True
    assert len(gate["warnings"]) == 2
    assert all("kernel-bypass marker" in warning for warning in gate["warnings"])


def test_gate_kernel_bypass_plus_disallowed_token_still_fails(artifact):
    root = artifact({"Main.lean": (
        "def k := Lean.addDecl\n"
        "theorem t : True := by\n"
        "  sorry\n")})
    gate = proof_manifest.gate(proof_manifest.scan(root))
    assert gate["ok"] is False
    assert any("disallowed token" in reason for reason in gate["reasons"])
    assert any("kernel-bypass marker" in warning for warning in gate["warnings"])


def test_gate_missing_receipt_is_warning_unless_required(artifact):
    root = artifact({"Main.lean": CLEAN})
    report = proof_manifest.scan(root)
    lenient = proof_manifest.gate(report, main_theorem="main_thm")
    assert lenient["ok"] is True
    assert any("no '#print axioms main_thm' receipt" in warning
               for warning in lenient["warnings"])
    required = proof_manifest.gate(report, main_theorem="main_thm",
                                   require_axiom_receipt=True)
    assert required["ok"] is False
    assert any("no '#print axioms main_thm' receipt" in reason
               for reason in required["reasons"])



def test_axiom_receipt_absent_fails_when_required(artifact):
    root = artifact({"Main.lean": CLEAN})
    report = proof_manifest.scan(root)
    gate = proof_manifest.gate(report, main_theorem="main_thm",
                               require_axiom_receipt=True)
    assert gate["ok"] is False
    assert any("no '#print axioms main_thm' receipt" in reason
               for reason in gate["reasons"])


def test_axiom_receipt_present_passes(artifact):
    root = artifact({"Main.lean": CLEAN + "\n#print axioms main_thm\n"})
    report = proof_manifest.scan(root)
    assert report["axiom_receipts"] == [
        {"path": "Main.lean", "line": 7, "theorem": "main_thm"}]
    gate = proof_manifest.gate(report, main_theorem="main_thm",
                               require_axiom_receipt=True)
    assert gate["ok"] is True


def test_axiom_receipt_in_comment_not_counted(artifact):
    root = artifact({"Main.lean": CLEAN + "\n-- #print axioms main_thm\n"})
    report = proof_manifest.scan(root)
    assert report["axiom_receipts"] == []
    assert proof_manifest.gate(report, main_theorem="main_thm",
                               require_axiom_receipt=True)["ok"] is False


def test_required_receipt_without_declared_theorem_fails(artifact):
    root = artifact({"Main.lean": CLEAN + "\n#print axioms main_thm\n"})
    gate = proof_manifest.gate(proof_manifest.scan(root),
                               require_axiom_receipt=True)
    assert gate["ok"] is False
    assert any("no main theorem was declared" in reason for reason in gate["reasons"])


def test_gate_accepts_directory(artifact):
    root = artifact({"Main.lean": CLEAN})
    assert proof_manifest.gate(root)["ok"] is True


def test_size_cap_and_binary_files_are_skipped(artifact):
    root = artifact({
        "Big.lean": "theorem t : True := by sorry\n" + ("-- padding\n" * 40),
        "Binary.lean": b"\x00\x01sorry\x00",
    })
    report = proof_manifest.scan(root, max_file_bytes=60)
    assert report["files"] == 0
    reasons = {entry["reason"] for entry in report["skipped"]}
    assert any("exceeds cap" in reason for reason in reasons)
    assert any("not a text file" in reason for reason in reasons)
    assert proof_manifest.gate(report)["ok"] is False


def test_symlinked_file_is_not_followed(artifact, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "Evil.lean").write_text("theorem evil : True := by sorry\n")
    root = artifact({"Clean.lean": "def ok := 1\n"})
    os.symlink(outside / "Evil.lean", root / "Linked.lean")
    report = proof_manifest.scan(root)
    assert report["findings"] == []
    assert report["files"] == 1
    assert any("symlinked file" in entry["reason"] for entry in report["skipped"])


def test_crlf_line_numbers(artifact):
    root = artifact({"Main.lean": "def a := 1\r\ndef b := 2\r\ntheorem t : True := by\r\n  sorry\r\n"})
    report = proof_manifest.scan(root)
    assert report["findings"] == [{"path": "Main.lean", "line": 4, "token": "sorry"}]


def test_scan_is_deterministic(artifact):
    root = artifact({"A.lean": "axiom a : True\n", "B.lean": "theorem b : True := by sorry\n"})
    first = proof_manifest.scan(root)
    second = proof_manifest.scan(root)
    assert first == second


def test_no_formal_sources_fails_closed(artifact):
    root = artifact({"README.md": "not a formal artifact\n"})
    report = proof_manifest.scan(root)
    assert report["files"] == 0
    assert report["artifact_sha256"] is None
    assert proof_manifest.gate(report)["ok"] is False


def test_other_language_comment_syntax_no_false_positive(artifact):
    root = artifact({
        "A.v": "(* axiom and sorry in a Coq comment *)\nDefinition x := 1.\n",
        "B.thy": "text {* axiom sorry *}\ntheory B\n",
        "C.agda": "{- postulate sorry -}\na = 1\n",
        "D.tla": "\\* axiom sorry\nx == 1\n",
        "E.smt2": "; axiom sorry\n(assert true)\n",
    })
    report = proof_manifest.scan(root)
    assert report["findings"] == []
    assert report["verdict"] == "clean"


def test_agda_postulate_is_caught(artifact):
    root = artifact({"A.agda": "postulate classical : A\n"})
    report = proof_manifest.scan(root)
    assert [finding["token"] for finding in report["findings"]] == ["postulate"]


def test_toolchain_manifest_error_is_reported(artifact):
    root = artifact({"Main.lean": "def a := 1\n"}, manifest="{not json")
    report = proof_manifest.scan(root)
    assert report["toolchain"]["lake_manifest_error"]
    assert report["toolchain"]["lake_manifest_revs"] is None
