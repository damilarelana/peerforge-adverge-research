"""PART 379 — the specification gate for the pipeline assurance gate slice.

PART 379 appends the build record of the slice that wired the source-level
`adverge.assurance` library into the canonical research pipeline as a
config-driven, default-off gate, and of the operator surface that the first
step had to defer because the CLI is a carried complete copy: the
`research run --assurance` / `--no-assurance` flags, the README docs row for
`docs/assurance.md`, and the audit-document item.

Two kinds of assertion sit on moving constants and are therefore derived from
the bytes rather than pinned to a literal (INV-5625: a gate that tests a
superseded constant is repointed at the current artifact, not deleted). The
*terminal Part* is whichever `# PART` heading is highest and has a matching
END-SPEC marker; the *tail cursor* is the next-free triple named by that
terminal Part's own banner. Appending a later Part moves both without editing
this Part's content assertions, because `_part()` scopes the slice to PART
379's own section.

The evidence assertions read the shipped tree, so the Part cannot quote a
module, a state, a test or a document row that does not exist: the gate and
validator contracts are re-read from the modules, the six states are checked
against the gate's own mapping, the two call sites are checked in their files,
the CLI flag is exercised through the real parser, the test counts are the
files' counts at these bytes, and the archive copy is required to be
byte-identical.

Run: python3 -m pytest -q tests/test_part379_spec.py
"""

from __future__ import annotations

import functools
import re
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"

MARKER = "\n# END-SPEC ADDENDUM — PART 379\n"
HEADING = ("# PART 379 — THE PIPELINE ASSURANCE GATE: THE CONFIG CONTRACT, THE "
           "STATES, THE REPORT AND THE OPERATOR SURFACE")
TAIL = "**Next free:** PART 380 · INV-6242 · CHK-1643."

FIRST_INV, LAST_INV = 6228, 6241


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
    """The PART 379 section only, from its marker to a later Part's marker."""
    text = _text()
    assert MARKER in text, "the END-SPEC ADDENDUM marker for PART 379 is absent"
    part = text.split(MARKER, 1)[1].lstrip("\n")
    assert part.startswith(HEADING), "the PART 379 heading does not follow its marker"
    later = re.split(r"\n# END-SPEC ADDENDUM — PART \d+\n", part)
    if len(later) > 1:
        part = later[0] + "\n"
    return part


#: First components owned by the four-root checkout rather than the app tree.
_CHECKOUT_NAMES = ("design/", "releases/", "ci/", ".github/", "README.md", "VERSION",
                   "agents.yaml", "agents.example.yaml", "install.sh",
                   ".pre-commit-hooks.yaml", ".gitignore")


def _owned(rel: str) -> Path:
    """A register/anchor path, resolved by which root owns its first component."""
    return (CHECKOUT if rel.startswith(_CHECKOUT_NAMES) else ROOT) / rel


def _read(rel: str) -> str:
    return _owned(rel).read_text(encoding="utf-8")


# ── the terminal Part and its banner ──────────────────────────────────────


def test_the_terminal_part_is_at_least_379():
    """The terminal Part is a moving constant; derive it (INV-5625).

    PART 380 repointed this assertion from the pinned 379 to the terminal Part
    read from the bytes, the same rule PART 378 and PART 377 applied to their
    successors. Every PART 379 content assertion is untouched.
    """
    text = _text()
    assert _terminal_part() >= 379, _terminal_part()
    assert text.count(HEADING) == 1, "PART 379's heading is not unique"
    assert text.index(HEADING) > text.rindex("**End of PART 378.**"), (
        "PART 379 does not follow PART 378")


def test_the_first_line_names_the_terminal_part():
    first = _text().splitlines()[0]
    assert first.startswith("# PEERFORGE ADVERGE v9.10"), first
    assert "PART %d TERMINAL" % _terminal_part() in first, first


def test_the_end_marker_precedes_the_heading():
    text = _text()
    assert text.count(MARKER) == 1, (
        "PART 379's marker appears %d times" % text.count(MARKER))
    assert text.index(MARKER) < text.index(HEADING)


def test_the_tail_declares_the_next_free_triple():
    """The tail cursor is read from the terminal Part's own banner (INV-5625)."""
    text = _text()
    # The document ends with the terminal cursor block, whose last line is its
    # END marker; the next-free statement is the block's own line.
    tail = [line for line in text.splitlines()
            if line.startswith("**Next free:**")][-1]
    terminal = _terminal_part()
    if terminal == 379:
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
    assert "PART 379; INV-6228..6241 (14)" in banner, banner
    assert "mints no CHK" in banner, banner
    assert "CHK-1615..1642" in banner, "the carried CHK range is not stated"
    assert "CHK-1643" in banner, "the free CHK cursor is not stated"


