"""PART 380 — the specification gate for the UX-audit remainder wave.

PART 380 appends the build record of the wave that finished the external
UX-audit triage's actionable remainder: seven items shipped (`GAP-CITE-03`,
`GAP-CITE-05`, `GAP-CITE-11`, `GAP-CITE-10`, `GAP-MEM-02`, `GAP-STEER-09`,
`GAP-UI-09`), seven closed by decision, the final disposition 25 / 0 / 0 / 7 / 7,
the Semantic Scholar client and its optional adapter, the citation-graph read
route, the additive report fields, the passage scorer, the operator
persona/instructions, the deploy recipe and the committed held-out evaluation as
an input record.

Two kinds of assertion sit on moving constants and are therefore derived from
the bytes rather than pinned to a literal (INV-5625: a gate that tests a
superseded constant is repointed at the current artifact, not deleted). The
*terminal Part* is whichever `# PART` heading is highest and has a matching
END-SPEC marker; the *tail cursor* is the next-free triple named by that
terminal Part's own banner. Appending a later Part moves both without editing
this Part's content assertions, because `_part()` scopes the slice to PART 380's
own section.

The evidence assertions read the shipped tree, so the Part cannot quote a
module, a constant, a route, a test file or a document row that does not exist:
the client's bounds and reasons are re-read from the module, the adapter's
optional wiring from the registry and the source-type map, the route from the
shipped route table, the eight-tool MCP contract from the handler module, the
report bounds from the report module, the scorer's default-off behaviour from
the scorer itself, the persona bounds from the registry, the deploy files from
disk, and the evaluation's task set from the committed JSON.

Run: python3 -m pytest -q tests/test_part380_spec.py
"""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"

MARKER = "\n# END-SPEC ADDENDUM — PART 380\n"
HEADING = ("# PART 380 — THE UX-AUDIT REMAINDER: THE SEMANTIC-SCHOLAR READ, THE "
           "LITERATURE-SIDE REPORT FIELDS, THE PASSAGE SCORER, THE OPERATOR "
           "PROMPTS, THE DEPLOY RECIPE AND THE HELD-OUT EVALUATION")

FIRST_INV, LAST_INV = 6242, 6259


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
    """The PART 380 section only, from its marker to a later Part's marker."""
    text = _text()
    assert MARKER in text, "the END-SPEC ADDENDUM marker for PART 380 is absent"
    part = text.split(MARKER, 1)[1].lstrip("\n")
    assert part.startswith(HEADING), "the PART 380 heading does not follow its marker"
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


def test_the_terminal_part_is_at_least_380():
    text = _text()
    assert _terminal_part() >= 380, _terminal_part()
    assert text.count(HEADING) == 1, "PART 380's heading is not unique"
    assert text.index(HEADING) > text.rindex("**End of PART 379.**"), (
        "PART 380 does not follow PART 379")


def test_the_first_line_names_the_terminal_part():
    first = _text().splitlines()[0]
    assert first.startswith("# PEERFORGE ADVERGE v9.10"), first
    assert "PART %d TERMINAL" % _terminal_part() in first, first


def test_the_end_marker_precedes_the_heading():
    text = _text()
    assert text.count(MARKER) == 1, (
        "PART 380's marker appears %d times" % text.count(MARKER))
    assert text.index(MARKER) < text.index(HEADING)


def test_the_tail_declares_the_next_free_triple():
    """The tail cursor is read from the terminal Part's own banner (INV-5625)."""
    text = _text()
    # The document ends with the terminal cursor block, whose last line is its
    # END marker; the next-free statement is the block's own line.
    tail = [line for line in text.splitlines()
            if line.startswith("**Next free:**")][-1]
    terminal = _terminal_part()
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
    assert "PART 380; INV-6242..6259 (18)" in banner, banner
    assert "mints no CHK" in banner, banner
    assert "CHK-1615..1642" in banner, "the carried CHK range is not stated"
    assert "CHK-1643" in banner, "the free CHK cursor is not stated"


# ── identifiers: eighteen invariants, no minted CHK ───────────────────────


