"""PART 377 — the specification gate for the assurance-hardening wave.

PART 377 appends the build record of the wave that answered the assurance
architecture a claimed formal proof forces: a six-layer trust model
(statement, artifact, dependency, checker, kernel, hardware), eight
source-level assurance surfaces with their exact guarantees and limits, the
measured RH/Lean artifact used as a fixture, the spec-vs-tree hole found by the
gap analysis and its honest registration, and the queued next wave. It makes
no correctness claim about the RH claim, the published Lean artifact or any
proof, and this suite asserts that it says so.

Two kinds of assertion sit on moving constants and are therefore derived from
the bytes rather than pinned to a literal (INV-5625: a gate that tests a
superseded constant is repointed at the current artifact, not deleted). The
*terminal Part* is whichever `# PART` heading is highest and has a matching
END-SPEC marker; the *tail cursor* is the next-free triple named by that
terminal Part's own banner. Appending a later Part moves both without editing
this Part's content assertions, because `_part()` scopes the slice to PART
377's own section.

The evidence assertions read the shipped tree, so the Part cannot quote a
module, a test or a register row that does not exist: each of the eight
surfaces is checked against its module file and its test file, the artifact
fixture numbers are checked against the input study and the scanner's declared
token sets, the two declared-not-built rows are checked against the JSON
register and the absence of the files, and the scanner's behaviour is
re-measured on throwaway fixtures under `tmp_path` (no network, no Lean tree,
nothing written outside the fixture).

Run: python3 -m pytest -q tests/test_part377_spec.py
"""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path

from adverge.assurance import (
    assess,
    dependency_audit,
    hidden_assumptions,
    proof_manifest,
)

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
REGISTER = CHECKOUT / "design/specs/audits/declared_not_built.json"
INPUT_STUDY = ROOT / "docs/qa/ASSURANCE_LESSONS_RH_2026-11-20.md"
ASSURANCE = ROOT / "adverge/assurance"
ASSURANCE_TESTS = ROOT / "tests/assurance"

MARKER = "\n# END-SPEC ADDENDUM — PART 377\n"
HEADING = "# PART 377 — THE ASSURANCE-HARDENING WAVE"
TAIL = "**Next free:** PART 378 · INV-6213 · CHK-1643."

FIRST_INV, LAST_INV = 6198, 6212

#: The eight surfaces: (name, module, entry-point markers, test module, tests
#: the Part cites, the exact number of tests the module carries at these
#: bytes).  The Part's own table and the shipped files are checked against this.
SURFACES = (
    ("token scan",
     "adverge/assurance/proof_manifest.py", ("def scan(", "def gate("),
     "tests/assurance/test_proof_manifest.py",
     ("test_sorry_fails", "test_axiom_declarations_are_caught",
      "test_axiom_section_label_theorem_name_and_names_are_not_findings",
      "test_gate_missing_receipt_is_warning_unless_required"), 24),
    ("statement-fidelity freeze",
     "adverge/assurance/statement_fidelity.py",
     ("def freeze(", "def verify(", "def extract_declaration("),
     "tests/assurance/test_statement_fidelity.py",
     ("test_changed_statement_is_mismatch",
      "test_verify_never_accepts_changed_canonical_hash_as_match",
      "test_weakening_word_reported",
      "test_extract_declaration_excludes_proof_body"), 23),
    ("provenance binding and downgrade",
     "adverge/assurance/artifact_provenance.py",
     ("def bind(", "def validate(", "def downgrade("),
     "tests/assurance/test_artifact_provenance.py",
     ("test_validate_refuses_verdict_upgrade",
      "test_checker_wording_normalisation_is_never_upgraded",
      "test_validate_detects_modified_file"), 18),
    ("toolchain manifest",
     "adverge/assurance/toolchain_manifest.py", ("def record(",),
     "tests/assurance/test_toolchain_manifest.py",
     ("test_fully_pinned_lean_artifact", "test_unpinned_artifact_is_honest",
      "test_missing_checker_is_unavailable_not_invented"), 17),
    ("fresh-copy recheck",
     "adverge/assurance/recheck.py", ("def recheck(",),
     "tests/assurance/test_recheck.py",
     ("test_consistent_pass", "test_checker_that_mutates_its_copy_fails",
      "test_clean_environment_does_not_inherit_secrets"), 14),
    ("second-checker comparator",
     "adverge/assurance/second_checker.py", ("def compare(",),
     "tests/assurance/test_second_checker.py",
     ("test_agreeing_checkers", "test_disagreeing_checkers",
      "test_missing_secondary_is_unavailable_never_agree"), 11),
    ("dependency closure",
     "adverge/assurance/dependency_audit.py", ("def audit(",),
     "tests/assurance/test_dependency_audit.py",
     ("test_unchecked_external_fails_closed_under_strict",
      "test_toolchain_modules_are_pinned_when_toolchain_is_pinned",
      "test_toolchain_modules_are_unchecked_without_a_pin"), 18),
    ("hidden-assumption findings",
     "adverge/assurance/hidden_assumptions.py", ("def scan(",),
     "tests/assurance/test_hidden_assumptions.py",
     ("test_sorry_is_a_blocker", "test_kernel_bypass_is_a_warning_not_a_blocker",
      "test_required_axiom_receipt_absent_is_a_blocker",
      "test_missing_receipt_without_requirement_is_a_warning"), 13),
)


