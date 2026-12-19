"""PART 356 — closure of the audited defects.

Four defects the audit found by reading the tree, each one a place where a
contract the document already stated had no enforcement:

1. the merge took the *weakest* evidence level, because the ladder is inverted
   (1 = systematic review, 5 = expert opinion) and the code used `max`;
2. a destination whose tier-1 surfaces are all unmounted rendered an empty
   `<nav>` landmark;
3. the hub's call to action linked to a surface this build does not mount, so
   the primary control opened the "declared but not mounted" empty state;
4. the integrity and architecture panels mounted themselves at load and
   registered nothing, so `AdvergePanelModules.mount()` answered `no_module` for
   them and they were the only surfaces inside a box inside a box.
"""
from __future__ import annotations

import ast
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
FRONTEND = ROOT / "gui/frontend"
CLOSURE = CHECKOUT / "design/specs/audits/part356_refimpl/closure_test.js"
REGISTRY = CHECKOUT / "design/specs/audits/part356_refimpl/registry_test.js"

from adverge.retrieval.contract import SourceRecord   # noqa: E402
from adverge.retrieval.merge import merge             # noqa: E402


def _record(level: int, adapter: str = "crossref", **extra) -> SourceRecord:
    opts = dict(id="doi:10.1056/NEJMoa2032183",
                title="Semaglutide in obesity without diabetes",
                retrieved_by=adapter, evidence_level=level)
    opts.update(extra)
    return SourceRecord(**opts)


# ── 356.2 — the evidence ladder ───────────────────────────────────────────


def test_t356_01_merge_keeps_the_strongest_level_not_the_highest_number():
    """1 is a systematic review and 5 is expert opinion: `max` picked the weaker.

    The two records are one paper (same DOI, same title), so they must merge, and
    the merged record must carry the grade of the systematic review.
    """
    merged, conflicts = merge([_record(1, "europe_pmc"), _record(5, "crossref")])
    assert conflicts == []
    assert len(merged) == 1
    assert merged[0].evidence_level == 1


def test_t356_02_an_unknown_level_never_outranks_a_graded_one():
    merged, _ = merge([_record(0, "openalex"), _record(3, "crossref")])
    assert len(merged) == 1
    assert merged[0].evidence_level == 3


def test_t356_03_a_group_of_unknowns_stays_unknown():
    merged, _ = merge([_record(0, "openalex"), _record(0, "crossref")])
    assert len(merged) == 1
    assert merged[0].evidence_level == 0


def test_t356_04_the_merge_agrees_with_the_ranker():
    """`score_record` inverts the level so 1 scores highest; the merge must not
    hand the ranker a level the group did not have."""
    from adverge.retrieval.loop import score_record

    merged, _ = merge([_record(1, "europe_pmc"), _record(5, "crossref")])
    strongest = score_record(_record(1), {})
    weakest = score_record(_record(5), {})
    assert strongest > weakest
    assert score_record(merged[0], {}) == pytest.approx(strongest)