def test_every_invariant_6242_to_6259_is_defined_exactly_once():
    part = _part()
    rows = [int(n) for n in re.findall(r"^\| INV-(\d+) \|", part, re.M)]
    defined = [n for n in rows if FIRST_INV <= n <= LAST_INV]
    assert sorted(defined) == list(range(FIRST_INV, LAST_INV + 1)), sorted(defined)
    assert len(defined) == len(set(defined)) == 18, "an invariant row is duplicated"
    assert max(rows) == LAST_INV, "PART 380 defines an id above its allocation"
    assert not re.search(r"^\| INV-%d \|" % (LAST_INV + 1), part, re.M)


def test_no_chk_is_minted_and_the_next_free_check_stays_1643():
    part = _part()
    minted = [int(n) for n in re.findall(r"\|\s*CHK-(\d+)\s*\|", part)]
    assert minted == [], "PART 380 mints a CHK row: %s" % sorted(set(minted))
    assert "CHK-1643" in part, "the free cursor is not named"


def test_the_archive_copy_is_the_same_build_record():
    assert LIVE.is_file() and ARCHIVE.is_file()
    assert LIVE.read_bytes() == ARCHIVE.read_bytes(), (
        "the archive copy of the specification is not byte-identical to the live "
        "one; re-copy it after the resync")


# ── the required sections ────────────────────────────────────────────────


REQUIRED_HEADINGS = (
    "## 380.0 Identity, the wave, and what this Part does not claim",
    "## 380.1 (a) The remainder: the twelve open and two partial items, and their outcome",
    "## 380.2 (b) The Semantic Scholar client, the optional academic adapter, the read route, and the eight-tool MCP contract",
    "## 380.3 (c) The additive report fields: citing contexts, literature verification and research gaps",
    "## 380.4 (d) The passage scorer and the operator persona/instructions",
    "## 380.5 (e) The deploy recipe: documentation only, not built and not started",
    "## 380.6 (f) The held-out n=30 evaluation, recorded as an input",
    "## 380.7 (g) The open-items record update: the worktree substrate and the empty UX list",
    "## 380.8 Invariants — INV-6242..6259",
    "## 380.9 The wave's checks and regression tests; no CHK minted",
    "## 380.10 Files landed by the wave",
    "## 380.11 Residual limits (named, not hidden)",
    "## 380.12 Reproduction and measured gates",
    "## 380.13 Banner provenance",
)


def test_the_required_sections_are_present():
    part = _part()
    missing = [heading for heading in REQUIRED_HEADINGS if heading not in part]
    assert missing == [], "PART 380 omits section(s): %s" % missing


# ── the file anchors: the wave's shipped files and records ───────────────


ANCHOR_FILES = (
    "adverge/references/s2_client.py",
    "adverge/retrieval/s2_adapter.py",
    "adverge/retrieval/passage_scorer.py",
    "adverge/retrieval/registry.py",
    "adverge/retrieval/source_types.py",
    "adverge/retrieval/report.py",
    "adverge/retrieval/loop.py",
    "adverge/retrieval/consume.py",
    "adverge/agents/registry.py",
    "adverge/runner/prompts.py",
    "adverge/runner/engine.py",
    "adverge/config.json",
    "gui/backend/references_routes.py",
    "agents.example.yaml",
    "docs/ARCHITECTURE.md",
    "docs/research_workbench.md",
    "deploy/README.md",
    "deploy/Dockerfile",
    "deploy/peerforge-adverge-research.service",
    "docs/qa/UX_AUDIT_2026-11-21_REMAINDER.md",
    "docs/qa/UX_AUDIT_TRIAGE_2026-11-20.md",
    "docs/qa/MANUAL_QA_2026-11-21-open-items.md",
    "docs/qa/EVAL_N30_2026-11-21.md",
    "docs/qa/eval_n30/tasks.json",
    "tests/research/test_s2_client.py",
    "tests/research/test_literature_gaps.py",
    "tests/research/test_passage_scorer.py",
    "tests/research/test_persona_instructions.py",
    "tests/test_deploy_recipe.py",
    "tests/test_part380_spec.py",
)


def test_every_anchor_file_exists_and_is_named_by_the_part():
    part = _part()
    for rel in ANCHOR_FILES:
        assert _owned(rel).is_file(), "the anchor file is missing: %s" % rel
        assert rel in part, "PART 380 omits the anchor %s" % rel


# ── (a) the seven shipped items, the seven decisions and the counts ──────


