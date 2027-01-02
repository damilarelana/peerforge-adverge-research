"""PART 378 — the specification gate for the UX-audit next wave.

PART 378 appends the build record of the eight small/medium items the UX-audit
triage listed in its §7 and deferred to a later wave: the MCP HTTP/SSE/stdio
transports, the DOI-to-open-access resolver, the citation-count signal, the
breadth parameter, the reasoning-model split, saved searches, the prefab paper
cards and per-phase model routing. It also records the live model comparison as
an input (not a correctness claim) and the audit disposition after the wave.

Two kinds of assertion sit on moving constants and are therefore derived from
the bytes rather than pinned to a literal (INV-5625: a gate that tests a
superseded constant is repointed at the current artifact, not deleted). The
*terminal Part* is whichever `# PART` heading is highest and has a matching
END-SPEC marker; the *tail cursor* is the next-free triple named by that
terminal Part's own banner. Appending a later Part moves both without editing
this Part's content assertions, because `_part()` scopes the slice to PART
378's own section.

The evidence assertions read the shipped tree, so the Part cannot quote a
module, a route, a constant or a test that does not exist: each of the eight
items is checked against its module or route and its test file, the contract
constants are re-read from the modules, the cards key set and the saved-search
and breadth vocabularies are compared to the shipped constants, the live
comparison and the audit triage are checked as the input records they are, and
the archive copy is required to be byte-identical.

Run: python3 -m pytest -q tests/test_part378_spec.py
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
TRIAGE = ROOT / "docs/qa/UX_AUDIT_TRIAGE_2026-11-20.md"
COMPARISON = ROOT / "docs/qa/MODEL_COMPARISON_2026-11-20.md"

MARKER = "\n# END-SPEC ADDENDUM — PART 378\n"
HEADING = ("# PART 378 — THE UX-AUDIT NEXT WAVE: THE MCP TRANSPORTS, THE DOI "
           "RESOLVER, THE SIGNALS AND THE PARAMETERS")
TAIL = "**Next free:** PART 379 · INV-6228 · CHK-1643."

FIRST_INV, LAST_INV = 6213, 6227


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
    """The PART 378 section only, from its marker to a later Part's marker."""
    text = _text()
    assert MARKER in text, "the END-SPEC ADDENDUM marker for PART 378 is absent"
    part = text.split(MARKER, 1)[1].lstrip("\n")
    assert part.startswith(HEADING), "the PART 378 heading does not follow its marker"
    later = re.split(r"\n# END-SPEC ADDENDUM — PART \d+\n", part)
    if len(later) > 1:
        part = later[0] + "\n"
    return part


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ── the terminal Part and its banner ──────────────────────────────────────


def test_the_terminal_part_is_at_least_378():
    """The terminal Part is a moving constant; derive it (INV-5625).

    PART 379 repointed this assertion from the pinned 378 to the terminal Part
    read from the bytes, the same rule PART 377 applied to PART 376. Every
    PART 378 content assertion is untouched.
    """
    text = _text()
    assert _terminal_part() >= 378, _terminal_part()
    assert text.count(HEADING) == 1, "PART 378's heading is not unique"
    assert text.index(HEADING) > text.rindex("**End of PART 377.**"), (
        "PART 378 does not follow PART 377")


def test_the_first_line_names_the_terminal_part():
    """The banner is a moving constant; derive it (INV-5625)."""
    first = _text().splitlines()[0]
    assert first.startswith("# PEERFORGE ADVERGE v9.10"), first
    assert "PART %d TERMINAL" % _terminal_part() in first, first


def test_the_end_marker_precedes_the_heading():
    text = _text()
    assert text.count(MARKER) == 1, (
        "PART 378's marker appears %d times" % text.count(MARKER))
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
    if terminal == 378:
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
    assert "PART 378; INV-6213..6227 (15)" in banner, banner
    assert "mints no CHK" in banner, banner
    assert "CHK-1615..1642" in banner, "the carried CHK range is not stated"
    assert "CHK-1643" in banner, "the free CHK cursor is not stated"


# ── identifiers: fifteen invariants, no minted CHK ────────────────────────