@functools.lru_cache(maxsize=1)
def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


@functools.lru_cache(maxsize=1)
def _terminal_part() -> int:
    """The document's current terminal Part, read from the bytes (INV-5625)."""
    text = _text()
    headings = [int(n) for n in re.findall(r"^# PART (\d+)", text, re.M)]
    markers = [int(n) for n in re.findall(
        r"^# END-SPEC ADDENDUM — PART (\d+)", text, re.M)]
    assert headings, "no # PART heading in the document"
    assert markers, "no END-SPEC ADDENDUM marker in the document"
    assert max(headings) == max(markers), (
        "the highest PART heading (%d) and the highest END-SPEC marker (%d) "
        "disagree" % (max(headings), max(markers)))
    return max(headings)


@functools.lru_cache(maxsize=1)
def _part() -> str:
    """The PART 377 section only, from its marker to the next Part's marker."""
    text = _text()
    assert MARKER in text, "the END-SPEC ADDENDUM marker for PART 377 is absent"
    part = text.split(MARKER, 1)[1].lstrip("\n")
    assert part.startswith(HEADING), "the PART 377 heading does not follow its marker"
    later = re.split(r"\n# END-SPEC ADDENDUM — PART \d+\n", part)
    if len(later) > 1:
        part = later[0] + "\n"
    return part