SHIPPED = ("GAP-CITE-03", "GAP-CITE-05", "GAP-CITE-11", "GAP-CITE-10",
           "GAP-MEM-02", "GAP-STEER-09", "GAP-UI-09")
DECIDED = ("GAP-MEM-01", "GAP-CITE-06", "GAP-UI-04", "GAP-STEER-08",
           "GAP-CITE-12", "GAP-UI-07", "GAP-STEER-11")


def test_the_seven_shipped_items_are_named_with_their_test_anchors():
    part = _part()
    for gap in SHIPPED:
        assert gap in part, "PART 380 omits the shipped item %s" % gap
    for rel in ("tests/research/test_s2_client.py",
                "tests/research/test_literature_gaps.py",
                "tests/research/test_passage_scorer.py",
                "tests/research/test_persona_instructions.py",
                "tests/test_deploy_recipe.py"):
        assert rel in part, "PART 380 omits the test anchor %s" % rel
    for rel in ("adverge/references/s2_client.py",
                "adverge/retrieval/s2_adapter.py",
                "adverge/retrieval/passage_scorer.py",
                "adverge/agents/registry.py",
                "deploy/Dockerfile"):
        assert rel in part, "PART 380 omits the shipped file %s" % rel


def test_the_seven_decisions_carry_their_trigger_and_are_not_implementation():
    part = _part()
    for gap in DECIDED:
        assert gap in part, "PART 380 omits the decided item %s" % gap
    assert "reopens with" in part, "the decision table omits its reopen trigger"
    assert "not implementation" in part, (
        "PART 380 does not say that closure by decision is not implementation")
    assert "no code" in part.lower()


def test_the_audit_counts_are_the_wave_counts():
    part = _part()
    for phrase in ("25 closed / 0 partial / 0 open / 7 closed-by-decision / "
                   "7 not-applicable",
                   "10 / 5 / 17 / 7", "18 / 2 / 12 / 7", "25 / 0 / 0 / 7 / 7"):
        assert phrase in part, "PART 380 omits the count %r" % phrase
    # the shipped and decided sets partition the fourteen dispositioned items
    assert len(SHIPPED) == len(DECIDED) == 7
    assert not set(SHIPPED) & set(DECIDED)


def test_the_no_ninth_mcp_tool_and_the_contract_are_stated():
    from gui.backend import mcp_routes

    part = _part()
    assert len(mcp_routes.TOOL_NAMES) == 8, mcp_routes.TOOL_NAMES
    assert mcp_routes.TOOL_NAMES == (
        "research_run", "research_status", "research_sources",
        "research_evidence", "research_context", "research_report",
        "research_tree", "research_stop")
    assert "eight tools" in part or "exactly eight tools" in part
    assert "no ninth" in part.lower() or "did not add a ninth" in part


# ── (b) the client contract, the optional adapter and the route ──────────


def test_the_s2_client_contract_is_the_shipped_contract():
    from adverge.references import s2_client

    part = _part()
    assert s2_client.API_KEY_ENV == "SEMANTIC_SCHOLAR_API_KEY"
    assert s2_client.CACHE_TTL_SECONDS == 7 * 24 * 3600
    assert s2_client.CACHE_MAX_ENTRIES == 1000
    assert s2_client.MAX_BYTES == 1024 * 1024
    assert s2_client.MAX_CITING == 50 and s2_client.MAX_RECOMMENDATIONS == 20
    assert s2_client.MAX_CONTEXTS_PER_CITING == 3
    assert s2_client.MAX_CONTEXT_CHARS == 400
    assert s2_client.OK == "ok" and s2_client.UNAVAILABLE == "unavailable"
    for reason in ("unknown_paper", "rate_limited", "network_error",
                   "invalid_json", "response_too_large", "api_key_rejected"):
        assert reason in part, "PART 380 omits the unavailable reason %r" % reason
    for phrase in ("optional", "fail-closed", "bounded", "no fabricated data"):
        assert phrase.lower() in part.lower(), (
            "PART 380 omits the client fact %r" % phrase)