# ── 356.3 — the rail and the hub ─────────────────────────────────────────


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_t356_05_the_closure_harness_passes():
    proc = subprocess.run(["node", str(CLOSURE), str(ROOT)],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout[-1200:] + proc.stderr[-400:]
    assert "SUMMARY: 15/15" in proc.stdout, proc.stdout[-400:]


def test_t356_06_the_rail_drops_an_empty_tier_one_nav():
    body = (FRONTEND / "rail-tiers.js").read_text(encoding="utf-8")
    assert "if (primary.children.length) { rail.appendChild(primary); }" in body


def test_t356_07_the_shell_hands_the_hub_its_mount_set():
    """One mount set for both panes: the rail splits on it and the hub filters on
    it, so they cannot disagree about what exists."""
    shell = (FRONTEND / "shell.js").read_text(encoding="utf-8")
    start = shell.index("Shell.prototype.hubDeps")
    block = shell[start:shell.index("Shell.prototype.paintHub", start)]
    assert "built: built" in block
    assert "builtPanels(this.mounts)" in block


def test_t356_08_the_hub_resolves_every_action_against_that_set():
    hub = (FRONTEND / "hub.js").read_text(encoding="utf-8")
    assert "function resolveAction(destination, ctx, built)" in hub
    assert hub.count("resolveAction(destination, ctx, deps && deps.built)") == 2
    # The link is built from the panel's own destination, never the reader's.
    assert hub.count('"/" + destinationFor(action.panel, destination) + "#" + action.panel') == 2
    assert "resolveAction: resolveAction" in hub
    assert "function destinationFor(panel, fallback)" in hub


def test_t356_09_the_unbuilt_strings_exist_in_both_locales():
    i18n = (FRONTEND / "i18n.js").read_text(encoding="utf-8")
    for key in ("hub.unbuilt", "hub.unbuilt_detail"):
        assert i18n.count('"%s"' % key) == 2, key


# ── 356.4 — the two panels ────────────────────────────────────────────────


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_t356_10_the_registry_harness_passes():
    proc = subprocess.run(["node", str(REGISTRY), str(ROOT)],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout[-1200:] + proc.stderr[-400:]
    assert "SUMMARY: 8/8" in proc.stdout, proc.stdout[-400:]


@pytest.mark.parametrize("panel", ["integrity", "architecture"])
def test_t356_11_each_panel_registers_and_returns_a_disposer(panel):
    body = (FRONTEND / ("%s-panel.js" % panel)).read_text(encoding="utf-8")
    assert 'AdvergePanelModules.register("%s", mount)' % panel in body
    assert "return function () {" in body          # the disposer the shell runs
    # The load-time mount survives only as the else-branch for a page whose boot
    # did not load the registry; the registered path is the one that runs.
    assert body.count('addEventListener("DOMContentLoaded"') == 1, panel
    assert "} else if (global.document && global.document.addEventListener) {" in body
    assert body.index("AdvergePanelModules.register") < body.index(
        'addEventListener("DOMContentLoaded"'), panel


@pytest.mark.parametrize("panel", ["integrity", "architecture"])
def test_t356_12_the_section_does_not_carry_the_panel_class(panel):
    """`.pf-panel` owns the surface; the panel-specific class owned a second one,
    which is why these two drew a box inside a box."""
    index = (FRONTEND / "index.html").read_text(encoding="utf-8")
    marker = '<section id="panel-%s" data-panel="%s"' % (panel, panel)
    start = index.index(marker)
    opening = index[start:index.index(">", start)]
    assert 'class="pf-panel"' in opening
    assert "pf-%s-panel" % ("arch" if panel == "architecture" else "integrity") not in opening
    assert 'data-role="state"' in index[start:index.index("</section>", start)]
    assert 'data-role="body"' in index[start:index.index("</section>", start)]


def test_t356_13_the_two_panel_rules_read_the_theme_tokens():
    """The rules were carried verbatim from §280/§281 with hard-coded dark
    hexes, so these two panels stayed dark under `data-theme="light"`."""
    css = (FRONTEND / "style.css").read_text(encoding="utf-8")
    start = css.index(".pf-integrity-body")
    end = css.index("/* PART 337 command palette")
    block = css[start:end]
    assert "#0f0f1a" not in block and "#2d2d44" not in block
    for token in ("var(--pf-border)", "var(--pf-ok)", "var(--pf-alert)", "var(--pf-muted)"):
        assert token in block, token


# ── 356.6 — the two contracts the document states and its bodies did not enforce
#
# `ContextCompressor` and `WorkingContract` are normative bodies in this document
# and are not materialised in this tree, so these two checks read the contract
# instead of importing it: they fail if the body drifts back to the version that
# appends a summary without asking CONST-3, or truncates `contract.json` in place.


def _part_356_block(heading: str, following: str) -> str:
    spec = (CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md").read_text(
        encoding="utf-8")
    start = spec.index(heading)
    return spec[start:spec.index(following, start)]


def test_t356_14_the_compressor_refuses_a_lossy_summary():
    block = _part_356_block("### 356.6.1 CONST-3 reaches the compressor",
                            "### 356.6.2 SYS-8 reaches the contract file")
    assert "check_constraints_preserved(" in block
    assert "raise CompactionRefused(" in block
    # The raw span lands first: a refusal withdraws the summary, not the evidence.
    assert block.index("record_id = self._append_ledger(record)") < block.index(
        "check = check_constraints_preserved(")
    assert block.index("check = check_constraints_preserved(") < block.index(
        "return record_id")
    # The constructor argument is additive, so no existing caller changes.
    assert "constraint_ledger: Optional[Path] = None" in block


def test_t356_15_the_contract_file_is_written_atomically():
    block = _part_356_block("### 356.6.2 SYS-8 reaches the contract file",
                            "## 356.7 The §352.3 register closes")
    for required in ("tempfile.mkstemp(", "os.fsync(handle.fileno())", "os.replace(tmp, path)",
                     "os.unlink(tmp)"):
        assert required in block, required
    # No truncating write to the destination path survives.
    assert 'open(path, "w")' not in block


# ── 356.10 — the inspector prints the routes the build serves ───────────────


def _nav_table(name: str) -> dict:
    """Read one `var NAME = {…}` literal out of nav.js."""
    body = (FRONTEND / "nav.js").read_text(encoding="utf-8")
    start = body.index("var %s = {" % name)
    block = body[start:body.index("};", start)]
    return {key.strip('"'): value
            for key, value in re.findall(r'([\w-]+|"[^"]+")\s*:\s*"([^"]+)"', block)}


def test_t356_16_the_route_tables_are_the_router_tables():
    """A client table of server paths is only safe if it cannot drift, so this
    check derives the truth from the router itself."""
    import sys

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from gui.backend.main import PANEL_STREAMS, ROUTES

    served = {route["path"] for route in ROUTES.values()}
    statuses = _nav_table("PANEL_STATUS")
    streams = _nav_table("PANEL_STREAM")
    assert statuses and streams

    missing = sorted(path for path in statuses.values() if path not in served)
    assert not missing, "PANEL_STATUS names a path the router does not serve: %s" % missing

    # Every stream the client names is a stream the router aliases to a read route.
    for panel, stream in streams.items():
        assert stream in PANEL_STREAMS, "%s: %s is not an aliased stream" % (panel, stream)
        assert PANEL_STREAMS[stream] in served, (panel, PANEL_STREAMS[stream])

    # Only a mounted surface can have a route the inspector will ever show.
    index = (FRONTEND / "index.html").read_text(encoding="utf-8")
    mounted = set(re.findall(r'data-panel="([a-z0-9-]+)"', index)) | {"sources"}
    assert set(statuses) <= mounted, sorted(set(statuses) - mounted)
    assert set(streams) <= mounted, sorted(set(streams) - mounted)
    # Twelve of the eighteen built surfaces stream; the rest answer a read only.
    assert len(statuses) == 17 and len(streams) == 12


def test_t356_17_the_inspector_prints_no_route_it_does_not_serve():
    shell = (FRONTEND / "shell.js").read_text(encoding="utf-8")
    # The derived path is gone in both forms the old code used.
    assert '"/api/v3/" + panelId + "/status"' not in shell
    assert '"/api/v3/" + panelId + "/stream"' not in shell
    assert "routeModel.PANEL_STATUS" in shell and "routeModel.PANEL_STREAM" in shell
    assert 'row(host, "route", "none under /api/v3/" + panelId, "unknown")' in shell
    # And the empty state no longer claims the routes exist.
    assert "The routes they read exist" not in shell
    assert "39 of the 57 rail entries" in shell


# ── 356.11 — the absent-file register is tied to the filesystem ─────────────


def test_t356_18_the_absent_file_register_still_matches_the_tree():
    """§343 registers sixteen files the document carries and the build does not.

    Nothing tied that register to the filesystem, so landing one would leave the
    document claiming absence while the file sat there. This is that ratchet: it
    fails the moment a registered path appears, and the message says what to do.
    """
    spec = (CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md").read_text(
        encoding="utf-8")
    start = spec.index("**Table 343.2 — the sixteen sections and their status.**")
    block = spec[start:spec.index("**The evidence, row by row.**", start)]
    rows = re.findall(r"^\| \d+ \| `([^`]+)` \|", block, re.M)
    assert len(rows) == 16 and len(set(rows)) == 16, rows
    landed = sorted(rel for rel in set(rows) if (ROOT / rel).is_file())
    assert not landed, (
        "PART 343 registers these as absent and they now exist — update §343.2 and its "
        "evidence, and remove the row (do not delete this check): %s" % landed)


# ── 356.12 — a function may not lose half its body ─────────────────────────


PIPELINE_HOOK = ROOT / "adverge/retrieval/pipeline_hook.py"
_TERMINATORS = (ast.Return, ast.Raise, ast.Continue, ast.Break)


def _unreachable_after_terminator(body, out, name):
    """Statements in one block that no path can reach."""
    for index, node in enumerate(body):
        if isinstance(node, _TERMINATORS):
            if index + 1 < len(body):
                out.append((name, node.lineno, body[index + 1].lineno))
            return
        for field in ("body", "orelse", "finalbody", "handlers"):
            sub = getattr(node, field, None)
            if isinstance(sub, list):
                _unreachable_after_terminator(
                    [child for child in sub if isinstance(child, ast.stmt)], out, name)
            elif isinstance(sub, ast.ExceptHandler):
                _unreachable_after_terminator(sub.body, out, name)
    return out


def test_t356_19_no_shipped_function_has_unreachable_statements():
    """The defect this guards, found on 2026-11-06.

    PART 353 inserted `def fetch_ceiling` *inside* `pre_generate` — between its
    last statement and the session block. Python ends the enclosing function at a
    module-level `def`, so `pre_generate` fell off its own end and returned `None`
    for every enabled, forced call, and the session block became unreachable code
    after `fetch_ceiling`'s own `return`. The research hook therefore never ran;
    the recorded 2-of-30 evaluation was measuring a hook that returned nothing.

    Every existing check still passed: `test_part353_depth` tested the helper
    directly and grepped for the call-site *string*, and `test_part339_research_hook`
    monkeypatched `pre_generate` away. This check is the one that looks at shape.
    """
    hits = []
    for package in ("adverge", "peerforge", "gui"):
        for path in (ROOT / package).rglob("*.py"):
            if "__pycache__" in str(path):
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    _unreachable_after_terminator(
                        node.body, hits, "%s::%s" % (path.relative_to(ROOT), node.name))
    assert hits == [], (
        "a function has statements no path can reach (file::function, terminator "
        "line, orphan line): %s" % hits)


def test_t356_20_the_research_hook_reaches_the_session_block():
    """The structural half of the same defect: the entry point must *contain*
    the session construction and the loop, and its helper must be a sibling."""
    source = PIPELINE_HOOK.read_text(encoding="utf-8")
    functions = {node.name: node for node in ast.parse(source).body
                 if isinstance(node, ast.FunctionDef)}
    assert {"is_research_shaped", "pre_generate", "fetch_ceiling"} <= set(functions)

    hook = functions["pre_generate"]
    segment = "\n".join(source.splitlines()[hook.lineno - 1:hook.end_lineno])
    assert "ResearchSession(" in segment
    assert "run_loop(" in segment
    assert isinstance(hook.body[-1], ast.Try) and hook.body[-1].finalbody, (
        "pre_generate must end in the try/finally that closes the session")
    # `fetch_ceiling` is a sibling, never a nested definition inside the hook.
    nested = [n.name for n in ast.walk(hook) if isinstance(n, ast.FunctionDef) and n is not hook]
    assert nested == [], nested


# ── 356.13 — the eval says *why* an adapter produced nothing ───────────────


def test_t356_21_a_missing_source_names_the_verdict_it_produced():
    """`no_ok_from:openalex` cannot be acted on: never called and called-and-
    throttled are different facts. Measured 2026-11-06: a 30-row run exhausted
    OpenAlex's courtesy quota halfway through, and the twelve rows after that all
    reported the same flat string as a broken adapter would."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "eval_harness", CHECKOUT / "design/specs/audits/research_eval_harness.py")
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)

    row = {"id": "X1", "expected_sources": ["openalex", "openfda", "deepseek_search"],
           "min_recall": 1.0}
    state = {"records": [
        {"retrieved_by": "openalex", "verdict": "rate_limited", "id": "w:1", "title": ""},
        {"retrieved_by": "europe_pmc", "verdict": "ok", "id": "doi:1", "title": "t",
         "identifiers": {"doi": "1"}},
    ]}
    problems = harness.check_row(row, state)["problems"]
    assert "no_ok_from:openalex[rate_limited]" in problems, problems
    # Never called is a different fact, and says so.
    assert "no_ok_from:openfda[absent]" in problems, problems
    assert "no_ok_from:deepseek_search[absent]" in problems, problems


def test_t356_22_the_sweep_counts_what_it_measured():
    """A provider refusal is not a retrieval failure, and an empty sweep has no
    rate. Measured 2026-11-06: 12 of 24 failures were my own run exhausting
    OpenAlex's courtesy quota, and 2 more required adapters switched off by
    decision — 14 of 24 rows that measured nothing, counted as failures."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "eval_harness", CHECKOUT / "design/specs/audits/research_eval_harness.py")
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)

    def status(records, **extra):
        row = {"id": "X", "expected_sources": extra.pop("sources", ["openalex"]),
               "min_recall": extra.pop("min_recall", 1.0)}
        return harness.check_row(row, {"records": records})["status"]

    assert status([{"retrieved_by": "openalex", "verdict": "rate_limited", "id": "w:1"}]) \
        == "invalid"
    assert status([{"retrieved_by": "openalex", "verdict": "disabled", "id": "d:1"}]) \
        == "invalid"
    # Answered with nothing is a measurement, and it fails.
    assert status([{"retrieved_by": "openalex", "verdict": "empty", "id": "w:1"}]) == "failed"
    # Answered with content that misses the bar is a measurement too: the paper
    # was not in the slice, and that is a fact about the retrieval.
    miss = harness.check_row(
        {"id": "X", "expected_sources": ["openalex"],
         "verified_identifiers": ["doi:10.1056/NEJMoa1607141"], "min_recall": 1.0},
        {"records": [{"retrieved_by": "openalex", "verdict": "ok", "id": "doi:9",
                      "identifiers": {"doi": "9"}}]})
    assert miss["status"] == "failed" and miss["recall"] == 0.0, miss

    counts = harness.tally([{"status": "passed"}, {"status": "failed"},
                            {"status": "invalid"}, {"status": "invalid"}])
    assert counts == {"rows": 4, "passed": 1, "failed": 1, "invalid": 2,
                      "scoreable": 2, "pass_rate": 0.5}
    # Nothing measured -> no rate, never 0.0.
    assert harness.tally([{"status": "invalid"}])["pass_rate"] is None


# ── 356.14 — compaction keeps what its note claims ─────────────────────────


def _compaction_fixture():
    ref = "tool_result_ref:" + "a" * 64
    return ref, [{"role": "u", "content": "m0"},
                 {"role": "tool", "content": "big " + ref},
                 {"role": "u", "content": "CONST-1: never delete inputs/"},
                 {"role": "u", "content": "noise"},
                 {"role": "u", "content": "m4"}, {"role": "u", "content": "m5"},
                 {"role": "u", "content": "m6"}, {"role": "u", "content": "m7"},
                 {"role": "u", "content": "m8"}, {"role": "u", "content": "m9"}]


def test_t356_23_a_compaction_keeps_the_refs_and_constraints_it_drops_around():
    """INV-5133's promise, which the body contradicted: `head + note + tail`
    dropped every middle message, including the ones holding an offload ref."""
    from adverge.core.context_offload import compact_context

    ref, messages = _compaction_fixture()
    out = compact_context(messages, constraints=[{"text": "never delete inputs/"}])
    assert any(ref in str(m) for m in out), "the offload ref was dropped"
    assert any("never delete inputs/" in str(m) for m in out), "the constraint was dropped"
    assert out[0]["content"] == "m0" and out[-1]["content"] == "m9"
    # The note now states what happened instead of asserting a preservation.
    note = [m for m in out if m["role"] == "system"][0]["content"]
    assert "kept 2 ref/constraint carrier(s)" in note
    assert "1 constraint(s) carried" in note


def test_t356_24_a_constraint_no_message_carries_is_refused():
    from adverge.core.context_offload import ConstraintLost, compact_context

    _, messages = _compaction_fixture()
    try:
        compact_context(messages, constraints=["a rule nothing records"])
    except ConstraintLost as error:
        assert "appears in no message" in str(error)
    else:  # pragma: no cover - the failure this test exists for
        raise AssertionError("a constraint with no carrier was silently dropped")


def test_t356_25_the_compaction_note_no_longer_claims_a_preservation():
    body = (ROOT / "adverge/core/context_offload.py").read_text(encoding="utf-8")
    assert "refs and verification artifacts preserved" not in body
    assert "class ConstraintLost(ValueError)" in body
    assert "if _is_carrier(message)" in body


# ── 356.15 — PubMed asks for relevance, not newest-first ───────────────────


def test_t356_26_pubmed_asks_for_relevance_and_honours_an_override():
    """Measured 2026-11-06: with no `sort`, `/esearch` answered newest-first, so
    a 2025 review outranked the 2016 trial a question named. Adding
    `sort=relevance` supplied the expected identifier on E002, E003, E010 and
    E011 and lost none on the other twelve rows tested."""
    from adverge.retrieval.adapters import PubMedAdapter

    default = PubMedAdapter({"retmax": "25"}, "medical", {})._params("q")
    assert default["sort"] == "relevance"
    overridden = PubMedAdapter({"retmax": "25", "sort": "pub_date"},
                               "medical", {})._params("q")
    assert overridden["sort"] == "pub_date"
    # The rest of the query contract is untouched.
    assert default["db"] == "pubmed" and default["term"] == "q"
    assert default["retmax"] == "25" and default["retmode"] == "json"


# ── 356.16 — the register names only files the document actually holds ─────


def test_t356_27_every_file_the_register_names_is_held_by_the_document():
    """§356.0.1 lists every file Part 356 touched. A row there is a promise that
    the document carries that file (or is the file), so a rename without a fence
    or a fence without a register row is caught here rather than by a reader."""
    spec = (CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md").read_text(
        encoding="utf-8")
    start = spec.index("### 356.0.1 Every file this Part touched")
    block = spec[start:spec.index("## 356.1 Authority", start)]
    rows = re.findall(r"^\| `([^`]+)` \|", block, re.M)
    assert len(rows) >= 20, rows

    gate = (ROOT / "tests/test_part341_console_density.py").read_text(encoding="utf-8")
    carried = set(re.findall(r'^\s{4}"([^"]+\.(?:py|js|css|html|md))":\s*\($', gate, re.M))
    carried |= set(re.findall(r'^\s{4}"([^"]+\.(?:py|js|css|html|md))":\s*\(', gate, re.M))
    self_files = {"design/specs/adverge_research_creation_plan_v9.10-spec.md",
                  "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"}
    assert self_files <= set(rows)
    for rel in rows:
        if rel in self_files:
            continue
        # The register rows are historical labels; the tree moved to
        # design/specs/ (PART 361 §361.3), so resolve before looking.
        rel = rel.replace("design/spec/", "design/specs/", 1)
        # Rows span both trees: design/ is checkout-level, everything else is
        # application-level. Resolve by which root owns the first component.
        target = (CHECKOUT if rel.startswith(("design/", "releases/", "ci/", ".github/"))
                  else ROOT) / rel
        assert target.is_file(), "register names a missing file: %s" % rel
        assert rel in carried, "register names a file no fence carries: %s" % rel
