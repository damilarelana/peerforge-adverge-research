"""PART 375 — the specification gate for the capability-honesty wave.

PART 375 appends the build record of the capability-honesty and count-agreement
wave, and the two decisions that closed open audit items without shipping new
surfaces (the nine Wave-1 panels stay declared-not-built; the retired mode
spellings stay in the historical evidence trees). This suite is the Part's own
structural gate.

What it pins, and what it derives:

  * the terminal Part is read from the bytes — this is the Part's own gate, and
    a later append moves the terminal Part without editing a PART 375 content
    assertion (INV-5625: a gate that tests a superseded constant is repointed at
    the current artifact, not deleted);
  * the banner, the END-SPEC marker and the tail cursor agree with the bytes;
  * the nine invariants `INV-6175..6183` are each defined by exactly one row and
    no id above the range is minted as a definition;
  * the Part mints no `CHK`, and the allocation line carries the range and the
    free cursor;
  * the archive copy is byte-identical to the live document;
  * the five required sections (capability honesty, declared-not-built, legacy
    residue, count agreement, environment-exposure input) are present, and each
    claim is cross-checked against the shipped file it names;
  * the Part writes no placeholder token and no retired legacy spelling.

Every cross-check reads the shipped tree, so the document cannot quote a file
that does not contain the fact: the runbook anchors, the panel mount count, the
rail sentence, the `plural` helper, the plural regression test and the archived
environment plan are all asserted where they live.

Run: python3 -m pytest -q tests/test_part375_spec.py
"""

from __future__ import annotations

import functools
import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
RUNBOOK = ROOT / "docs/USER-RUNBOOK.md"
I18N = ROOT / "gui/frontend/i18n.js"
SHELL = ROOT / "gui/frontend/shell.js"
INDEX = ROOT / "gui/frontend/index.html"
PLURAL_TEST = ROOT / "tests/test_part380_plural.py"
ENV_PLAN = CHECKOUT / (
    "design/specs/archive/improvement-plans/"
    "fix-environment-exposure-vulnerability-improvement-plans.md")

MARKER = "\n# END-SPEC ADDENDUM — PART 375\n"
HEADING = "# PART 375 — CAPABILITY HONESTY"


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
    """The PART 375 section only, from its marker to the next Part's marker."""
    text = _text()
    assert MARKER in text, "the END-SPEC ADDENDUM marker for PART 375 is absent"
    part = text.split(MARKER, 1)[1].lstrip("\n")
    assert part.startswith(HEADING), "the PART 375 heading does not follow its marker"
    later = re.split(r"\n# END-SPEC ADDENDUM — PART \d+\n", part)
    if len(later) > 1:
        part = later[0] + "\n"
    return part


# ── the terminal Part and its banner ──────────────────────────────────────


def test_the_terminal_part_is_at_least_375():
    text = _text()
    assert _terminal_part() >= 375, _terminal_part()
    assert text.count(HEADING) == 1, "PART 375's heading is not unique"
    assert text.index(HEADING) > text.rindex("**End of PART 374.**"), (
        "PART 375 does not follow PART 374")


def test_the_first_line_names_part_375_terminal():
    """The banner belongs to the terminal Part; this Part's name is in its heading.

    Pinning ``PART 375 TERMINAL`` would fail on the next append for the only
    reason the append happens, so the banner is derived and the PART 375 heading
    is asserted separately by `test_the_terminal_part_is_at_least_375`.
    """
    first = _text().splitlines()[0]
    assert "PART %d TERMINAL" % _terminal_part() in first, first
    assert first.startswith("# PEERFORGE ADVERGE v9.10"), first


def test_the_end_marker_precedes_the_heading():
    text = _text()
    assert text.count(MARKER) == 1, "PART 375's marker appears %d times" % text.count(MARKER)
    assert text.index(MARKER) < text.index(HEADING)


def test_the_tail_declares_the_next_free_triple():
    """The tail cursor is read from the terminal Part's own banner (INV-5625)."""
    text = _text()
    # The document now ends with the terminal cursor block, whose last line is
    # its END marker; the next-free statement is the block's own line.
    tail = [line for line in text.splitlines()
            if line.startswith("**Next free:**")][-1]
    terminal = _terminal_part()
    if terminal == 375:
        assert tail == "**Next free:** PART 376 · INV-6184 · CHK-1643.", tail
        return
    banner = re.search(
        r"^> \*\*Next free after PART %d:\*\* PART (\d+); INV-(\d+); CHK-(\d+)\.$"
        % terminal, text, re.M)
    assert banner, (
        "the terminal Part %d has no 'Next free after PART' banner" % terminal)
    expected = "**Next free:** PART %s · INV-%s · CHK-%s." % banner.groups()
    assert tail == expected, tail


def test_the_allocation_line_states_the_range_and_carries_the_chk_cursor():
    part = _part()
    banner = next(line for line in part.splitlines() if "Identifier allocation:" in line)
    assert "INV-6175..6183 (9)" in banner, banner
    assert "mints no CHK" in banner, banner
    assert "CHK-1615..1642" in banner, "the carried CHK range is not stated"
    assert "CHK-1643" in banner, "the free CHK cursor is not stated"