def test_the_adapter_is_optional_and_the_shipped_configuration_is_off():
    from adverge.retrieval import registry, source_types

    part = _part()
    assert ("semantic_scholar"
            in registry.ADAPTER_PATHS), "the adapter is not registered"
    academic = source_types.ADAPTERS["academic"]
    assert "semantic_scholar" in academic, academic
    assert academic.index("semantic_scholar") > academic.index("crossref"), (
        "the optional adapter is not listed after the required academic adapters")
    config = json.loads(_read("adverge/config.json"))
    block = config["retrieval"]["precision"]["semantic_scholar"]
    assert block["enabled"] is False, block
    assert "enabled: false" in part or "`enabled: false`" in part
    assert "academic" in part and "OpenAlex" in part and "Crossref" in part


def test_the_citation_graph_route_is_mounted_get_and_post():
    from gui.backend import references_routes as routes

    part = _part()
    extension = routes.ROUTES_EXTENSION
    post = extension["references/citation-graph"]
    get = extension["references/citation-graph/get"]
    assert post["method"] == "POST" and get["method"] == "GET"
    path = "/api/v3/references/citation-graph"
    assert post["path"] == path and get["path"] == path
    assert "citation-graph" in part
    assert "citation_graph.json" in part
    assert "citation_graph.json" in _read("adverge/retrieval/report.py")


# ── (c) the additive report fields ──────────────────────────────────────


def test_the_report_fields_are_additive_with_the_documented_bounds():
    from adverge.retrieval import report

    part = _part()
    assert report.CITATION_GRAPH_NAME == "citation_graph.json"
    assert report.MAX_CLAIM_CITING_CONTEXTS == 5
    assert report.MAX_CLAIM_CONTEXT_CHARS == 400
    assert report.MAX_RESEARCH_GAPS == 10
    assert report.MAX_GAP_SCAN_RECORDS == 40
    for key in ("citing_contexts", "literature_verification", "research_gaps"):
        assert key in part, "PART 380 omits the report field %r" % key
        assert key in _read("adverge/retrieval/report.py"), (
            "the report module does not produce %r" % key)
    for kind in ("contradiction", "retracted_only_support", "missing_full_text",
                 "missing_population_field", "missing_outcome_field",
                 "single_source_claim"):
        assert kind in part, "PART 380 omits the research-gap kind %r" % kind
    assert "additive" in part and "not rewritten" in part


def test_checked_is_a_classification_not_a_truth_verdict():
    part = _part()
    assert "never a truth verdict" in part
    assert "lexically classified" in part or "lexical" in part
    assert "not a truth verdict" in _read("adverge/retrieval/report.py")


# ── (d) the passage scorer and the operator prompts ─────────────────────


def test_the_passage_scorer_is_default_off_bounded_and_fail_closed():
    from adverge.retrieval import passage_scorer

    part = _part()
    assert passage_scorer.enabled({}) is False
    disabled = passage_scorer.score("q", [{"id": "a", "text": "x" * 40}], {})
    assert disabled["enabled"] is False and disabled["scores"] == []
    assert passage_scorer.MAX_RECORDS == 40
    assert passage_scorer.MAX_PASSAGES_PER_RECORD == 60
    assert passage_scorer.MAX_PASSAGE_CHARS == 600
    assert passage_scorer.MAX_STORED_PASSAGES == 40
    for phrase in ("default off", "bounded", "deterministic", "fail-closed"):
        assert phrase in part.lower(), (
            "PART 380 omits the scorer fact %r" % phrase)


def test_the_operator_prompts_are_optional_and_excluded_from_the_ledger():
    from adverge.agents import registry
    from adverge.runner import prompts

    part = _part()
    assert registry.MAX_PERSONA_CHARS == 400
    assert registry.MAX_INSTRUCTIONS_CHARS == 4000
    assert prompts.operator_context("", "") == ""
    spec = registry.AgentSpec(id="a", harness="h", command="true")
    serialised = spec.to_dict()
    assert "persona" not in serialised and "instructions" not in serialised
    assert "byte-identical" in part.lower(), (
        "PART 380 does not assert the absent-equals-byte-identical rule")
    assert "to_dict" in part and "GENERATE" in part and "CRITIQUE" in part


# ── (e) the deploy recipe is documentation only ────────────────────────


def test_the_deploy_recipe_is_documentation_and_was_not_shipped_as_a_service():
    part = _part()
    for rel in ("deploy/README.md", "deploy/Dockerfile",
                "deploy/peerforge-adverge-research.service"):
        assert (ROOT / rel).is_file(), rel
        assert rel in part, "PART 380 omits the deploy file %s" % rel
    readme = _read("deploy/README.md")
    assert "does not benchmark the image" in readme.lower(), readme[:200]
    assert "documentation" in part.lower() or "recipe" in part.lower()
    assert "no image was built" in part.lower()