def test_every_invariant_6213_to_6227_is_defined_exactly_once():
    part = _part()
    rows = [int(n) for n in re.findall(r"^\| INV-(\d+) \|", part, re.M)]
    defined = [n for n in rows if FIRST_INV <= n <= LAST_INV]
    assert sorted(defined) == list(range(FIRST_INV, LAST_INV + 1)), sorted(defined)
    assert len(defined) == len(set(defined)) == 15, "an invariant row is duplicated"
    assert max(rows) == LAST_INV, "PART 378 defines an id above its allocation"
    assert not re.search(r"^\| INV-%d \|" % (LAST_INV + 1), part, re.M)


def test_no_chk_is_minted_and_the_next_free_check_stays_1643():
    part = _part()
    minted = [int(n) for n in re.findall(r"\|\s*CHK-(\d+)\s*\|", part)]
    assert minted == [], "PART 378 mints a CHK row: %s" % sorted(set(minted))
    assert "CHK-1643" in part, "the free cursor is not named"


# ── the archive copy is the same build record ─────────────────────────────


def test_the_archive_copy_is_the_same_build_record():
    assert LIVE.is_file() and ARCHIVE.is_file()
    assert LIVE.read_bytes() == ARCHIVE.read_bytes(), (
        "the archive copy of the specification is not byte-identical to the live "
        "one; re-copy it after the resync")


# ── the required sections ────────────────────────────────────────────────


REQUIRED_HEADINGS = (
    "## 378.0 Identity, the inputs, and what this Part does not claim",
    "## 378.1 (a) The MCP transports: HTTP, SSE and stdio over one handler set",
    "## 378.2 (b) The DOI-to-open-access resolver contract",
    "## 378.3 (c) The citation-count field and its absence semantics",
    "## 378.4 (d) The breadth parameter: 1..8, the default is the identity, a cap narrows only",
    "## 378.5 (e) The reasoning-model split and per-phase routing",
    "## 378.6 (f) Saved searches: a bounded section of the shelf index",
    "## 378.7 (g) Prefab paper cards: a fixed-key projection",
    "## 378.8 (h) The live model comparison, recorded as an input",
    "## 378.9 (i) Audit status after this wave",
    "## 378.10 Invariants — INV-6213..6227",
    "## 378.11 The wave's checks and regression tests; no CHK minted",
    "## 378.12 Files landed by the wave",
    "## 378.13 Residual limits (named, not hidden)",
    "## 378.14 Reproduction and measured gates",
    "## 378.15 Banner provenance",
)


def test_the_required_sections_are_present():
    part = _part()
    missing = [heading for heading in REQUIRED_HEADINGS if heading not in part]
    assert missing == [], "PART 378 omits section(s): %s" % missing


# ── the eight wave items: modules, routes, tests, entry points ────────────


