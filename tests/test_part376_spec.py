"""PART 376 — the specification gate for the browser-QA wave.

PART 376 appends the build record of the executed browser-QA wave: fourteen
console defects (four P1, ten P2), each with the fix that now carries the
behaviour and the test or node harness that would have failed before it, plus the
disposition of the archived external UX audit (4 BLOCKERs closed by PART 373;
39 gaps triaged, nothing implemented here). This suite is the Part's own
structural gate.

Two kinds of assertion sit on moving constants and are therefore derived from the
bytes rather than pinned to a literal (INV-5625: a gate that tests a superseded
constant is repointed at the current artifact, not deleted). The *terminal Part*
is whichever `# PART` heading is highest and has a matching END-SPEC marker; the
*tail cursor* is the next-free triple named by that terminal Part's own banner.
Appending a later Part moves both without editing this Part's content assertions,
because `_part()` scopes the slice to PART 376's own section.

The evidence assertions read the shipped tree, so the Part cannot quote a file
that does not contain the fact: each R-01..R-14 row is checked against the source
file and the test that names it, the seven harness summaries are checked against
the Python gate that requests them, and the triage figures are checked against
the triage document.

Run: python3 -m pytest -q tests/test_part376_spec.py
"""

from __future__ import annotations

import functools
import hashlib
import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
QA_TEST = ROOT / "tests/test_qa_rc_fixes.py"
HARNESSES = ROOT / "tests/fixtures/qa_rc"
TRIAGE = ROOT / "docs/qa/UX_AUDIT_TRIAGE_2026-11-20.md"
AUDIT_PDF = CHECKOUT / (
    "design/specs/archive/improvement-plans/"
    "Auto-Research_UX_Audit_PeerForge_v9.10.pdf")

MARKER = "\n# END-SPEC ADDENDUM — PART 376\n"
HEADING = "# PART 376 — BROWSER-QA CORRECTNESS"
TAIL = "**Next free:** PART 377 · INV-6198 · CHK-1643."

FIRST_INV, LAST_INV = 6184, 6197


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
    """The PART 376 section only, from its marker to the next Part's marker."""
    text = _text()
    assert MARKER in text, "the END-SPEC ADDENDUM marker for PART 376 is absent"
    part = text.split(MARKER, 1)[1].lstrip("\n")
    assert part.startswith(HEADING), "the PART 376 heading does not follow its marker"
    later = re.split(r"\n# END-SPEC ADDENDUM — PART \d+\n", part)
    if len(later) > 1:
        part = later[0] + "\n"
    return part


# ── the terminal Part and its banner ──────────────────────────────────────


def test_the_terminal_part_is_at_least_376():
    text = _text()
    assert _terminal_part() >= 376, _terminal_part()
    assert text.count(HEADING) == 1, "PART 376's heading is not unique"
    assert text.index(HEADING) > text.rindex("**End of PART 375.**"), (
        "PART 376 does not follow PART 375")


def test_the_first_line_names_the_terminal_part():
    """The banner is a moving constant; derive it (INV-5625).

    PART 377 repointed this assertion from the pinned "PART 376 TERMINAL" to the
    terminal Part read from the bytes, because appending a later Part is the
    only reason the first line changes. The PART 376 content assertions are
    untouched.
    """
    first = _text().splitlines()[0]
    assert first.startswith("# PEERFORGE ADVERGE v9.10"), first
    assert "PART %d TERMINAL" % _terminal_part() in first, first


def test_the_end_marker_precedes_the_heading():
    text = _text()
    assert text.count(MARKER) == 1, (
        "PART 376's marker appears %d times" % text.count(MARKER))
    assert text.index(MARKER) < text.index(HEADING)


def test_the_tail_declares_the_next_free_triple():
    """The tail cursor is read from the terminal Part's own banner (INV-5625).

    Pinning the triple here would redden this gate on every later append for the
    only reason the append happens. The property is agreement: the terminal
    Part's banner states the next-free triple, and the terminal cursor block's
    next-free line states the same triple.
    """
    text = _text()
    # The document now ends with the terminal cursor block, whose last line is
    # its END marker; the next-free statement is the block's own line.
    tail = [line for line in text.splitlines()
            if line.startswith("**Next free:**")][-1]
    terminal = _terminal_part()
    if terminal == 376:
        assert tail == TAIL, tail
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
    banner = next(line for line in part.splitlines()
                  if "Identifier allocation:" in line)
    assert "INV-6184..6197 (14)" in banner, banner
    assert "mints no CHK" in banner, banner
    assert "CHK-1615..1642" in banner, "the carried CHK range is not stated"
    assert "CHK-1643" in banner, "the free CHK cursor is not stated"