# ── identifiers: nine invariants, no minted CHK ───────────────────────────


def test_every_invariant_6175_to_6183_is_defined_exactly_once():
    part = _part()
    rows = re.findall(r"^\| INV-(61[78]\d) \|", part, re.M)
    defined = [int(n) for n in rows]
    assert sorted(defined) == list(range(6175, 6184)), sorted(defined)
    assert len(defined) == len(set(defined)) == 9, "an invariant row is duplicated"
    # Nothing above the allocation may be defined, and the next-free id is only
    # a cursor mention, never a definition.
    every_row = [int(n) for n in re.findall(r"^\| INV-(\d+) \|", part, re.M)]
    assert max(every_row) == 6183, "PART 375 defines an id above its allocation"
    assert not re.search(r"^\| INV-6184 \|", part, re.M)


def test_no_chk_is_minted_and_the_next_free_check_stays_1643():
    part = _part()
    minted = [int(n) for n in re.findall(r"\|\s*CHK-(\d+)\s*\|", part)]
    assert minted == [], "PART 375 mints a CHK row: %s" % sorted(set(minted))
    assert "CHK-1643" in part, "the free cursor is not named"


# ── the archive copy is the same build record ─────────────────────────────


def test_the_archive_copy_is_the_same_build_record():
    assert LIVE.is_file() and ARCHIVE.is_file()
    assert LIVE.read_bytes() == ARCHIVE.read_bytes(), (
        "the archive copy of the specification is not byte-identical to the live one; "
        "re-copy it after the resync")


# ── the five required sections, each cross-checked against its file ───────


REQUIRED_HEADINGS = (
    "## 375.1 The capability-honesty contract",
    "## 375.2 The declared-not-built decision for the nine Wave-1 panels",
    "## 375.3 The legacy-residue decision",
    "## 375.4 The count-agreement rule for UI copy",
    "## 375.5 The environment-exposure plan is an input",
)


def test_the_five_required_sections_are_present():
    part = _part()
    missing = [heading for heading in REQUIRED_HEADINGS if heading not in part]
    assert missing == [], "PART 375 omits section(s): %s" % missing


CAPABILITIES = (
    ("install_engine", "adverge/local/local_engine.py",
     "tests/research/test_research_closure.py"),
    ("apply_secrets_template", "adverge/security/supply_chain.py",
     "tests/security/test_honest_unavailable.py"),
    ("_check_binary_integrity", "adverge/security/runtime_integrity.py",
     "tests/security/test_honest_unavailable.py"),
    ("audit", "adverge/security/rust_auditor.py", "tests/test_rust_auditor.py"),
)


def test_the_capability_contract_names_each_surface_its_test_and_its_fields():
    part = _part()
    for entry, module, test in CAPABILITIES:
        assert entry in part, "the contract omits %s" % entry
        assert module in part, "the contract omits %s" % module
        assert (ROOT / module).is_file(), "the contract names a missing file: %s" % module
        assert test in part, "the contract omits the test for %s" % entry
        assert (ROOT / test).is_file(), "the contract names a missing test: %s" % test
    # The four fields that make an unavailable record actionable.
    for field in ("`missing`", "`operator_path`", "`owner`", "`doc`"):
        assert field in part, "the contract omits the field %s" % field
    assert "never fabricates `ok`" in part
    assert "unavailable" in part and "mismatch" in part and "refused" in part


def test_every_doc_pointer_resolves_to_a_runbook_anchor():
    part = _part()
    runbook = RUNBOOK.read_text(encoding="utf-8")
    anchors = (
        ("#enabling-the-engine-cli", "Enabling the engine CLI"),
        ("#enabling-the-secrets-template", "Enabling the secrets template"),
        ("#enabling-binary-integrity", "Enabling binary integrity"),
        ("#enabling-the-rust-audit", "Enabling the Rust audit"),
    )
    for anchor, heading in anchors:
        assert anchor in part, "the contract omits the doc pointer %s" % anchor
        assert ("### " + heading) in runbook, (
            "the runbook has no heading for %s" % heading)


def test_the_deferral_class_is_retained_and_scoped():
    part = _part()
    assert "DeferredError" in part, "the retained import contract is not stated"
    assert "chaos" in part, "the surviving deliberate raise is not scoped to chaos"
    assert "never" in part


# ── the declared-not-built decision ───────────────────────────────────────


WAVE_1_PANELS = ("Pipeline status", "Approvals", "Trace", "Agent tree", "Budget",
                 "Pattern observatory", "Blind spots", "Reports", "Search")