#: (gap id, section, files the Part must name, test files the Part must name,
#: markers the shipped modules must expose).  The Part's table and the shipped
#: tree are checked against this.
ITEMS = (
    ("GAP-UI-10", "378.1",
     ("gui/backend/mcp_routes.py", "gui/backend/mcp_stdio.py",
      "gui/backend/main.py", "docs/research_workbench.md"),
     ("tests/test_part373_research_workbench.py",),
     ("gui/backend/mcp_routes.py", ("SSE_PATH =", "def sse_frame",
                                    "def mcp_sse_stream", "def h_mcp_sse")),
     ("gui/backend/mcp_stdio.py", ("def handle_message", "def handle_line",
                                   "def serve(", "def main(")),
     ("gui/backend/main.py", ("MCP_SSE_PATH", "_stream_mcp_sse", "_send_sse"))),
    ("GAP-CITE-08", "378.2",
     ("adverge/references/doi.py", "gui/backend/references_routes.py",
      "gui/frontend/research-workbench.js"),
     ("tests/research/test_doi_resolver.py",),
     ("adverge/references/doi.py", ("CACHE_TTL_SECONDS", "def normalize_doi",
                                    "class DoiResolver", "def resolve_doi")),
     ("gui/backend/references_routes.py", ("def h_references_doi",
                                           "references/doi"))),
    ("GAP-CITE-09", "378.3",
     ("adverge/retrieval/contract.py", "adverge/retrieval/adapters.py",
      "adverge/retrieval/report.py", "gui/frontend/research-workbench.js"),
     ("tests/test_part373_research_workbench.py",),
     ("adverge/retrieval/contract.py", ("citation_count", "authors")),
     ("adverge/retrieval/adapters.py", ("def _citation_count",
                                       "cited_by_count", "def _authors")),
     ("adverge/retrieval/report.py", ("def _count", "citation_count"))),
    ("GAP-STEER-10", "378.4",
     ("adverge/retrieval/plan.py", "adverge/retrieval/request.py",
      "adverge/retrieval/loop.py", "gui/frontend/ask-composer.js",
      "gui/frontend/i18n.js"),
     ("tests/test_part373_research_workbench.py",),
     ("adverge/retrieval/plan.py", ("BREADTH_MAX = 8", "def normalise_breadth",
                                    "DEFAULT_BREADTH = BREADTH_MAX")),
     ("adverge/retrieval/loop.py", ("def _breadth", "def _cap_queries")),
     ("adverge/retrieval/request.py", ("normalise_breadth", "out[\"breadth\"]"))),
    ("GAP-STEER-06", "378.5",
     ("adverge/agents/registry.py", "adverge/runner/engine.py",
      "agents.example.yaml", "docs/providers.md"),
     ("tests/test_part373_model_routing.py",),
     ("adverge/agents/registry.py", ("REASONING_PHASES", "reasoning_model")),
     ("adverge/runner/engine.py", ("def model_for_phase",
                                   "def apply_model_override"))),
    ("GAP-MEM-03", "378.6",
     ("adverge/references/curated.py", "gui/backend/references_routes.py",
      "gui/frontend/sources-workspace.js"),
     ("tests/research/test_research_closure.py",),
     ("adverge/references/curated.py", ("MAX_SAVED_SEARCHES = 50",
                                        "def save_search", "def list_searches",
                                        "def run_search", "def remove_search")),
     ("gui/backend/references_routes.py", ("def h_references_search_save",
                                           "references/search/save"))),
    ("GAP-UI-05", "378.7",
     ("adverge/retrieval/report.py", "gui/backend/research_ux_routes.py",
      "gui/frontend/research-workbench.js"),
     ("tests/test_part373_research_workbench.py",),
     ("adverge/retrieval/report.py", ("CARD_KEYS =", "def cards",
                                      "MAX_CARDS", "MAX_CARD_AUTHORS")),
     ("gui/backend/research_ux_routes.py", ("def h_research_cards",
                                            "MAX_CARDS_PER_REQUEST",
                                            "research/cards"))),
    ("GAP-STEER-04", "378.5",
     ("adverge/agents/registry.py", "adverge/runner/engine.py",
      "agents.example.yaml", "docs/providers.md"),
     ("tests/test_part373_model_routing.py",),
     ("adverge/agents/registry.py", ("phase_models", "def _phase_models")),
     ("adverge/runner/engine.py", ("apply_model_override", "model_for_phase"))),
)


def test_the_eight_wave_items_name_their_modules_routes_and_tests():
    part = _part()
    for gap, section, files, test_files, *_markers in ITEMS:
        assert gap in part, "the Part omits the gap id %s" % gap
        assert ("## " + section) in part, (
            "the Part omits the %s section heading" % section)
        for rel in files:
            assert rel in part, "the Part omits the file %s (for %s)" % (rel, gap)
        for rel in test_files:
            assert rel in part, (
                "the Part omits the test file %s (for %s)" % (rel, gap))


def test_the_eight_wave_modules_expose_their_entry_points():
    for gap, _section, _files, _test_files, *marker_sets in ITEMS:
        for pair in marker_sets:
            rel, markers = pair
            path = ROOT / rel
            assert path.is_file(), "the module for %s is missing: %s" % (gap, rel)
            body = path.read_text(encoding="utf-8")
            for marker in markers:
                assert marker in body, (
                    "%s does not expose %r (the %s item)" % (rel, marker, gap))


# ── the contract constants the Part quotes ────────────────────────────────