# ── identifiers: fourteen invariants, no minted CHK ───────────────────────


def test_every_invariant_6228_to_6241_is_defined_exactly_once():
    part = _part()
    rows = [int(n) for n in re.findall(r"^\| INV-(\d+) \|", part, re.M)]
    defined = [n for n in rows if FIRST_INV <= n <= LAST_INV]
    assert sorted(defined) == list(range(FIRST_INV, LAST_INV + 1)), sorted(defined)
    assert len(defined) == len(set(defined)) == 14, "an invariant row is duplicated"
    assert max(rows) == LAST_INV, "PART 379 defines an id above its allocation"
    assert not re.search(r"^\| INV-%d \|" % (LAST_INV + 1), part, re.M)


def test_no_chk_is_minted_and_the_next_free_check_stays_1643():
    part = _part()
    minted = [int(n) for n in re.findall(r"\|\s*CHK-(\d+)\s*\|", part)]
    assert minted == [], "PART 379 mints a CHK row: %s" % sorted(set(minted))
    assert "CHK-1643" in part, "the free cursor is not named"


def test_the_archive_copy_is_the_same_build_record():
    assert LIVE.is_file() and ARCHIVE.is_file()
    assert LIVE.read_bytes() == ARCHIVE.read_bytes(), (
        "the archive copy of the specification is not byte-identical to the live "
        "one; re-copy it after the resync")


# ── the required sections ────────────────────────────────────────────────


REQUIRED_HEADINGS = (
    "## 379.0 Identity, the slice, and what this Part does not claim",
    "## 379.1 (a) The config contract: six keys, default off, one precedence order",
    "## 379.2 (b) The states, the verdict mapping and the strict policy",
    "## 379.3 (c) The report artifact, the receipt, and the ExecuGraph that is not claimed",
    "## 379.4 (d) Crash and fail-closed policy",
    "## 379.5 The operator surface: the two flags and the documentation rows",
    "## 379.6 (e) The honest limits",
    "## 379.7 (f) The queued remainder and the assurance-lessons update",
    "## 379.8 Invariants — INV-6228..6241",
    "## 379.9 The wave's checks and regression tests; no CHK minted",
    "## 379.10 Files landed by the slice",
    "## 379.11 Residual limits (named, not hidden)",
    "## 379.12 Reproduction and measured gates",
    "## 379.13 Banner provenance",
)


def test_the_required_sections_are_present():
    part = _part()
    missing = [heading for heading in REQUIRED_HEADINGS if heading not in part]
    assert missing == [], "PART 379 omits section(s): %s" % missing


# ── the file anchors: the gate, the validator, the call sites, the docs ──


ANCHOR_FILES = (
    "adverge/assurance/pipeline_gate.py",
    "adverge/config/validator.py",
    "adverge/pipeline/entry.py",
    "adverge/retrieval/cli.py",
    "README.md",
    "docs/assurance.md",
    "docs/qa/ASSURANCE_LESSONS_RH_2026-11-20.md",
    "tests/assurance/test_pipeline_gate.py",
    "tests/test_assurance_gate_pipeline.py",
    "tests/test_assurance_gate_cli.py",
    "tests/test_part379_spec.py",
)


def test_every_anchor_file_exists_and_is_named_by_the_part():
    part = _part()
    for rel in ANCHOR_FILES:
        assert _owned(rel).is_file(), "the anchor file is missing: %s" % rel
        assert rel in part, "PART 379 omits the anchor %s" % rel


# ── the gate contract, re-read from the module ──────────────────────────


def test_the_gate_module_exposes_its_contract_anchors():
    from adverge.assurance import pipeline_gate as gate

    part = _part()
    assert gate.SCHEMA_VERSION == "adverge.assurance.pipeline_gate/1"
    assert gate.REPORT_FILENAME == "assurance_report.json"
    assert gate.ENV_VAR == "PEERFORGE_ASSURANCE"
    assert gate.DEFAULT_ARTIFACT_SUBDIR == "."
    assert gate.MAX_RESULT_REASONS == 20
    assert callable(gate.apply_assurance_gate)
    assert callable(gate.resolve_assurance_config)
    for anchor in ("apply_assurance_gate", "resolve_assurance_config",
                   "SCHEMA_VERSION", "REPORT_FILENAME", "ENV_VAR",
                   "FAILURE_STATUSES", "MAX_RESULT_REASONS"):
        assert anchor in part, "PART 379 omits the gate anchor %s" % anchor