@functools.lru_cache(maxsize=1)
def _defs(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ── the terminal Part and its banner ──────────────────────────────────────


def test_the_terminal_part_is_at_least_377():
    text = _text()
    assert _terminal_part() >= 377, _terminal_part()
    assert text.count(HEADING) == 1, "PART 377's heading is not unique"
    assert text.index(HEADING) > text.rindex("**End of PART 376.**"), (
        "PART 377 does not follow PART 376")


def test_the_first_line_names_the_terminal_part():
    """The banner is a moving constant; derive it (INV-5625).

    PART 378 repointed this assertion from the pinned "PART 377 TERMINAL" to the
    terminal Part read from the bytes, because appending a later Part is the
    only reason the first line changes. The PART 377 content assertions are
    untouched.
    """
    first = _text().splitlines()[0]
    assert first.startswith("# PEERFORGE ADVERGE v9.10"), first
    assert "PART %d TERMINAL" % _terminal_part() in first, first


def test_the_end_marker_precedes_the_heading():
    text = _text()
    assert text.count(MARKER) == 1, (
        "PART 377's marker appears %d times" % text.count(MARKER))
    assert text.index(MARKER) < text.index(HEADING)


def test_the_tail_declares_the_next_free_triple():
    """The tail cursor is read from the terminal Part's own banner (INV-5625).

    Pinning the triple here would redden this gate on every later append for the
    only reason the append happens. The property is agreement: the terminal
    Part's banner states the next-free triple, and the terminal cursor block's
    next-free line states the same triple.
    """
    text = _text()
    # The document ends with the terminal cursor block, whose last line is its
    # END marker; the next-free statement is the block's own line.
    tail = [line for line in text.splitlines()
            if line.startswith("**Next free:**")][-1]
    terminal = _terminal_part()
    if terminal == 377:
        assert tail == TAIL, tail
        return
    banner = re.search(
        r"^> \*\*Next free after PART %d:\*\* PART (\d+); INV-(\d+); CHK-(\d+)\.$"
        % terminal, text, re.M)
    assert banner, (
        "the terminal Part %d has no 'Next free after PART' banner" % terminal)
    expected = "**Next free:** PART %s · INV-%s · CHK-%s." % banner.groups()
    assert tail == expected, tail


def test_the_allocation_line_states_the_range_and_the_chk_cursor():
    part = _part()
    banner = next(line for line in part.splitlines()
                  if "Identifier allocation:" in line)
    assert "INV-6198..6212 (15)" in banner, banner
    assert "mints no CHK" in banner, banner
    assert "CHK-1615..1642" in banner, "the carried CHK range is not stated"
    assert "CHK-1643" in banner, "the free CHK cursor is not stated"


# ── identifiers: fifteen invariants, no minted CHK ────────────────────────


def test_every_invariant_6198_to_6212_is_defined_exactly_once():
    part = _part()
    rows = [int(n) for n in re.findall(r"^\| INV-(\d+) \|", part, re.M)]
    defined = [n for n in rows if FIRST_INV <= n <= LAST_INV]
    assert sorted(defined) == list(range(FIRST_INV, LAST_INV + 1)), sorted(defined)
    assert len(defined) == len(set(defined)) == 15, "an invariant row is duplicated"
    assert max(rows) == LAST_INV, "PART 377 defines an id above its allocation"
    assert not re.search(r"^\| INV-%d \|" % (LAST_INV + 1), part, re.M)


def test_no_chk_is_minted_and_the_next_free_check_stays_1643():
    part = _part()
    minted = [int(n) for n in re.findall(r"\|\s*CHK-(\d+)\s*\|", part)]
    assert minted == [], "PART 377 mints a CHK row: %s" % sorted(set(minted))
    assert "CHK-1643" in part, "the free cursor is not named"


# ── the archive copy is the same build record ─────────────────────────────


def test_the_archive_copy_is_the_same_build_record():
    assert LIVE.is_file() and ARCHIVE.is_file()
    assert LIVE.read_bytes() == ARCHIVE.read_bytes(), (
        "the archive copy of the specification is not byte-identical to the live "
        "one; re-copy it after the resync")


# ── the required sections ────────────────────────────────────────────────


REQUIRED_HEADINGS = (
    "## 377.0 Identity, the input study, and what this Part does not claim",
    "## 377.1 The trust model and its six layers",
    "## 377.2 The eight assurance surfaces and their exact guarantees",
    "## 377.3 The measured RH-artifact fixture",
    "## 377.4 The spec-vs-tree hole, and the honest smaller fix",
    "## 377.5 The queued next wave",
    "## 377.6 Invariants — INV-6198..6212",
    "## 377.7 The wave's checks and regression tests; no CHK minted",
    "## 377.8 Files landed by the wave",
    "## 377.9 Residual limits (named, not hidden)",
    "## 377.10 Reproduction and measured gates",
    "## 377.11 Banner provenance",
)


def test_the_required_sections_are_present():
    part = _part()
    missing = [heading for heading in REQUIRED_HEADINGS if heading not in part]
    assert missing == [], "PART 377 omits section(s): %s" % missing


# ── the eight surfaces: module anchors, test anchors, Part pointers ──────


def test_the_eight_surfaces_are_named_with_their_modules_and_tests():
    part = _part()
    for name, module, _markers, test_rel, cited_tests, _count in SURFACES:
        assert name in part, "the Part omits the surface %r" % name
        assert module in part, "the Part omits the module %s" % module
        assert test_rel in part, "the Part omits the test file %s" % test_rel
        for test_name in cited_tests:
            assert test_name in part, (
                "the Part omits the test %s for %r" % (test_name, name))


def test_the_eight_surface_modules_expose_their_entry_points():
    for name, module, markers, _test_rel, _cited, _count in SURFACES:
        path = ROOT / module
        assert path.is_file(), "the surface module is missing: %s" % module
        body = _defs(path)
        for marker in markers:
            assert marker in body, (
                "%s does not expose %r (the %r surface)" % (module, marker, name))


def test_the_eight_surface_test_files_carry_the_named_tests():
    for name, _module, _markers, test_rel, cited_tests, count in SURFACES:
        path = ROOT / test_rel
        assert path.is_file(), "the surface test file is missing: %s" % test_rel
        body = _defs(path)
        for test_name in cited_tests:
            assert ("def " + test_name) in body, (
                "%s does not define %s (%r)" % (test_rel, test_name, name))
        actual = len(re.findall(r"^def test_", body, re.M))
        assert actual == count, (
            "%s carries %d tests; the Part says %d" % (test_rel, actual, count))


# ── the measured artifact case ───────────────────────────────────────────


def test_the_artifact_case_facts_are_the_measured_ones():
    part = _part()
    for literal in (
        "175,187", "17,374,215", "15,531,759", "3686be20",
        "277", "`kexactB`", "`addDecl`", "**4** `#print axioms` lines",
        "riemannHypothesis", "v4.33.1", "0df444a3",
        "Dirichlet", "no correctness claim", "not a proof of correctness",
    ):
        assert literal in part, "the Part omits the measured fact %r" % literal
    # A clean scan is not a correctness proof: the caveat must be stated, not
    # merely implied by the module limits.
    assert "clean scan" in part or "scan is not a proof" in part


def test_the_scanner_declares_the_token_classes_the_part_quotes():
    for token in ("sorry", "admit", "axiom", "postulate", "native_decide",
                  "implemented_by", "unsafe", "extern", "opaque",
                  "skipKernelTC", "ofReduceBool"):
        assert token in proof_manifest.TRUST_TOKENS, (
            "the scanner's token set lacks %r" % token)
    assert tuple(proof_manifest.KERNEL_BYPASS_TOKENS) == ("kexactB", "addDecl")


def test_the_input_study_is_in_the_tree_and_carries_the_fixture_facts():
    assert INPUT_STUDY.is_file(), (
        "the input study the Part anchors is missing: %s" % INPUT_STUDY)
    study = INPUT_STUDY.read_text(encoding="utf-8")
    assert "175,187" in study
    assert "kexactB" in study
    assert "PART 377" in study


def test_the_strict_flag_is_a_policy_switch_on_a_fixture(tmp_path):
    """Re-measure the warning/blocker switch on a throwaway tree.

    The measured artifact is external and not committed; this fixture proves
    the property the Part claims: a named main theorem with no receipt is a
    WARNING by default and the only BLOCKER under the strict flag.  A clean
    tree with a receipt is `clean`.
    """
    root = tmp_path / "artifact"
    root.mkdir()
    (root / "Main.lean").write_text(
        "theorem main_thm : True := trivial\n", encoding="utf-8")

    loose = hidden_assumptions.scan(root, main_theorem="main_thm")
    assert loose["counts"][hidden_assumptions.BLOCKER] == 0
    assert loose["counts"][hidden_assumptions.WARNING] == 1
    assert loose["receipt_present"] is False

    strict = hidden_assumptions.scan(
        root, main_theorem="main_thm", require_axiom_receipt=True)
    assert strict["counts"][hidden_assumptions.BLOCKER] == 1
    kinds = [finding["kind"] for finding in strict["findings"]]
    assert kinds == ["axiom_receipt_missing"], kinds

    assert assess(root, main_theorem="main_thm")["verdict"] == "assumptions_present"
    assert assess(root, main_theorem="main_thm",
                  require_axiom_receipt=True)["verdict"] == "failed"

    (root / "Main.lean").write_text(
        "theorem main_thm : True := trivial\n#print axioms main_thm\n",
        encoding="utf-8")
    assert assess(root, main_theorem="main_thm",
                  require_axiom_receipt=True)["verdict"] == "clean"


def test_the_token_scan_requires_declaration_syntax(tmp_path):
    """The first real run's false positive class: a label is not a declaration."""
    labelled = tmp_path / "labelled"
    labelled.mkdir()
    (labelled / "Main.lean").write_text(
        "section Axiom\n\ntheorem classFieldAxiom_units : True := trivial\n\n"
        "end Axiom\n", encoding="utf-8")
    report = proof_manifest.scan(labelled)
    assert report["counts"]["axiom"] == 0, report["findings"]
    assert report["findings"] == []

    declared = tmp_path / "declared"
    declared.mkdir()
    (declared / "Main.lean").write_text("axiom bad : False\n", encoding="utf-8")
    report = proof_manifest.scan(declared)
    assert report["counts"]["axiom"] == 1
    assert report["findings"][0]["token"] == "axiom"


def test_the_dependency_audit_pins_toolchain_modules_only_with_a_pin(tmp_path):
    """The first real run's second false positive class, corrected."""
    body = "import Lean.Elab.Command\n"

    unpinned = tmp_path / "unpinned"
    unpinned.mkdir()
    (unpinned / "A.lean").write_text(body, encoding="utf-8")
    open_report = dependency_audit.audit(unpinned, strict=True)
    assert open_report["ok"] is False
    assert open_report["counts"]["unchecked_external"] == 1

    pinned = tmp_path / "pinned"
    pinned.mkdir()
    (pinned / "A.lean").write_text(body, encoding="utf-8")
    (pinned / "lean-toolchain").write_text(
        "leanprover/lean4:v4.33.1\n", encoding="utf-8")
    closed = dependency_audit.audit(pinned, strict=True)
    assert closed["ok"] is True
    assert closed["counts"]["unchecked_external"] == 0
    assert closed["counts"]["pinned_external"] == 1
    assert closed["pinned_external"][0]["reason"] == "toolchain"
    assert closed["toolchain_imports"] == ["Lean.Elab.Command"]
    assert closed["lean_toolchain"] == "leanprover/lean4:v4.33.1"


# ── the spec-vs-tree hole and its registration ───────────────────────────


REGISTERED = (
    ("adverge/proof/proof_adapter.py", "51.2"),
    ("adverge/subsystems/verification_suite.sh", "51.3"),
)


def test_the_two_spec_named_surfaces_are_registered_and_still_absent():
    data = json.loads(REGISTER.read_text(encoding="utf-8"))
    declared = data["declared_not_built"]
    assert len(declared) == 19, (
        "the register should hold 19 rows, holds %d" % len(declared))
    rows = {row["path"]: row for row in declared}
    for path, heading in REGISTERED:
        assert path in rows, "the register does not declare %s" % path
        assert rows[path]["part"] == "51", rows[path]
        assert rows[path]["heading"] == heading, rows[path]
        assert "not built" in rows[path]["state"], rows[path]
        assert not (ROOT / path).exists(), (
            "%s exists, so its declared-not-built row is stale" % path)
    assert "PART 377" in json.dumps(data), (
        "the register does not record which Part added the rows")


def test_no_module_claims_the_registered_surfaces():
    offenders = []
    pattern = re.compile(
        r"^\s*(?:from|import)\s+adverge\.(?:proof|subsystems\.verification_suite)\b",
        re.M)
    for path in ROOT.rglob("*.py"):
        rel = path.relative_to(ROOT).parts
        if rel[0] not in ("adverge", "tests", "scripts", "gui", "peerforge"):
            continue
        if "__pycache__" in path.parts:
            continue
        if pattern.search(path.read_text(encoding="utf-8", errors="replace")):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == [], "modules import a declared-not-built surface: %s" % offenders


# ── hygiene: placeholders, retired spellings, one terminal section ───────


RETIRED = (
    "no_ac", "partial_ac", "full_ac", "main_sidekick_ac", "sidekick_ac",
    "llm_verifier_ac", "reviewer_ac", "batch_ac", "rsi_ac", "system_ac",
    "main_sidekick", "llm_verifier",
)


def test_the_part_has_no_placeholders():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part, "placeholder token %s in PART 377" % token
    assert "..." not in part, "an ellipsis placeholder remains in PART 377"
    assert "INV\u2011" not in part and "CHK\u2011" not in part, (
        "a U+2011 non-breaking hyphen appears in an identifier")
    assert "%%" not in part, "an unfilled documentation placeholder remains"


def test_the_part_writes_no_retired_legacy_spelling():
    part = _part()
    hits = []
    for token in RETIRED:
        for match in re.finditer(re.escape(token) + r"(?![a-z])", part):
            hits.append((token, part[max(0, match.start() - 40):match.start() + 40]))
    assert hits == [], "PART 377 writes a retired legacy spelling: %s" % hits[:4]


def test_the_part_names_no_retired_design_spec_path():
    """The live document may not name the pre-PART-361 tree (test_spec_live_paths)."""
    part = _part()
    assert "design/spec/" not in part, (
        "PART 377 names the retired design/spec/ tree")


def test_the_part_is_one_appended_terminal_section():
    text = _text()
    assert text.count(MARKER) == 1
    assert text.count(HEADING) == 1
    part = _part()
    assert part.count("\n**End of PART 377.**\n") == 1
    after_heading = part[len(HEADING):]
    assert not re.search(r"^# PART \d+", after_heading, re.M), (
        "a later Part heading follows PART 377")