# ── (f) the committed evaluation as an input record ─────────────────────


def test_the_evaluation_is_a_committed_input_with_the_recorded_facts():
    tasks = json.loads(_read("docs/qa/eval_n30/tasks.json"))
    counts = [len(tasks[family]) for family in ("coding", "research", "instruction")]
    assert counts == [10, 10, 10], counts

    part = _part()
    for fact in ("120 live runs", "0 run-level infrastructure failures",
                 "28 of 30", "4.80x", "4.89x", "1.91x", "1.98x",
                 "$0.022144", "Wilson", "McNemar",
                 "no observed correctness gain on these tasks",
                 "not a non-inferiority proof"):
        assert fact in part, "PART 380 omits the evaluation fact %r" % fact
    lowered = part.lower()
    assert "thinking disabled" in lowered or "thinking" in lowered
    assert "no power" in lowered or "underpowered" in lowered


# ── (g) the open-items record update ───────────────────────────────────


def test_the_open_items_record_now_carries_the_worktree_substrate_and_empty_list():
    record = _read("docs/qa/MANUAL_QA_2026-11-21-open-items.md")
    assert "git worktree" in record, (
        "the open-items record does not name the git-worktree substrate")
    assert "25 closed / 0 partial / 0 open / 7 closed-by-decision / 7 not-applicable" \
        in record, "the open-items record does not state the empty UX list"
    assert "Closure by" in record and "not implementation" in record
    part = _part()
    assert "docs/qa/MANUAL_QA_2026-11-21-open-items.md" in part
    assert "separate concurrent wave" in part


# ── the wave's test files and the repointed prior gate ───────────────────


def test_the_wave_test_files_carry_the_cited_function_counts():
    def count(rel: str) -> int:
        return len(re.findall(r"^def test_", _read(rel), re.M))

    counts = (count("tests/research/test_s2_client.py"),
              count("tests/research/test_literature_gaps.py"),
              count("tests/research/test_passage_scorer.py"),
              count("tests/research/test_persona_instructions.py"),
              count("tests/test_deploy_recipe.py"))
    assert counts == (27, 13, 12, 9, 6), counts
    part = _part()
    assert "79 collected cases from 67 test functions" in part


def test_the_prior_part_gate_is_repointed_not_deleted():
    """INV-5625: the PART 379 terminal assertion is derived now, not pinned."""
    source = _read("tests/test_part379_spec.py")
    assert "def _terminal_part()" in source, (
        "the PART 379 gate does not derive the terminal Part")
    assert "_terminal_part() == 379" not in source, (
        "the PART 379 gate still pins its superseded terminal Part")
    assert "_terminal_part() >= 379" in source
    assert "INV-6228..6241 (14)" in source, (
        "the PART 379 content assertions were removed instead of repointed")


# ── hygiene: placeholders, retired spellings, the append discipline ─────


def test_the_part_has_no_placeholders():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part, "placeholder token %s in PART 380" % token
    assert "..." not in part, "an ellipsis placeholder remains in PART 380"
    assert "INV\u2011" not in part and "CHK\u2011" not in part, (
        "a U+2011 non-breaking hyphen appears in an identifier")
    assert "%%" not in part, "an unfilled documentation placeholder remains"


def test_the_part_names_no_retired_design_spec_path():
    part = _part()
    assert "design/spec/" not in part, (
        "PART 380 names the retired design/spec/ tree")


def test_the_append_left_every_earlier_part_body_intact():
    text = _text()
    assert "**End of PART 379.**" in text, "PART 379's end marker was removed"
    assert "**Next free:** PART 380 · INV-6242 · CHK-1643." in text, (
        "PART 379's own tail was rewritten instead of left as its record")
    assert "PART 379 TERMINAL" not in text.splitlines()[0], (
        "the first line still names the superseded terminal Part")
    assert "# END-SPEC ADDENDUM — PART 379" in text
    assert "# PART 379 — THE PIPELINE ASSURANCE GATE" in text


def test_the_part_cites_the_version_and_the_base_commit():
    part = _part()
    assert "version 9.10.22" in part  # historical build record
    assert "e805fce" in part