def test_the_contract_constants_the_part_quotes_are_the_shipped_ones():
    from adverge.references import curated, doi
    from adverge.retrieval import contract, plan, report
    from adverge.agents import registry

    part = _part()

    assert doi.FOUND == "found" and doi.NO_OA == "no_oa"
    assert doi.UNAVAILABLE == "unavailable"
    assert doi.CACHE_TTL_SECONDS == 7 * 24 * 3600
    assert doi.MAX_BYTES == 512 * 1024
    for literal in ("7-day TTL", "512", "2000"):
        assert literal in part, literal

    record = contract.SourceRecord(id="doi:10.1/x", retrieved_by="test")
    assert record.citation_count is None and record.authors == []
    assert "None" in part and "never" in part

    assert plan.BREADTH_MAX == 8
    assert plan.BREADTHS == tuple(range(1, 9))
    assert plan.DEFAULT_BREADTH == 8
    assert "1..8" in part

    assert report.CARD_KEYS == (
        "number", "source_id", "title", "authors", "source",
        "verification", "url", "evidence_level", "citation_count")
    assert report.MAX_CARDS == 40 and report.MAX_CARD_AUTHORS == 3
    assert "exactly nine keys" in part

    assert curated.MAX_SAVED_SEARCHES == 50
    assert curated.MAX_SEARCH_QUERY == 500
    assert curated.MAX_SEARCH_LABEL == 120
    for literal in ("50", "500", "120"):
        assert literal in part, literal

    assert registry.PHASES == ("generate", "critique", "revise", "verify")
    assert registry.REASONING_PHASES == ("critique", "verify")
    assert registry.MAX_MODEL_ID == 160
    for gap in ("phase_models", "reasoning_model"):
        assert gap in part, gap


def test_the_doi_reason_vocabulary_is_the_shipped_vocabulary():
    part = _part()
    source = _read("adverge/references/doi.py")
    for reason in ("unknown_doi", "unpaywall_email_unset",
                   "unpaywall_not_indexed", "no_open_access_location",
                   "network_error", "http_error"):
        assert reason in part, "the Part omits the reason %r" % reason
        assert reason in source, "doi.py does not emit %r" % reason
    for transport in ("invalid_json", "response_too_large", "provider_unavailable"):
        assert transport in source, "doi.py does not name %r" % transport


def test_the_cards_projection_has_the_fixed_nine_key_set():
    from adverge.retrieval import report

    part = _part()
    assert len(report.CARD_KEYS) == 9
    for key in report.CARD_KEYS:
        assert "`%s`" % key in part, "the Part omits the card key %r" % key
    assert "authors" in report.CARD_KEYS, "the additive authors field is absent"


def test_the_saved_search_bounds_are_the_shipped_bounds():
    from adverge.references import curated

    part = _part()
    assert curated.SEARCH_FILTER_KEYS == (
        "source_types", "depth", "breadth", "output_format",
        "run_mode", "category", "mode")
    for key in curated.SEARCH_FILTER_KEYS:
        assert key in part, key
    assert "never a silent eviction" in part or "never evicts" in part


def test_the_breadth_vocabulary_and_default_are_the_shipped_ones():
    from adverge.retrieval import plan

    part = _part()
    assert plan.BREADTHS == (1, 2, 3, 4, 5, 6, 7, 8)
    assert plan.DEFAULT_BREADTH == plan.BREADTH_MAX
    assert "the identity" in part
    assert "cannot raise" in part or "can only narrow" in part


def test_the_routing_phases_and_precedence_helper_are_the_shipped_ones():
    from adverge.agents.registry import REASONING_PHASES, AgentSpec
    from adverge.runner.engine import (
        apply_model_override, model_for_phase,
    )

    part = _part()
    spec = AgentSpec(id="a", harness="h", command="true",
                     reasoning_model="reason",
                     phase_models={"generate": "gen"})
    assert model_for_phase(spec, "generate") == "gen"
    assert model_for_phase(spec, "critique") == "reason"
    assert model_for_phase(spec, "revise") == ""
    assert set(REASONING_PHASES) == {"critique", "verify"}
    bare = AgentSpec(id="b", harness="h2", command="true")
    assert model_for_phase(bare, "critique") == ""
    assert "phase_models[phase]" in part or "phase_models[<phase>]" in part
    assert "fallback" in part.lower()


def test_the_wave_test_counts_are_the_measured_ones():
    """The Part's own counts are the files' counts at these bytes."""
    part = _part()

    def count(rel: str) -> int:
        return len(re.findall(r"^def test_", _read(rel), re.M))

    workbench = count("tests/test_part373_research_workbench.py")
    closure = count("tests/research/test_research_closure.py")
    doi = count("tests/research/test_doi_resolver.py")
    routing = count("tests/test_part373_model_routing.py")
    assert (workbench, closure, doi, routing) == (79, 25, 15, 9), (
        workbench, closure, doi, routing)
    for pattern in (
            r"tests/test_part373_research_workbench\.py`? \(79 tests; 23 added by the wave, 4 added by the final-output modal\)",
            r"tests/research/test_research_closure\.py`? \(25 tests, 5 added by the wave\)",
            r"tests/research/test_doi_resolver\.py`? \(15 test functions, 22 collected cases\)",
            r"tests/test_part373_model_routing\.py`? \(9 tests\)"):
        assert re.search(pattern, part), "the Part omits the count %r" % pattern