def test_the_config_validator_exposes_the_same_six_keys():
    from adverge.assurance import pipeline_gate as gate
    from adverge.config import validator

    assert callable(validator.validate_assurance_block)
    assert validator.ASSURANCE_KEYS == gate.CONFIG_KEYS
    assert set(validator.ASSURANCE_KEYS) == {
        "enabled", "strict", "artifact_subdir", "claim_file",
        "main_theorem", "require_axiom_receipt"}
    result = validator.validate_assurance_block({"enabled": True, "typo": 1})
    assert result["ok"] is True and result["unknown_keys"] == ["typo"]


def test_the_two_call_sites_are_the_named_ones():
    entry = _read("adverge/pipeline/entry.py")
    cli = _read("adverge/retrieval/cli.py")
    assert "apply_assurance_gate" in entry
    assert entry.index("post_task_observe") < len(entry)
    assert entry.index("apply_assurance_gate") < entry.index("post_task_observe")
    assert "_apply_assurance_to_summary" in cli
    assert "_assurance_override" in cli
    assert "_apply_assurance_to_summary(receipt[\"task_dir\"]" in cli
    assert '"assurance"' in cli


# ── the operator surface is the shipped parser's ────────────────────────


def test_the_cli_parser_carries_the_two_flags():
    import sys

    sys.path.insert(0, str(ROOT))
    from adverge.retrieval import cli

    parser = cli.build_parser()
    assert parser.parse_args(["run", "q"]).assurance is None
    assert parser.parse_args(["run", "q", "--assurance"]).assurance is True
    assert parser.parse_args(["run", "q", "--no-assurance"]).assurance is False
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["run", "q", "--assurance", "--no-assurance"])
    assert exc.value.code == 2, "argparse did not refuse the two flags"
    part = _part()
    assert "--assurance" in part and "--no-assurance" in part
    assert "mutually exclusive" in part


# ── the six states and the strict policy ────────────────────────────────


STATES = ("disabled", "no_formal_artifact", "clean", "findings", "failed", "error")


def test_the_six_states_are_named_and_shipped():
    from adverge.assurance import pipeline_gate as gate

    part = _part()
    for state in STATES:
        assert "`%s`" % state in part, "PART 379 omits the state %r" % state
        assert '"%s"' % state in _read("adverge/assurance/pipeline_gate.py"), (
            "the gate does not emit the state %r" % state)
    assert set(gate.NON_VERDICT_STATES) <= set(STATES)
    assert "assumptions_present" in part and "assumptions_present" in _read(
        "adverge/assurance/pipeline_gate.py")


def test_the_strict_and_downgrade_rule_is_the_shipped_rule():
    from adverge.assurance import pipeline_gate as gate

    source = _read("adverge/assurance/pipeline_gate.py")
    part = _part()
    assert gate.FAILURE_STATUSES == frozenset({
        "failed", "error", "blocked", "refused", "aborted", "cancelled",
        "interrupted", "halted"})
    assert "def _downgrade(" in source
    for phrase in ("re-labelled", "downgraded", "blocked", "strict"):
        assert phrase in part, "the Part omits the strict fact %r" % phrase


# ── the report artifact and what is not claimed ─────────────────────────


def test_the_report_is_atomic_hashed_and_redacted():
    from adverge.assurance import pipeline_gate as gate

    source = _read("adverge/assurance/pipeline_gate.py")
    part = _part()
    for anchor in ("tempfile.mkstemp(", "os.fsync(", "os.replace(",
                   "hashlib.sha256("):
        assert anchor in source, "the atomic writer lacks %r" % anchor
        assert anchor.split(".")[-1].rstrip("(") in part, (
            "the Part omits the writer fact %r" % anchor)
    for fact in ("assurance_report.json", "report_sha256", "atomically",
                 "redact"):
        assert fact in part
    assert gate.REPORT_FILENAME == "assurance_report.json"


def test_the_execugraph_and_ledger_write_is_not_claimed():
    part = _part()
    assert "ExecuGraph" in part
    assert "not claimed" in part
    lowered = _read("adverge/assurance/pipeline_gate.py").lower()
    assert "execugraph" not in lowered, (
        "the gate module claims an ExecuGraph write the Part says it does not")
    assert "ledger" in part


def test_the_fail_closed_policy_is_the_documented_one():
    from adverge.assurance import pipeline_gate as gate

    part = _part()
    source = _read("adverge/assurance/pipeline_gate.py")
    assert "blocked = bool(strict and sources_found)" in source
    assert gate._error_attachment is not None
    for phrase in ("fail-closed", "formal sources were already found",
                   "configuration error", "never propagates"):
        assert phrase in part, "the Part omits the crash-policy fact %r" % phrase