# ── identifiers: fourteen invariants, no minted CHK ───────────────────────


def test_every_invariant_6184_to_6197_is_defined_exactly_once():
    part = _part()
    rows = [int(n) for n in re.findall(r"^\| INV-(\d+) \|", part, re.M)]
    defined = [n for n in rows if FIRST_INV <= n <= LAST_INV]
    assert sorted(defined) == list(range(FIRST_INV, LAST_INV + 1)), sorted(defined)
    assert len(defined) == len(set(defined)) == 14, "an invariant row is duplicated"
    assert max(rows) == LAST_INV, "PART 376 defines an id above its allocation"
    assert not re.search(r"^\| INV-%d \|" % (LAST_INV + 1), part, re.M)


def test_no_chk_is_minted_and_the_next_free_check_stays_1643():
    part = _part()
    minted = [int(n) for n in re.findall(r"\|\s*CHK-(\d+)\s*\|", part)]
    assert minted == [], "PART 376 mints a CHK row: %s" % sorted(set(minted))
    assert "CHK-1643" in part, "the free cursor is not named"


# ── the archive copy is the same build record ─────────────────────────────


def test_the_archive_copy_is_the_same_build_record():
    assert LIVE.is_file() and ARCHIVE.is_file()
    assert LIVE.read_bytes() == ARCHIVE.read_bytes(), (
        "the archive copy of the specification is not byte-identical to the live "
        "one; re-copy it after the resync")


# ── the fourteen required sections ───────────────────────────────────────


REQUIRED_HEADINGS = (
    "## 376.1 (R-01) The English dictionary is English",
    "## 376.2 (R-02) The command palette opens every time",
    "## 376.3 (R-03) The stored theme is applied at boot",
    "## 376.4 (R-04) An unknown browser path is the console shell",
    "## 376.5 (R-05) The submit gate reads the task text",
    "## 376.6 (R-06) The collapse control says what pressing it will do",
    "## 376.7 (R-07) A rail item chosen from a drill-down route",
    "## 376.8 (R-08) The sequential strip shows the matrix's pool",
    "## 376.9 (R-09) Destructive writes confirm first",
    "## 376.10 (R-10, R-11) Tables and inputs have programmatic names",
    "## 376.11 (R-12) The light-theme accent clears AA",
    "## 376.12 (R-13) The \"configured\" count agrees",
    "## 376.13 (R-14) The mode title no longer promises the URL",
    "## 376.14 (n) The external UX audit",
)


def test_the_fourteen_required_sections_are_present():
    part = _part()
    missing = [heading for heading in REQUIRED_HEADINGS if heading not in part]
    assert missing == [], "PART 376 omits section(s): %s" % missing


# ── the fixed-vs-test evidence rows ───────────────────────────────────────


EVIDENCE = (
    ("R-01", "gui/frontend/i18n.js", '"vitals.label.round": "round"',
     "test_r01_english_vitals_are_english"),
    ("R-02", "gui/frontend/palette.js", "if (!this.root) { this.build(); }",
     "test_r02_the_palette_reopens_after_close"),
    ("R-03", "gui/frontend/boot.js", "function applyStoredTheme()",
     "test_r03_a_stored_theme_is_applied_before_first_paint"),
    ("R-04", "gui/backend/main.py", "def is_browser_path(url_path):",
     "test_r04_unknown_browser_path_serves_the_shell_with_404"),
    ("R-05", "gui/frontend/ask-composer.js", "hasTask",
     "test_r05_the_submit_gate_reads_the_task_text"),
    ("R-06", "gui/frontend/panels.js",
     "function setToggleLabel(root, collapsed)",
     "test_r06_the_collapse_control_flips_its_label_and_aria"),
    ("R-07", "gui/frontend/shell.js", "here.pathname !== destination.path",
     "test_r07_a_rail_item_from_a_drilldown_navigates_in_page"),
    ("R-08", "gui/frontend/ask-composer.js",
     "function sequencePoolDecision(pool, statusBody)",
     "test_r08_an_empty_agents_yaml_keeps_the_matrix_pool_visible"),
    ("R-09", "gui/frontend/research-panel.js", "function confirmWrite(message)",
     "test_r09_rotate_and_refuse_confirm_before_writing"),
    ("R-10", "gui/frontend/settings-page.js", 'table.setAttribute("aria-label"',
     "test_r10_the_research_and_settings_tables_are_named"),
    ("R-11", "gui/frontend/sources-workspace.js",
     'composerInput.setAttribute("aria-label"',
     "test_r11_the_provider_model_inputs_and_sources_controls_are_named"),
    ("R-12", "gui/frontend/theme.css", "--pf-accent: #0a63bd",
     "test_r12_light_theme_accent_clears_aa_on_the_button_surface"),
    ("R-13", "gui/frontend/shell.js", 'plural(count, "status.configured_one"',
     "test_r13_the_status_strip_agrees_with_its_count"),
    ("R-14", "gui/frontend/index.html", "not written to the URL",
     "test_r14_the_mode_select_no_longer_promises_the_url"),
)


