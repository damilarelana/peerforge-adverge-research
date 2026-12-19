"""Tests for :mod:`adverge.assurance.statement_fidelity`."""

from __future__ import annotations

from adverge.assurance import statement_fidelity

STATEMENT = "theorem main_thm (s : ℂ) (hs : s.re = 1 / 2) : True"


def test_freeze_shape_and_determinism():
    first = statement_fidelity.freeze(STATEMENT)
    second = statement_fidelity.freeze(STATEMENT)
    assert first["sha256"] == second["sha256"]
    assert len(first["sha256"]) == 64
    assert first["canonical"] == STATEMENT


def test_whitespace_and_typographic_variants_match():
    frozen = statement_fidelity.freeze(
        "theorem  t :\u00a0\u201cx\u201d \u2013 y \u2260 z")
    result = statement_fidelity.verify(frozen, 'theorem t : "x" - y != z')
    assert result["match"] is True
    assert result["ok"] is True
    assert result["diff_terms"] == []


def test_changed_statement_is_mismatch():
    frozen = statement_fidelity.freeze(STATEMENT)
    result = statement_fidelity.verify(
        frozen, "theorem main_thm (s : ℂ) (hs : s.re = 1 / 3) : True")
    assert result["match"] is False
    assert result["ok"] is False
    assert result["frozen_sha256"] != result["declared_sha256"]
    assert result["diff_terms"]
    assert all("op" in term for term in result["diff_terms"])


def test_weakening_word_reported():
    frozen = statement_fidelity.freeze("theorem t : P")
    result = statement_fidelity.verify(frozen, "theorem t : assuming P")
    assert result["match"] is False
    kinds = {marker["kind"] for marker in result["weakening_markers"]}
    assert "assuming" in kinds
    assert result["ok"] is False


def test_re_s_relation_weakening_reported():
    frozen = statement_fidelity.freeze("theorem t : Re(s) = 1/2")
    result = statement_fidelity.verify(frozen, "theorem t : Re(s) > 1/2")
    kinds = {marker["kind"] for marker in result["weakening_markers"]}
    assert "re_s_relation" in kinds
    assert any("Re(s)" in marker["detail"] for marker in result["weakening_markers"])
    assert result["ok"] is False


def test_weaker_and_for_part_and_hypothesis_markers_reported():
    frozen = statement_fidelity.freeze("theorem t : P")
    for declared, expected in (
        ("theorem t : P is weaker", "weaker"),
        ("theorem t : P for part of the range", "for_part"),
        ("theorem t : under hypothesis H, P", "under_hypothesis"),
        ("theorem t : P is a conjecture", "conjecture"),
    ):
        result = statement_fidelity.verify(frozen, declared)
        kinds = {marker["kind"] for marker in result["weakening_markers"]}
        assert expected in kinds, (declared, result["weakening_markers"])


def test_marker_present_at_freeze_is_not_new():
    frozen = statement_fidelity.freeze("theorem t : assuming P")
    result = statement_fidelity.verify(frozen, "theorem t : assuming P")
    assert result["match"] is True
    assert result["weakening_markers"] == []
    assert result["ok"] is True


def test_verify_never_accepts_changed_canonical_hash_as_match():
    frozen = statement_fidelity.freeze(STATEMENT)
    forged = dict(frozen)
    forged["canonical"] = "theorem main_thm : False"
    result = statement_fidelity.verify(forged, STATEMENT)
    assert result["match"] is False
    assert result["ok"] is False


def test_internally_inconsistent_frozen_record_fails():
    frozen = statement_fidelity.freeze("theorem t : P")
    broken = {"canonical": "theorem t : Q", "sha256": frozen["sha256"]}
    result = statement_fidelity.verify(broken, "theorem t : Q")
    assert result["match"] is False
    assert result["ok"] is False
    assert any("internally inconsistent" in reason for reason in result["reasons"])


def test_verify_accepts_canonical_string_frozen():
    assert statement_fidelity.verify(STATEMENT, STATEMENT)["match"] is True
    assert statement_fidelity.verify("theorem t : P", "theorem t : Q")["match"] is False


