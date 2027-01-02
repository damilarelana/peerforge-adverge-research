"""PART 374 — the specification gate for the swarm-sequential Part.

PART 374 appends the `swarm_sequential` build record to the live specification and
lifts the terminal banner. This suite is the Part's own structural gate: it fails
when PART 374 is absent, when the archive copy is not the same build record, when
the 19 invariants do not reach `INV-6174`, when the Part mints a `CHK`, when a
mode-enumeration anchor or its replacement text is missing, when the `SEQ-1..19`
map or the `T-SEQ` map is absent, or when the Part writes a retired legacy id into
a file the five-repo census scans.

Two kinds of assertion sit on moving constants and are therefore derived from the
bytes rather than pinned to a literal (INV-5625: a gate that tests a superseded
constant is repointed at the current artifact, not deleted). The *terminal Part*
is whichever `# PART` heading is highest and has a matching END-SPEC marker; the
*tail cursor* is the next-free triple named by that terminal Part's own banner.
Appending PART 375 moves both without editing a single PART 374 content
assertion, because `_part()` scopes the slice to PART 374's own section.

The assertions read the shipped document; none of them is pinned to a line
number, because the file grows by appending Parts and a line-number assertion
would fail on the next append without a defect existing.

Run: python3 -m pytest -q tests/test_part374_spec.py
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

MARKER = "\n# END-SPEC ADDENDUM — PART 374\n"
HEADING = "# PART 374 — SWARM SEQUENTIAL"


@functools.lru_cache(maxsize=1)
def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


@functools.lru_cache(maxsize=1)
def _terminal_part() -> int:
    """The document's current terminal Part, read from the bytes.

    The banner, the end marker and the tail cursor all move with the highest
    Part, so they are derived instead of pinned. A document whose highest
    heading and highest marker disagree is itself the defect.
    """
    text = _text()
    headings = [int(n) for n in re.findall(r"^# PART (\d+)", text, re.M)]
    markers = [int(n) for n in re.findall(r"^# END-SPEC ADDENDUM — PART (\d+)", text, re.M)]
    assert headings, "no # PART heading in the document"
    assert markers, "no END-SPEC ADDENDUM marker in the document"
    assert max(headings) == max(markers), (
        "the highest PART heading (%d) and the highest END-SPEC marker (%d) disagree"
        % (max(headings), max(markers)))
    return max(headings)


@functools.lru_cache(maxsize=1)
def _part() -> str:
    """The PART 374 section only, from its marker to the next Part's marker.

    The file grows by appending Parts, so the slice stops at the next
    `# END-SPEC ADDENDUM — PART <n>` marker. Every content assertion in this
    file is then about PART 374's bytes, not about whatever a later Part says.
    """
    text = _text()
    assert MARKER in text, "the END-SPEC ADDENDUM marker for PART 374 is absent"
    part = text.split(MARKER, 1)[1].lstrip("\n")
    assert part.startswith(HEADING), "the PART 374 heading does not follow its marker"
    next_marker = re.split(r"\n# END-SPEC ADDENDUM — PART \d+\n", part)
    if len(next_marker) > 1:
        part = next_marker[0] + "\n"
    return part


# ── the terminal Part and its banner ──────────────────────────────────────


def test_the_terminal_part_is_the_highest_heading():
    text = _text()
    terminal = _terminal_part()
    assert terminal >= 374, "no Part at or above 374 is present: %d" % terminal
    # PART 374 is present exactly once, before the terminal section.
    assert text.count(HEADING) == 1, "PART 374's heading is not unique"
    assert text.index(HEADING) > text.rindex("**End of PART 373.**"), (
        "PART 374 does not follow PART 373")
    if terminal != 374:
        # PART 379 repointed this lookup from the first substring "# PART <n>"
        # to the marker-anchored heading: the carried complete copy of
        # `adverge/retrieval/cli.py` now contains an indented "# PART 379:"
        # comment, and a substring find matched that comment before the real
        # heading. The property asserted is unchanged.
        marker = re.search(r"^# END-SPEC ADDENDUM — PART %d$" % terminal,
                           text, re.M)
        assert marker, "the terminal Part %d has no END-SPEC marker" % terminal
        assert text.index(HEADING) < marker.start(), (
            "PART 374 does not precede the terminal Part %d" % terminal)


def test_the_first_line_names_the_terminal_part():
    first = _text().splitlines()[0]
    terminal = _terminal_part()
    assert "PART %d TERMINAL" % terminal in first, first
    assert first.startswith("# PEERFORGE ADVERGE v9.10"), first


def test_the_tail_declares_the_next_free_triple():
    """The tail cursor is read from the terminal Part's own banner.

    Pinning the triple here would redden this gate on every later append for the
    only reason the append happens. The property is agreement: the terminal
    Part's banner states the next-free triple, and the document's last line
    states the same triple — so the two move together or neither does.
    """
    text = _text()
    # The document now ends with the terminal cursor block, whose last line is
    # its END marker; the next-free statement is the block's own line.
    tail = [line for line in text.splitlines()
            if line.startswith("**Next free:**")][-1]
    terminal = _terminal_part()
    banner = re.search(
        r"^> \*\*Next free after PART %d:\*\* PART (\d+); INV-(\d+); CHK-(\d+)\.$" % terminal,
        text, re.M)
    assert banner, (
        "the terminal Part %d has no 'Next free after PART' banner" % terminal)
    part_number, invariant, check = banner.group(1), banner.group(2), banner.group(3)
    assert int(part_number) == terminal + 1, banner.group(0)
    expected = "**Next free:** PART %s · INV-%s · CHK-%s." % (
        part_number, invariant, check)
    assert tail == expected, tail
    for token in ("PART %s" % part_number, "INV-%s" % invariant,
                  "CHK-%s" % check):
        assert token in tail


def test_the_archive_copy_is_the_same_build_record():
    assert LIVE.is_file() and ARCHIVE.is_file()
    assert LIVE.read_bytes() == ARCHIVE.read_bytes(), (
        "the archive copy of the specification is not byte-identical to the live one; "
        "re-copy it after the resync")


# ── identifiers: 19 invariants, no minted CHK ─────────────────────────────


def test_every_invariant_6156_to_6174_is_present_and_mapped_to_a_seq():
    part = _part()
    rows = dict((int(inv), int(seq))
                for inv, seq in re.findall(r"\| INV-(61\d\d) \| SEQ-(\d+) \|", part))
    assert sorted(rows) == list(range(6156, 6175)), sorted(rows)
    for n in range(6156, 6175):
        assert rows[n] == n - 6155, "INV-%d is not mapped to SEQ-%d" % (n, n - 6155)
    # Each id appears in the document at all (the banner range is not enough).
    text = _text()
    missing = [n for n in range(6156, 6175) if "INV-%d" % n not in text]
    assert missing == [], missing


def test_no_chk_is_minted_and_the_cursor_is_carried():
    part = _part()
    banner = next(line for line in part.splitlines() if "Identifier allocation:" in line)
    assert "INV-6156..6174 (19)" in banner, banner
    assert "mints no CHK" in banner, banner
    # No table row may define a CHK id at or above the free cursor.
    minted = [int(n) for n in re.findall(r"\|\s*CHK-(\d+)\s*\|", part)]
    assert minted, "the audit should quote at least the amended CHK-834 row"
    assert set(minted) <= {834}, "PART 374 begins minting checks: %s" % sorted(minted)
    assert "CHK-1615..1642" in banner, "the carried PART 373 range is not stated"


# ── the mode-enumeration audit and its exact replacement text ─────────────


ANCHORS = ("MODE-1", "UI-6", "GUI-1", "T-GUI-01", "T-MSK-01", "T-MSK-02",
           "§147.11.1", "CORE_MODES", "CHK-834", "§41.1")


def test_the_full_mode_enumeration_audit_is_present():
    part = _part()
    missing = [anchor for anchor in ANCHORS if anchor not in part]
    assert missing == [], "PART 374 does not audit: %s" % missing
    assert "Exact replacement" in part
    assert part.count("Exact replacement") >= 8, (
        "a replacement text is missing: only %d replacements are stated"
        % part.count("Exact replacement"))
    # The three facts the audit exists to state.
    assert "PORTED" in part and "MODE_NOT_PORTED" in part
    assert "swarm_sequential is a chain mode" in part or "chain mode over runs" in part
    assert "no six-mode" in part or "No six-mode" in part


def test_the_corrected_t_msk_rows_are_role_tests_not_mode_counts():
    part = _part()
    assert "T-MSK-01" in part and "T-MSK-02" in part
    assert "Main/Sidekick role" in part, (
        "the Part must state that T-MSK-01/02 are role-split tests")
    assert "no six-mode assertion" in part.lower() or "No six-mode assertion" in part, (
        "the Part must refuse to invent a six-mode T-MSK assertion")


# ── the SEQ map and the T-SEQ test map ────────────────────────────────────


def test_the_seq_1_to_19_map_is_present():
    part = _part()
    seqs = sorted(set(int(n) for n in re.findall(r"\| INV-61\d\d \| SEQ-(\d+) \|", part)))
    assert seqs == list(range(1, 20)), seqs


def test_the_t_seq_test_map_is_present():
    part = _part()
    mentioned = sorted(set(int(n) for n in re.findall(r"T-SEQ-(\d+)", part)))
    assert mentioned == list(range(1, 60)), (
        "the T-SEQ map does not account for every plan id: missing %s"
        % [n for n in range(1, 60) if n not in mentioned])
    shipped = (
        "tests/test_swarm_sequential_chain.py",
        "tests/test_sequential_git.py",
        "tests/test_sequential_records.py",
        "tests/test_sequential_transport.py",
        "tests/test_sequential_apply.py",
        "tests/test_sequential_entry.py",
        "tests/test_sequential_mode_contract.py",
        "tests/test_part374_sequence_strip.py",
    )
    for rel in shipped:
        assert rel in part, "the test map omits %s" % rel
        assert (ROOT / rel).is_file(), "the test map names a file the tree does not have: %s" % rel
    # The plan ids the suite does not ship are named as gaps, not claimed.
    assert "Plan ids not shipped" in part or "not shipped in this repository" in part
    assert "T-SEQ-48" in part, "the coding-only id is not classified"


# ── the closed vocabularies ───────────────────────────────────────────────


ERROR_CODES = (
    "E_SEQ_EMPTY", "E_SEQ_USE_SOLO", "E_SEQ_POOL_TOO_SMALL", "E_SEQ_TOO_LONG",
    "E_SEQ_POOL_EXHAUSTED", "E_SEQ_DUPLICATE_HARNESS", "E_SEQ_UNKNOWN_AGENT",
    "E_SEQ_INACTIVE_HARNESS", "E_SEQ_BAD_CONFIG", "E_SEQ_EXPECTATIONS_CHANGED",
    "E_SEQ_BASELINE_ADAPTER", "E_SEQ_MIXED_BACKEND", "E_SEQ_UNHEALTHY",
    "E_SEQ_DIRTY_TREE", "E_SEQ_BRANCH_EXISTS", "E_SEQ_INVALID_TASK_ID",
    "E_SEQ_WORKTREE_FAILED", "E_SEQ_VERIFY_UNAVAILABLE", "E_SEQ_COMMIT_FAILED",
    "E_SEQ_GIT_VIOLATION", "E_SEQ_OPERATOR_MOVED", "E_SEQ_STALE_RUN",
    "E_SEQ_NOTHING_TO_APPLY", "E_SEQ_APPLY_HEAD_MOVED",
)

STATUSES = ("completed", "no_lift", "no_improvement", "skipped",
            "aborted", "failed", "interrupted")

STOP_REASONS = ("stop_rule", "regression_abort", "commit_failed", "git_violation",
                "operator_moved", "chain_timeout", "worktree_failed", "budget",
                "step_budget", "cancelled", "health_skipped", "stale",
                "contract_invalid")


def test_the_error_code_vocabulary_is_complete():
    part = _part()
    values = set(re.findall(r"E_SEQ_[A-Z_]+", part))
    values.discard("E_SEQ_")  # the generic wildcard is not a code
    missing = [code for code in ERROR_CODES if code not in values]
    assert missing == [], "PART 374 omits %s" % missing
    assert values == set(ERROR_CODES), sorted(values - set(ERROR_CODES))


def test_the_status_and_stop_reason_enums_are_complete():
    part = _part()
    for status in STATUSES:
        assert "`%s`" % status in part, "status %s is not named" % status
    for reason in STOP_REASONS:
        assert reason in part, "stop reason %s is not named" % reason


# ── the security, contract and record scope ───────────────────────────────


def test_the_honest_scope_statements_are_present():
    part = _part()
    required = (
        "commit boundary, not a filesystem or network sandbox",
        "network",
        "sequential_handoff.md",
        "8 KiB",
        "20 ids",
        "test_tamper",
        "apply.json",
        "seq.json",
        "handoff.json",
        "result.json",
        "stale.json",
        "run_pipeline",
        "_spawn",
        "runs/status",
    )
    missing = [item for item in required if item not in part]
    assert missing == [], "PART 374 does not state: %s" % missing
    assert "not implemented" in part.lower() or "not supplied" in part.lower()


def test_the_file_table_names_the_shipped_files():
    part = _part()
    files = (
        "adverge/runner/chain.py",
        "adverge/runner/chain_lock.py",
        "adverge/runner/handoff.py",
        "adverge/modes/swarm_sequential.py",
        "adverge/contracts/sequential_handoff.md",
        "adverge/pipeline/apply.py",
        "adverge/retrieval/request.py",
        "adverge/retrieval/cli.py",
        "adverge/retrieval/pipeline_hook.py",
        "gui/backend/ask_routes.py",
        "gui/backend/runs_routes.py",
        "gui/backend/research_routes.py",
        "gui/frontend/ask-composer.js",
        "adverge/modes/registry.py",
        "adverge/modes/aliases.py",
    )
    for rel in files:
        assert rel in part, "the file table omits %s" % rel
        assert (ROOT / rel).is_file(), "the file table names a file the tree does not have: %s" % rel


# ── hygiene: the live-spec census and the placeholder ban ─────────────────


RETIRED = (
    "no_ac", "partial_ac", "full_ac", "main_sidekick_ac", "sidekick_ac",
    "llm_verifier_ac", "reviewer_ac", "batch_ac", "rsi_ac", "system_ac",
    "main_sidekick", "llm_verifier",
)


def test_the_part_writes_no_retired_legacy_id():
    part = _part()
    hits = []
    for token in RETIRED:
        for match in re.finditer(re.escape(token) + r"(?![a-z])", part):
            hits.append((token, part[max(0, match.start() - 40):match.start() + 40]))
    assert hits == [], "PART 374 writes a retired legacy id: %s" % hits[:4]


def test_the_part_adds_no_retired_id_to_the_live_spec():
    """The appended Part must not grow the document's legacy-id census.

    The live file carries a documented historical residue in Parts far below this
    one (the five-repo gate's census masks it because the phase-runner names it
    subtracts outnumber it). This test asserts the property the Part owns: the
    bytes after the PART 374 marker contain no retired id at all, and the count
    in the document is exactly the count before the marker.
    """
    text = _text()
    marker_at = text.index(MARKER)
    before, part = text[:marker_at], _part()

    def count(haystack: str) -> int:
        return sum(len(re.findall(re.escape(token) + r"(?![a-z])", haystack))
                   for token in RETIRED)

    assert count(part) == 0, "PART 374 writes a retired legacy id"
    assert count(text) == count(before), (
        "the appended Part changed the live-spec census: %d -> %d"
        % (count(before), count(text)))


def test_the_part_has_no_placeholders():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part, "placeholder token %s in PART 374" % token
    assert "..." not in part, "an ellipsis placeholder remains in PART 374"
    assert "INV\u2011" not in part and "CHK\u2011" not in part, (
        "a U+2011 non-breaking hyphen appears in an identifier")


# ── the Part is the appended terminal section, not a second copy ──────────


def test_the_part_is_one_appended_section():
    text = _text()
    assert text.count("\n# END-SPEC ADDENDUM — PART 374\n") == 1
    assert text.count(HEADING) == 1
    part = _part()
    assert part.count("\n**End of PART 374.**\n") == 1
    after_heading = part[len(HEADING):]
    assert not re.search(r"^# PART \d+", after_heading, re.M), (
        "a later Part heading follows PART 374")