def test_the_part_names_every_fixed_defect_and_its_test():
    part = _part()
    for rid, _rel, _marker, test_name in EVIDENCE:
        assert rid in part, "the Part omits %s" % rid
        assert test_name in part, "the Part omits the test %s for %s" % (test_name, rid)
        assert ("def " + test_name) in QA_TEST.read_text(encoding="utf-8"), (
            "the test named for %s does not exist: %s" % (rid, test_name))


def test_every_quoted_fix_is_in_the_shipped_file_it_names():
    for _rid, rel, marker, _test_name in EVIDENCE:
        target = ROOT / rel
        assert target.is_file(), "the Part names a missing file: %s" % rel
        assert marker in target.read_text(encoding="utf-8"), (
            "%s does not contain %r, so the Part quotes a fact the tree does not "
            "carry" % (rel, marker))


def test_the_seven_harnesses_exist_and_state_the_summaries_the_part_claims():
    part = _part()
    summaries = {
        "palette_reopen_test.js": "10/10",
        "boot_theme_test.js": "7/7",
        "panels_toggle_test.js": "9/9",
        "providers_plural_test.js": "4/4",
        "research_confirm_test.js": "8/8",
        "sequence_pool_test.js": "8/8",
        "shell_rail_nav_test.js": "6/6",
    }
    gate = QA_TEST.read_text(encoding="utf-8")
    for name, summary in summaries.items():
        script = HARNESSES / name
        assert script.is_file(), "the harness %s is missing" % name
        assert "SUMMARY" in script.read_text(encoding="utf-8"), (
            "%s reports no SUMMARY" % name)
        assert '_assert_harness("%s", "%s")' % (name, summary) in gate, (
            "the QA gate does not request %s at %s" % (name, summary))
        assert summary in part, "the Part does not state %s for %s" % (summary, name)


def test_the_qa_suite_is_the_fourteen_defect_regression_suite():
    source = QA_TEST.read_text(encoding="utf-8")
    tests = re.findall(r"^def (test_r\d\d_[a-z0-9_]+)", source, re.M)
    assert len(tests) == 17, tests
    for rid in range(1, 15):
        assert any(t.startswith("test_r%02d_" % rid) for t in tests), (
            "no regression test carries R-%02d" % rid)


# ── the i18n parity and the count pairs the Part states ──────────────────


def test_the_catalogue_and_the_count_pairs_are_what_the_part_quotes():
    part = _part()
    i18n = (ROOT / "gui/frontend/i18n.js").read_text(encoding="utf-8")
    for pair in ('"vitals.label.round": "round"',
                 '"vitals.label.recorded_run_s.one": "recorded run"',
                 '"vitals.label.recorded_run_s.many": "recorded runs"',
                 '"status.configured_one": "configuré"',
                 '"status.configured_many": "configurés"'):
        assert pair in i18n, "the catalogue lacks %s" % pair
    assert '"status.configured_one": "configured"' in i18n
    assert '"status.configured_many": "configured"' in i18n
    assert "470" in part, "the Part does not state the catalogue key count"
    assert "470" in (ROOT / "docs/i18n_sync.md").read_text(encoding="utf-8"), (
        "the i18n document still carries the pre-wave key count")


# ── the external audit triage outcome ────────────────────────────────────