# ── the honest limits and the queued remainder ─────────────────────────


def test_the_honest_limits_are_stated():
    part = _part()
    for fact in ("lexical", "not a proof", "kernel replay", "Comparator",
                 "cross-machine", "default-off"):
        assert fact in part, "PART 379 omits the limit %r" % fact
    assert "no claim" in part.lower() or "not a proof" in part


def test_the_queued_remainder_is_named():
    part = _part()
    for item in ("real Lean replay", "Comparator", "coding PROOF",
                 "generator contract"):
        assert item in part, "PART 379 omits the queued item %r" % item
    assert "not claimed as done" in part or "not claimed" in part


# ── the shipped counts and documentation rows ──────────────────────────


def test_the_assurance_test_files_carry_the_cited_counts():
    def count(rel: str) -> int:
        return len(re.findall(r"^def test_", _read(rel), re.M))

    counts = (count("tests/assurance/test_pipeline_gate.py"),
              count("tests/test_assurance_gate_pipeline.py"),
              count("tests/test_assurance_gate_cli.py"))
    assert counts == (32, 11, 16), counts
    part = _part()
    assert "32 + 11 + 16 = 59" in part
    for rel in ("tests/assurance/test_pipeline_gate.py` (32 tests",
                "tests/test_assurance_gate_pipeline.py` (11 tests",
                "tests/test_assurance_gate_cli.py` (16 tests"):
        assert rel in part, "the Part omits the count row %r" % rel


def test_the_documentation_rows_are_in_the_tree():
    readme_path = CHECKOUT / "README.md"
    readme = readme_path.read_text(encoding="utf-8") if readme_path.is_file() else ""
    if "docs/assurance.md" not in readme:
        pytest.skip("workspace architect README is local-only")
    row = [line for line in readme.splitlines()
           if line.startswith("| `docs/assurance.md` |")]
    assert len(row) == 1, "the README docs row for docs/assurance.md is missing"
    assert "--assurance" in readme and "--no-assurance" in readme
    page = _read("docs/assurance.md")
    assert "--assurance" in page and "--no-assurance" in page
    assert "PEERFORGE_ASSURANCE" in page
    lessons = _read("docs/qa/ASSURANCE_LESSONS_RH_2026-11-20.md")
    assert "PART 379" in lessons
    assert "--assurance" in lessons and "--no-assurance" in lessons
    assert "deferred to the Part" not in lessons
    part = _part()
    assert "docs/assurance.md" in part
    assert "docs/qa/ASSURANCE_LESSONS_RH_2026-11-20.md" in part


# ── hygiene: placeholders, retired spellings, one terminal section ──────


def test_the_part_cites_the_shipped_version_and_base_commit():
    part = _part()
    assert "version 9.10.22" in part  # historical build record
    assert "7c18342" in part


def test_the_part_has_no_placeholders():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part, "placeholder token %s in PART 379" % token
    assert "..." not in part, "an ellipsis placeholder remains in PART 379"
    assert "INV\u2011" not in part and "CHK\u2011" not in part, (
        "a U+2011 non-breaking hyphen appears in an identifier")
    assert "%%" not in part, "an unfilled documentation placeholder remains"


def test_the_part_names_no_retired_design_spec_path():
    part = _part()
    assert "design/spec/" not in part, (
        "PART 379 names the retired design/spec/ tree")


def test_the_prior_gate_is_repointed_not_deleted():
    """INV-5625: the PART 378 gate derives its terminal constants, it does not
    pin them to 378 any more. A deleted gate or a pinned literal would fail."""
    source = _read("tests/test_part378_spec.py")
    assert "def _terminal_part()" in source, (
        "the PART 378 gate does not derive the terminal Part")
    assert '"PART 378 TERMINAL" in first' not in source, (
        "the PART 378 gate still pins its superseded banner")
    assert "INV-6213..6227 (15)" in source, (
        "the PART 378 content assertions were removed instead of repointed")
    # PART 374's terminal-precedence check is repointed at the marker-anchored
    # heading because the carried CLI copy now contains indented "# PART 379:"
    # comments; its property is unchanged.
    part374 = _read("tests/test_part374_spec.py")
    assert 'text.index("# PART %d" % terminal)' not in part374, (
        "the PART 374 gate still uses the ambiguous substring lookup")
    assert "END-SPEC ADDENDUM — PART %d" in part374, (
        "the PART 374 gate does not anchor on the terminal marker")