def test_the_nine_wave_1_panels_are_named_and_measured():
    part = _part()
    for label in WAVE_1_PANELS:
        assert label in part, "the decision omits the panel %s" % label
    # The measured facts it quotes must be the page's facts, not a guess.
    mounts = re.findall(r'data-panel="([^"]+)"', INDEX.read_text(encoding="utf-8"))
    assert len(mounts) == len(set(mounts)) == 17, len(mounts)
    assert "`[data-panel]` containers" in part, "the container count is not stated"
    assert "| 17 |" in part, "the measured container count 17 is not stated"
    shell = SHELL.read_text(encoding="utf-8")
    assert "39 of the 57 rail entries" in shell, "the shell no longer states the count"
    assert "39 of the 57 rail entries" in part, (
        "the Part does not quote the sentence the shell prints")
    assert "declared-not-built" in part or "declared, not built" in part.lower()


def test_the_decision_is_ratified_and_names_what_mounting_requires():
    part = _part()
    assert "stay declared-not-built" in part
    assert "closed by decision, not by mounting" in part
    assert "ratified" in part
    for piece in ("route", "module", "container", "test"):
        assert piece in part, "the mounting requirement omits %s" % piece
    assert "no panel, route or destination is deleted" in part or (
        "No panel, destination, route" in part)


# ── the legacy-residue decision ───────────────────────────────────────────


ALLOWLIST_GLOBS = (
    "**/design/specs/audits/**",
    "**/design/specs/archive/**",
    "**/improvement-plans/**",
    "**/workspace/**/*.md",
    "**/tests/**",
)


def test_the_legacy_residue_rule_names_the_census_allowlist():
    part = _part()
    for glob in ALLOWLIST_GLOBS:
        assert glob in part, "the residue rule omits the allowlist glob %s" % glob
    assert "supervisor-prep/scripts/qa/mode_contract_gate.py" in part
    assert "not rewritten" in part or "not rewritten:" in part
    assert "live specification is canonical" in part or "live build specification" in part
    # The gate's subtract rule and its current value are stated as measurements.
    assert "subtract" in part
    # The label in the Part is historical; the file lives in the sibling's
    # application tree since the four-root move.
    gate = (CHECKOUT.parent / "supervisor-prep" / "development" / "code"
            / "scripts/qa/mode_contract_gate.py")
    assert gate.is_file(), "the five-repo gate named by the Part is missing"


# ── the count-agreement rule ──────────────────────────────────────────────


def test_the_plural_rule_is_stated_and_the_shipped_helper_implements_it():
    part = _part()
    assert "plural(n, one, many)" in part
    assert "Number(n) === 1 ? one : many" in part
    assert "tests/test_part380_plural.py" in part
    assert PLURAL_TEST.is_file()
    i18n = I18N.read_text(encoding="utf-8")
    assert "function plural(n, one, many)" in i18n
    assert "Number(n) === 1 ? one : many" in i18n
    assert "plural: plural" in i18n, "the helper is not exported as PeerForgeI18n.plural"
    for key in ("rail.sections", "vitals.label.recorded_run_s"):
        assert key in part, "the count pair %s is not named" % key
        assert (key + ".one") in i18n and (key + ".many") in i18n, (
            "the catalogue lacks both forms of %s" % key)
    assert "en" in part and "fr" in part


# ── the archived environment-exposure input ───────────────────────────────


def test_the_environment_exposure_plan_is_classified_as_an_input():
    part = _part()
    assert "fix-environment-exposure-vulnerability-improvement-plans.md" in part
    assert ENV_PLAN.is_file(), "the archived plan the Part names is missing"
    assert len(ENV_PLAN.read_text(encoding="utf-8").splitlines()) > 400
    assert "not a capability claim" in part
    assert "no product surface" in part
    assert "input" in part.lower()


# ── hygiene: placeholders, retired spellings, one section ─────────────────


RETIRED = (
    "no_ac", "partial_ac", "full_ac", "main_sidekick_ac", "sidekick_ac",
    "llm_verifier_ac", "reviewer_ac", "batch_ac", "rsi_ac", "system_ac",
    "main_sidekick", "llm_verifier",
)


def test_the_part_has_no_placeholders():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part, "placeholder token %s in PART 375" % token
    assert "..." not in part, "an ellipsis placeholder remains in PART 375"
    assert "INV\u2011" not in part and "CHK\u2011" not in part, (
        "a U+2011 non-breaking hyphen appears in an identifier")


def test_the_part_writes_no_retired_legacy_spelling():
    part = _part()
    hits = []
    for token in RETIRED:
        for match in re.finditer(re.escape(token) + r"(?![a-z])", part):
            hits.append((token, part[max(0, match.start() - 40):match.start() + 40]))
    assert hits == [], "PART 375 writes a retired legacy spelling: %s" % hits[:4]


def test_the_part_is_one_appended_terminal_section():
    text = _text()
    assert text.count(MARKER) == 1
    assert text.count(HEADING) == 1
    part = _part()
    assert part.count("\n**End of PART 375.**\n") == 1
    after_heading = part[len(HEADING):]
    assert not re.search(r"^# PART \d+", after_heading, re.M), (
        "a later Part heading follows PART 375")