def test_extract_declaration_excludes_proof_body():
    source = (
        "import Mathlib\n"
        "\n"
        "/-- doc -/\n"
        "theorem main_thm (s : ℂ) (hs : s.re = 1/2) :\n"
        "    True := by\n"
        "  trivial\n"
        "\n"
        "lemma other : 1 = 1 := rfl\n")
    extracted = statement_fidelity.extract_declaration(source, "main_thm")
    assert extracted["found"] is True
    assert extracted["line"] == 4
    assert extracted["statement_text"].startswith("theorem main_thm")
    assert "trivial" not in extracted["statement_text"]
    assert extracted["statement_text"].endswith("True")
    assert statement_fidelity.extract_declaration(source, "missing")["found"] is False


def test_extract_declaration_crlf():
    source = "theorem main_thm : True := by\r\n  trivial\r\n"
    extracted = statement_fidelity.extract_declaration(source, "main_thm")
    assert extracted["found"] is True
    assert extracted["statement_text"] == "theorem main_thm : True"


def test_find_declaration_and_verify(artifact):
    root = artifact({"Main.lean": (
        "import Mathlib\n"
        "theorem main_thm (s : ℂ) (hs : s.re = 1/2) : True := by\n"
        "  trivial\n")})
    located = statement_fidelity.find_declaration(root, "main_thm")
    assert located["found"] is True
    assert located["path"] == "Main.lean"
    frozen = statement_fidelity.freeze(
        "theorem main_thm (s : ℂ) (hs : s.re = 1/2) : True")
    assert statement_fidelity.verify(frozen, located["statement_text"])["ok"] is True
    assert statement_fidelity.find_declaration(root, "absent")["found"] is False


def test_canonicalize_rejects_non_string():
    try:
        statement_fidelity.canonicalize(None)
    except TypeError:
        pass
    else:  # pragma: no cover - explicit failure path
        raise AssertionError("canonicalize should reject non-string input")


def test_verify_rejects_non_mapping_frozen():
    try:
        statement_fidelity.verify(123, "theorem t : P")
    except TypeError:
        pass
    else:  # pragma: no cover
        raise AssertionError("verify should reject a non-mapping frozen record")


def test_frozen_mapping_without_canonical_is_mismatch():
    result = statement_fidelity.verify({"sha256": "0" * 64}, "theorem t : P")
    assert result["match"] is False
    assert any("no canonical text" in reason for reason in result["reasons"])


def test_nfc_keeps_blackboard_bold_distinct_from_ascii():
    assert statement_fidelity.freeze("ℂ")["sha256"] != statement_fidelity.freeze("C")["sha256"]


def test_zero_width_characters_are_ignored():
    frozen = statement_fidelity.freeze("theorem t : P")
    result = statement_fidelity.verify(frozen, "theorem\u200b t : P\u200d")
    assert result["match"] is True


def test_multiple_declaration_candidates_reported(artifact):
    root = artifact({"A.lean": "theorem main_thm : True := by trivial\n",
                     "B.lean": "theorem main_thm : True := by trivial\n"})
    located = statement_fidelity.find_declaration(root, "main_thm")
    assert located["found"] is True
    assert located["candidates"] == 2


def test_extract_declaration_with_string_literal_in_type():
    source = 'def label : String := "theorem fake : True"\n'
    extracted = statement_fidelity.extract_declaration(source, "label")
    assert extracted["statement_text"] == "def label : String"
    assert "theorem fake" not in extracted["statement_text"]


def test_extract_declaration_stops_before_next_declaration_without_body():
    source = "def foo : Nat\n\ntheorem bar : True := by trivial\n"
    extracted = statement_fidelity.extract_declaration(source, "foo")
    assert extracted["found"] is True
    assert "bar" not in extracted["statement_text"]


def test_extract_declaration_with_where():
    source = "def foo : Nat where\n  foo := 1\n"
    extracted = statement_fidelity.extract_declaration(source, "foo")
    assert extracted["statement_text"] == "def foo : Nat"


def test_frozen_mapping_without_sha256_is_mismatch():
    result = statement_fidelity.verify({"canonical": "theorem t : P"},
                                       "theorem t : P")
    assert result["match"] is False
    assert any("no sha256" in reason for reason in result["reasons"])