def test_the_ux_audit_triage_outcome_is_recorded_not_implemented():
    part = _part()
    assert TRIAGE.is_file(), "the triage document the Part names is missing"
    triage = TRIAGE.read_text(encoding="utf-8")
    assert "39" in triage and "BLOCKER" in triage
    for gap in ("GAP-CITE-01", "GAP-STEER-01", "GAP-STEER-02", "GAP-UI-01"):
        assert gap in triage, "the triage omits %s" % gap
        assert gap in part, "the Part does not name the closed gap %s" % gap
    assert "The 17 still-open items" in triage
    assert "Not run" in triage, "the triage must say the suites were not run"
    # The Part records the buckets and the closed/open split, not a claim to have
    # implemented any of them.
    for number in ("| 4 | 4 | 0 | 0 | 0 |", "| 21 | 5 | 3 | 9 | 4 |",
                   "| 14 | 1 | 2 | 8 | 3 |"):
        assert number in part, "the Part omits the bucket row %r" % number
    assert "PART 373" in part
    assert "not implemented" in part.lower()


def test_the_archived_audit_pdf_is_the_input_the_triage_names():
    assert AUDIT_PDF.is_file(), "the archived audit PDF is missing"
    digest = hashlib.sha256(AUDIT_PDF.read_bytes()).hexdigest()
    assert digest.startswith("4c5145ae024cb6c1"), digest
    assert "4c5145ae024cb6c1" in _part()


# ── supersession is named, and only what is named ────────────────────────


def test_the_part_supersedes_only_the_statements_it_names():
    part = _part()
    assert "supersedes only these prior statements" in part, (
        "the Part does not scope its supersession")
    # The three named supersessions, each with its anchor.
    assert "INV-5687" in part and "CHK-1120" in part, (
        "the PART 337 browser-path supersession is not named")
    assert "§375.4.2" in part and "470" in part, (
        "the PART 375 catalogue supersession is not named")
    assert "§375.9 L4" in part, (
        "the PART 375 accessibility-coverage supersession is not named")
    # It must not claim to have changed the runner, the route table or a mode.
    assert "No runner, route table, panel mount, mode predicate" in part
    # The pre-wave figures are quoted as superseded, never as current.
    assert "455" in part
    for current in ("470 keys", "470-key"):
        assert current in part


# ── hygiene: placeholders, retired spellings, one terminal section ───────


RETIRED = (
    "no_ac", "partial_ac", "full_ac", "main_sidekick_ac", "sidekick_ac",
    "llm_verifier_ac", "reviewer_ac", "batch_ac", "rsi_ac", "system_ac",
    "main_sidekick", "llm_verifier",
)


def test_the_part_has_no_placeholders():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part, "placeholder token %s in PART 376" % token
    assert "..." not in part, "an ellipsis placeholder remains in PART 376"
    assert "INV\u2011" not in part and "CHK\u2011" not in part, (
        "a U+2011 non-breaking hyphen appears in an identifier")


def test_the_part_writes_no_retired_legacy_spelling():
    part = _part()
    hits = []
    for token in RETIRED:
        for match in re.finditer(re.escape(token) + r"(?![a-z])", part):
            hits.append((token, part[max(0, match.start() - 40):match.start() + 40]))
    assert hits == [], "PART 376 writes a retired legacy spelling: %s" % hits[:4]


def test_the_part_is_one_appended_terminal_section():
    text = _text()
    assert text.count(MARKER) == 1
    assert text.count(HEADING) == 1
    part = _part()
    assert part.count("\n**End of PART 376.**\n") == 1
    after_heading = part[len(HEADING):]
    assert not re.search(r"^# PART \d+", after_heading, re.M), (
        "a later Part heading follows PART 376")


def test_the_prior_gate_is_repointed_not_deleted():
    """INV-5625: the PART 375 gate derives its terminal constants, it does not
    pin them to 375 any more. A deleted gate or a pinned literal would fail."""
    source = (ROOT / "tests/test_part375_spec.py").read_text(encoding="utf-8")
    assert "def _terminal_part()" in source, (
        "the PART 375 gate does not derive the terminal Part")
    assert '"PART 375 TERMINAL" in first' not in source, (
        "the PART 375 gate still pins its superseded banner")
    assert "INV-6175..6183 (9)" in source, (
        "the PART 375 content assertions were removed instead of repointed")