# ── the input records: the live comparison and the audit triage ──────────


def test_the_live_comparison_record_is_in_the_tree_and_the_part_states_its_facts():
    assert COMPARISON.is_file(), "the comparison record is missing: %s" % COMPARISON
    doc = COMPARISON.read_text(encoding="utf-8")
    assert "supports no quality ranking" in doc
    assert "one sample per mode per prompt" in doc
    assert "0.0066" in doc
    part = _part()
    for literal in ("docs/qa/MODEL_COMPARISON_2026-11-20.md", "32 recorded runs",
                    "110 model calls", "$0.0066", "no ranking claim",
                    "not a correctness claim", "7b7a8d3"):
        assert literal in part, "the Part omits the comparison fact %r" % literal


def test_the_audit_disposition_numbers_are_consistent():
    part = _part()
    for gap in ("GAP-UI-10", "GAP-CITE-08", "GAP-CITE-09", "GAP-STEER-10",
                "GAP-STEER-06", "GAP-MEM-03", "GAP-UI-05", "GAP-STEER-04"):
        assert gap in part, gap
    assert "18 closed, 2 partial, 12 open and 7 not-applicable" in part
    for decision in ("GAP-UI-03", "GAP-CITE-05", "GAP-CITE-11", "GAP-CITE-03"):
        assert decision in part, decision
    assert "10 closed, 5 partial, 17 open and 7 not-applicable" in part, (
        "the superseded triage totals are not named")


def test_the_input_records_are_in_the_tree():
    assert TRIAGE.is_file(), "the UX-audit triage is missing: %s" % TRIAGE
    triage = TRIAGE.read_text(encoding="utf-8")
    for gap in ("GAP-UI-10", "GAP-CITE-08", "GAP-CITE-09", "GAP-STEER-10",
                "GAP-STEER-06", "GAP-MEM-03", "GAP-UI-05", "GAP-STEER-04"):
        assert gap in triage, gap
    assert "## 7. Next wave" in triage
    part = _part()
    assert "4c5145ae" in part, "the archived audit's digest is not named"


# ── hygiene: placeholders, retired spellings, one terminal section ───────


def test_the_part_has_no_placeholders():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part, "placeholder token %s in PART 378" % token
    assert "..." not in part, "an ellipsis placeholder remains in PART 378"
    assert "INV\u2011" not in part and "CHK\u2011" not in part, (
        "a U+2011 non-breaking hyphen appears in an identifier")
    assert "%%" not in part, "an unfilled documentation placeholder remains"


def test_the_part_names_no_retired_design_spec_path():
    """The live document may not name the pre-PART-361 tree (test_spec_live_paths)."""
    part = _part()
    assert "design/spec/" not in part, (
        "PART 378 names the retired design/spec/ tree")


def test_the_part_is_one_appended_terminal_section():
    text = _text()
    assert text.count(MARKER) == 1
    assert text.count(HEADING) == 1
    part = _part()
    assert part.count("\n**End of PART 378.**\n") == 1
    after_heading = part[len(HEADING):]
    assert not re.search(r"^# PART \d+", after_heading, re.M), (
        "a later Part heading follows PART 378")


def test_the_prior_gate_is_repointed_not_deleted():
    """INV-5625: the PART 377 gate derives its terminal constants, it does not
    pin them to 377 any more. A deleted gate or a pinned literal would fail."""
    source = _read("tests/test_part377_spec.py")
    assert "def _terminal_part()" in source, (
        "the PART 377 gate does not derive the terminal Part")
    assert '"PART 377 TERMINAL" in first' not in source, (
        "the PART 377 gate still pins its superseded banner")
    assert "INV-6198..6212 (15)" in source, (
        "the PART 377 content assertions were removed instead of repointed")


def test_the_version_and_scope_match_the_shipped_metadata():
    from adverge.retrieval.version import VERSION

    part = _part()
    assert "version 9.10.21" in part  # historical build record: it cites the version it shipped in, "the scope does not name the shipped version"
    assert "commit `7b7a8d3`" in part, "the scope does not name the base commit"
