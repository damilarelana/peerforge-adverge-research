"""PART 373 — the research workbench, provenance, plan, steering and MCP.

These tests are deliberately artifact-first: a report is checked by reading the
bytes it wrote, a plan by validating the object the route returned, and a steer
by consuming the queue the loop would consume. Nothing here asserts that a
renderer "looks right"; the console harnesses own that.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(CHECKOUT / "development" / "code" / "gui" / "backend"))

from adverge.retrieval import plan as plan_mod
from adverge.retrieval import report as report_mod
from adverge.retrieval import request as request_mod
from adverge.retrieval import source_types, steering
from adverge.retrieval import workbench


# ── plan ────────────────────────────────────────────────────────────────────


def test_plan_asks_between_one_and_four_questions_and_every_answer_has_a_default():
    plan = plan_mod.build_plan(
        "Does semaglutide reduce major adverse cardiovascular events?",
        "cardiology")
    assert 1 <= len(plan["questions"]) <= 4
    for question in plan["questions"]:
        assert question["default"] is not None
        assert question["why"]
    assert plan["defaults_used"] is True
    assert plan["answers"]["depth"] == "standard"
    assert plan["answers"]["source_types"]


def test_plan_does_not_ask_for_a_fact_the_caller_supplied():
    plan = plan_mod.build_plan("Q about adults", "general",
                               answers={"depth": "deep", "source_types": ["academic"]})
    ids = {q["id"] for q in plan["questions"]}
    assert "depth" not in ids
    assert "source_types" not in ids
    assert plan["answers"]["depth"] == "deep"


def test_plan_approval_increments_the_version_and_refuses_unknown_fields():
    plan = plan_mod.build_plan("Question", "general")
    approved = plan_mod.validate_plan(plan)
    assert approved["approved"] is True
    assert approved["version"] == plan["version"] + 1
    with pytest.raises(plan_mod.PlanError) as err:
        plan_mod.validate_plan(dict(plan, answers={"depth": "standard",
                                                   "surprise": True}))
    assert err.value.field == "surprise"


def test_plan_refuses_an_empty_source_selection():
    plan = plan_mod.build_plan("Question", "general")
    plan["answers"]["source_types"] = []
    with pytest.raises(plan_mod.PlanError) as err:
        plan_mod.validate_plan(plan)
    assert err.value.field == "source_types"


def test_plan_file_is_atomic_and_readable(tmp_path):
    plan = plan_mod.build_plan("Question", "general")
    path = plan_mod.save_plan(tmp_path, plan)
    assert path.exists()
    assert plan_mod.load_plan(tmp_path)["question"] == "Question"


# ── source types ────────────────────────────────────────────────────────────


def test_source_types_are_a_closed_vocabulary():
    assert source_types.validate(None) == list(source_types.DEFAULT_SOURCE_TYPES)
    assert source_types.adapters_for(["biomedical"]) == ["biorxiv", "europe_pmc", "medrxiv", "pubmed"]
    assert source_types.adapters_for(["library"]) == ["library"]
    with pytest.raises(source_types.SourceTypeError):
        source_types.validate(["magic"])
    with pytest.raises(source_types.SourceTypeError):
        source_types.validate([])


def test_user_documents_and_library_share_the_one_shelf_adapter():
    assert source_types.adapters_for(["library", "user_documents"]) == ["library"]


# ── request record ──────────────────────────────────────────────────────────


def test_request_record_round_trips_and_defaults(tmp_path):
    request_mod.write(tmp_path, mode="swarm_convergence", category="cardiology",
                      source_types=["academic"], depth="deep",
                      output_format="both", run_mode="auto_kill")
    data = request_mod.read(tmp_path)
    assert data["category"] == "cardiology"
    assert data["source_types"] == ["academic"]
    assert data["run_mode"] == "auto_kill"
    assert request_mod.read(tmp_path / "missing")["run_mode"] == "live"


def test_request_refuses_an_unknown_run_mode():
    with pytest.raises(request_mod.RequestError):
        request_mod.normalize(run_mode="turbo")


# ── report and provenance ───────────────────────────────────────────────────


def _state(text="Semaglutide reduced major adverse cardiovascular events by 26% in adults. "
                  "The trial reported adverse events in both arms."):
    return {
        "task_id": "t-373", "question": "Does semaglutide reduce MACE?",
        "phase": "completed", "category": "cardiology",
        "records": [{"id": "doi:10.1/x", "title": "A trial", "verdict": "ok",
                     "url": "https://doi.org/10.1/x", "evidence_level": 2,
                     "retrieved_by": "pubmed", "text": text}],
        "ranked_ids": ["doi:10.1/x"],
    }


def test_report_findings_are_exact_spans_of_the_source():
    state = _state()
    report = report_mod.build_report(state)
    claims = report["claim_source_map"]
    assert claims, "the extractor must find a sentence"
    text = state["records"][0]["text"]
    for claim in claims:
        start, end = claim["text_span"]
        assert text[start:end] == claim["text"]
        assert claim["verification_status"] == "grounded"
    assert report["counts"]["sources_cited"] == 1


def test_report_marks_a_retracted_source_contradicted():
    state = _state()
    state["records"][0]["retracted"] = True
    report = report_mod.build_report(state)
    assert all(c["verification_status"] == "contradicted"
               for c in report["claim_source_map"])
    assert any(g["id"] == "retracted_sources" for g in report["gaps"])


def test_report_with_no_sources_says_so_instead_of_inventing_one():
    state = {"task_id": "t", "question": "Q", "phase": "completed",
             "records": []}
    report = report_mod.build_report(state)
    assert report["claim_source_map"] == []
    assert any(g["id"] == "no_sources" for g in report["gaps"])
    assert "No extractable finding" in report["markdown"]


def test_report_table_format_keeps_the_claim_and_the_source():
    state = _state()
    report = report_mod.build_report(state, "table")
    assert "| Claim | Source |" in report["markdown"]
    assert "[1]" in report["markdown"]


def test_report_writes_every_artifact_and_a_pdf_that_starts_with_the_magic(tmp_path):
    report = report_mod.write_report(tmp_path, _state(), "prose")
    for name in ("report.md", "report.json", "claims.json",
                 "verification_result.json"):
        assert (tmp_path / name).is_file(), name
    assert report["counts"]["claims"] >= 1
    pdf = report_mod.export_pdf(report["markdown"], tmp_path / "report.pdf")
    assert pdf.read_bytes()[:8] == b"%PDF-1.4"


def test_claim_lookup_accepts_an_id_or_a_one_based_position(tmp_path):
    report_mod.write_report(tmp_path, _state())
    claim = report_mod.load_claims(tmp_path)[0]
    assert report_mod.find_claim(tmp_path, claim["claim_id"])["claim_id"] == claim["claim_id"]
    assert report_mod.find_claim(tmp_path, "1")["claim_id"] == claim["claim_id"]
    assert report_mod.find_claim(tmp_path, "nope") is None


# ── steering ────────────────────────────────────────────────────────────────


def test_steering_is_queued_once_and_consumed_once(tmp_path):
    first = steering.request(tmp_path, "Focus on the 2024 trial")
    second = steering.request(tmp_path, "Include retractions")
    assert [r["id"] for r in steering.pending(tmp_path)] == [first["id"], second["id"]]
    taken = steering.take(tmp_path)
    assert len(taken) == 2
    assert steering.pending(tmp_path) == []
    assert steering.take(tmp_path) == []


def test_steering_refuses_an_empty_or_too_long_instruction(tmp_path):
    with pytest.raises(steering.SteeringError):
        steering.request(tmp_path, "  ")
    with pytest.raises(steering.SteeringError):
        steering.request(tmp_path, "x" * (steering.MAX_INSTRUCTION_CHARS + 1))


def test_interventions_are_appended_without_rewriting_history():
    state = {"interventions": [{"id": "old"}]}
    steering.record_interventions(state, [{"id": "new", "instruction": "x"}], 2)
    assert [row["id"] for row in state["interventions"]] == ["old", "new"]
    assert state["interventions"][1]["applied_round"] == 2


# ── tree and evidence ───────────────────────────────────────────────────────


def test_tree_is_question_round_source_and_ids_are_stable(tmp_path):
    state = _state()
    state["sub_questions"] = [{"id": "q0", "question": state["question"],
                               "rounds": [{"round": 1, "status": "complete",
                                           "queries": ["q"],
                                           "records": state["records"]}]}]
    tree = workbench.tree(state, tmp_path)
    ids = {node["id"] for node in tree["nodes"]}
    assert {"root", "q0.r1", "q0.r1.s1"} <= ids
    assert tree["counts"]["rounds"] == 1


def test_node_evidence_names_what_is_missing_instead_of_inventing_it(tmp_path):
    evidence = workbench.node_evidence(tmp_path, _state(), "root")
    assert evidence["record"] is None
    assert "verification_result" in evidence["missing"]
    assert "trace" in evidence["missing"]


# ── routes ──────────────────────────────────────────────────────────────────


def test_plan_and_tree_routes_answer_with_schema(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    code, body = ux.h_research_plan({"question": "Does X reduce Y?",
                                     "category": "cardiology"})
    assert code == 200 and body["payload"]["plan"]["questions"]
    task = tmp_path / "t"
    task.mkdir()
    (task / "research_session.json").write_text(json.dumps(_state()))
    code, body = ux.h_research_tree({"task_id": "t"})
    assert code == 200
    assert body["payload"]["nodes"][0]["id"] == "root"


def test_steer_route_refuses_a_terminal_run(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    (task / "research_session.json").write_text(json.dumps({"phase": "completed"}))
    code, body = ux.h_research_steer({"task_id": "t", "instruction": "look left"})
    assert code == 409 and body["error"] == "not_running"


def test_final_output_route_prefers_an_html_deliverable(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    (task / "research_session.json").write_text(json.dumps({"phase": "completed"}))
    html = "<!doctype html><html><body><canvas></canvas></body></html>"
    (task / "final_output.html").write_text(html)
    code, body = ux.h_research_final_output({"task_id": "t"})
    assert code == 200
    payload = body["payload"]
    assert payload["kind"] == "html"
    assert payload["name"] == "final_output.html"
    assert "html" not in payload
    assert payload["bytes"] == len(html.encode())
    # A run that wrote an HTML deliverable may also have a text report. The
    # reader must be able to lead with the answer; the HTML stays available
    # through the GET route.
    assert "markdown" in payload
    assert payload["question"]
    status, served = ux.final_output_html_response("t")
    assert status == 200
    assert served.startswith(html.split("</body>")[0])
    assert "pf-final-height" in served
    assert served.endswith("</body></html>")


def test_final_output_route_falls_back_to_the_synthesis(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    (task / "research_session.json").write_text(json.dumps(_state()))
    report_mod.write_report(task, _state())
    code, body = ux.h_research_final_output({"task_id": "t"})
    assert code == 200
    payload = body["payload"]
    assert payload["kind"] == "text"
    assert payload["question"] == _state()["question"]
    assert payload["markdown"].startswith("# ")


def test_final_output_route_rejects_an_unknown_task(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    code, body = ux.h_research_final_output({"task_id": "missing"})
    assert code == 404


def test_workbench_final_output_is_sandboxed_resizable_and_transition_only():
    js = (CHECKOUT / "development" / "code" / "gui" / "frontend" / "research-workbench.js").read_text(encoding="utf-8")
    css = (CHECKOUT / "development" / "code" / "gui" / "frontend" / "style.css").read_text(encoding="utf-8")
    for token in ("pf-final-overlay", "pf-final-dialog", "pf-final-height",
                  "maybeAutoOpenFinal", "FINAL_TERMINAL", "/final-output",
                  "/final-output-html", "sandbox\", \"allow-scripts"):
        assert token in js
    assert "allow-same-origin" not in js
    assert "pf-final-locked" in js and "body.pf-final-open" not in css
    assert "resize: both" in css
    # Auto-open is a live-to-terminal transition, never a first paint.
    assert "if (!before || FINAL_TERMINAL[before]) { return; }" in js


def test_export_route_writes_inside_the_task_directory(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    (task / "research_session.json").write_text(json.dumps(_state()))
    code, body = ux.h_research_export({"task_id": "t", "format": "pdf"})
    assert code == 200
    assert (task / "report.pdf").read_bytes()[:8] == b"%PDF-1.4"


# ── MCP ─────────────────────────────────────────────────────────────────────


def test_mcp_lists_tools_and_refuses_an_unknown_one():
    import mcp_routes
    code, body = mcp_routes.h_mcp({"jsonrpc": "2.0", "id": 1,
                                   "method": "tools/list"})
    assert code == 200
    names = {row["name"] for row in body["result"]["tools"]}
    assert "research_run" in names and "research_stop" in names
    code, body = mcp_routes.h_mcp({"jsonrpc": "2.0", "id": 2,
                                   "method": "tools/call",
                                   "params": {"name": "nope", "arguments": {}}})
    assert body["error"]["code"] == -32601


def test_mcp_initialize_names_the_trust_boundary():
    import mcp_routes
    code, body = mcp_routes.h_mcp({"jsonrpc": "2.0", "id": 1,
                                   "method": "initialize"})
    assert code == 200
    text = body["result"]["instructions"]
    assert "loopback" in text.lower()


# ── MCP transports: SSE and stdio (GAP-UI-10) ───────────────────────────────


def _sse_answers(text):
    """Every JSON object carried by a `data:` line, in order."""
    rows = []
    for line in str(text or "").splitlines():
        if line.startswith("data: "):
            rows.append(json.loads(line[len("data: "):]))
    return rows


def test_mcp_lists_tools_over_sse():
    """The SSE response path is the HTTP handler's answer, framed."""
    import mcp_routes

    text = mcp_routes.mcp_sse_stream({"jsonrpc": "2.0", "id": 7,
                                      "method": "tools/list"})
    assert text.startswith("event: message\n"), text[:40]
    answers = _sse_answers(text)
    assert len(answers) == 1 and answers[0]["id"] == 7
    names = {row["name"] for row in answers[0]["result"]["tools"]}
    assert names == set(mcp_routes.TOOL_NAMES)


def test_mcp_sse_reports_an_unknown_method_and_a_bad_frame():
    import mcp_routes

    text = mcp_routes.mcp_sse_stream({"jsonrpc": "2.0", "id": 8,
                                      "method": "nope"})
    answer = _sse_answers(text)[0]
    assert answer["error"]["code"] == -32601
    # A body the transport cannot even route is still a JSON-RPC error frame.
    answer = _sse_answers(mcp_routes.mcp_sse_stream(None))[0]
    assert answer["error"]["code"] == -32600


def test_mcp_stdio_round_trip():
    """read line -> h_mcp -> write line, with the real loop."""
    import io

    import mcp_routes
    import mcp_stdio

    stdin = io.StringIO(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"}) + "\n"
        + "\n"  # a blank line is not a message
        + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}) + "\n"
        + "not json\n"
        + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
    stdout = io.StringIO()
    written = mcp_stdio.serve(stdin, stdout)
    lines = [json.loads(row) for row in stdout.getvalue().splitlines()]
    assert written == 3, "request, request and a parse error: %r" % (lines,)
    assert lines[0]["result"]["serverInfo"]["name"] == "peerforge-adverge-research"
    assert {row["name"] for row in lines[1]["result"]["tools"]} == set(
        mcp_routes.TOOL_NAMES)
    assert lines[2]["error"]["code"] == -32700
    # The notification produced no answer, so the parse error is the third line.
    assert len(lines) == 3


def test_mcp_stdio_script_is_a_real_entry_point():
    """The file a host spawns answers a message on its own stdout."""
    import subprocess
    import sys

    proc = subprocess.run(
        [sys.executable, str(ROOT / "gui/backend/mcp_stdio.py")],
        input=(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
               + "\n"),
        capture_output=True, text=True, cwd=str(ROOT), timeout=60)
    assert proc.returncode == 0, proc.stderr[-800:]
    answer = json.loads(proc.stdout.splitlines()[0])
    assert answer["id"] == 1
    assert "loopback" in answer["result"]["instructions"].lower()


def test_the_router_mounts_the_sse_transport_beside_post_mcp():
    import main
    import mcp_routes

    assert mcp_routes.SSE_PATH == "/mcp/sse"
    assert ("POST", "/mcp") in main._BY_PATH
    assert ("POST", "/mcp/sse") in main._BY_PATH
    # The GET half is answered as a stream before the request/response table,
    # exactly like the console's own event stream.
    source = (ROOT / "gui/backend/main.py").read_text(encoding="utf-8")
    assert "MCP_SSE_PATH" in source and "_stream_mcp_sse" in source
    assert "_send_sse" in source


def test_the_mcp_docs_state_the_three_transports():
    docs = (ROOT / "docs/research_workbench.md").read_text(encoding="utf-8")
    section = docs.split("## MCP", 1)[1]
    for word in ("HTTP", "SSE", "stdio"):
        assert word in section, word
    assert "mcp_stdio.py" in section


# ── citation-count signal (GAP-CITE-09) ────────────────────────────────────


def test_source_record_citation_count_defaults_to_none_never_zero():
    from adverge.retrieval.contract import SourceRecord

    record = SourceRecord(id="doi:10.1/x", retrieved_by="test")
    assert record.citation_count is None, "absent must stay None, not 0"
    assert record.authors == []
    assert SourceRecord(id="doi:10.1/y", retrieved_by="test",
                        citation_count=0).citation_count == 0
    with pytest.raises(ValueError):
        SourceRecord(id="doi:10.1/z", retrieved_by="test", citation_count=-1)


def _openalex_body(**extra):
    row = {"doi": "https://doi.org/10.1056/NEJMoa2032183",
           "display_name": "Semaglutide and cardiovascular outcomes",
           "primary_location": {"landing_page_url": "https://www.nejm.org/x"},
           "authorships": [{"author": {"display_name": "John Wilding"}},
                           {"author": {"display_name": "Rachel Batterham"}}],
           "referenced_works": [], "is_retracted": False,
           "abstract_inverted_index": {"Adults": [0], "improved": [1]}}
    row.update(extra)
    return json.dumps({"results": [row]}).encode()


def test_openalex_maps_cited_by_count_and_other_adapters_leave_it_none():
    from adverge.retrieval.adapters import CrossrefAdapter, OpenAlexAdapter

    openalex = OpenAlexAdapter({}, "general", {})
    records = openalex.parse(_openalex_body(cited_by_count=42))
    assert records[0].citation_count == 42
    assert records[0].authors == ["John Wilding", "Rachel Batterham"]
    assert openalex.parse(_openalex_body(cited_by_count=0))[0].citation_count == 0
    assert openalex.parse(_openalex_body())[0].citation_count is None

    crossref = CrossrefAdapter({}, "general", {})
    body = json.dumps({"message": {"items": [{
        "DOI": "10.1/cross", "title": ["A paper"], "type": "journal-article",
        "author": [{"given": "Ada", "family": "Lovelace"}]}]}}).encode()
    cross = crossref.parse(body)[0]
    assert cross.citation_count is None, "a provider that reports no count stays None"
    assert cross.authors == ["Ada Lovelace"]


def test_report_source_rows_carry_the_count_and_an_absent_one_stays_none():
    state = _state()
    state["records"][0]["citation_count"] = 31
    report = report_mod.build_report(state)
    assert report["sources"][0]["citation_count"] == 31
    state["records"][0].pop("citation_count")
    assert report_mod.build_report(state)["sources"][0]["citation_count"] is None


def test_the_evidence_drawer_prints_an_em_dash_for_an_absent_count():
    source = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    assert "research.workbench.fact.citations" in source
    assert "function citationText" in source
    assert '"\\u2014"' in source, "absent renders as an em dash, never 0"
    drawer = source.split("function renderEvidence", 1)[1]
    assert "citationText(sourceRow ? sourceRow.citation_count : null)" in drawer
    catalogue = (ROOT / "gui/frontend/i18n.js").read_text(encoding="utf-8")
    for locale in ("en", "fr"):
        assert '"research.workbench.fact.citations"' in catalogue
    en = catalogue.split("en: {", 1)[1].split("fr: {", 1)[0]
    fr = catalogue.split("fr: {", 1)[1]
    assert en.count('"research.workbench.fact.citations"') == 1
    assert fr.count('"research.workbench.fact.citations"') == 1


def test_merge_keeps_the_citation_count_and_authors_of_a_merged_source():
    from adverge.retrieval.contract import SourceRecord
    from adverge.retrieval.merge import merge

    base = dict(id="doi:10.1/x", title="A trial", retrieved_by="openalex",
                evidence_level=2)
    low, _ = merge([SourceRecord(**base)])
    assert low[0].citation_count is None and low[0].authors == []
    merged, conflicts = merge([
        SourceRecord(**dict(base, citation_count=7, authors=["A B"])),
        SourceRecord(**dict(base, retrieved_by="crossref", citation_count=12)),
    ])
    assert conflicts == []
    assert len(merged) == 1
    assert merged[0].citation_count == 12, "the reported max survives the merge"
    assert merged[0].authors == ["A B"]


# ── prefab paper cards (GAP-UI-05) ─────────────────────────────────────────


def test_cards_are_a_bounded_projection_with_no_raw_record_leak():
    state = _state()
    state["records"][0].update({
        "citation_count": 31,
        "authors": ["John Wilding", "Rachel Batterham"],
        "identifiers": {"doi": "10.1/x"},
    })
    report = report_mod.build_report(state)
    rows = report_mod.cards(report)
    assert len(rows) == 1
    assert set(rows[0]) == set(report_mod.CARD_KEYS)
    card = rows[0]
    assert card["title"] == "A trial"
    assert card["authors"] == ["John Wilding", "Rachel Batterham"]
    assert card["source"] == "pubmed"
    assert card["verification"] == "grounded"
    assert card["citation_count"] == 31
    assert card["url"] == "https://doi.org/10.1/x"
    for leaked in ("text", "sections", "identifiers", "abstract", "raw"):
        assert leaked not in card, leaked


def test_card_fields_and_the_list_are_bounded_and_a_bad_url_is_dropped():
    state = _state()
    state["records"][0].update({
        "title": "x" * 500,
        "authors": ["a" * 400] * 10,
        "url": "javascript:alert(1)",
        "citation_count": None,
    })
    report = report_mod.build_report(state)
    card = report_mod.cards(report)[0]
    assert len(card["title"]) <= 160
    assert len(card["authors"]) <= report_mod.MAX_CARD_AUTHORS
    assert all(len(name) <= 120 for name in card["authors"])
    assert card["url"] == "", "a non-http record URL is not a card link"
    assert card["citation_count"] is None
    assert len(report_mod.cards(report, limit=1000)) <= report_mod.MAX_CARDS


def test_the_cards_route_returns_the_projection_and_bounds_its_limit(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux

    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    state = _state()
    state["records"][0]["citation_count"] = 5
    (task / "research_session.json").write_text(json.dumps(state), encoding="utf-8")

    code, body = ux.h_research_cards({"task_id": "t", "limit": 5})
    assert code == 200
    payload = body["payload"]
    assert payload["count"] == len(payload["cards"]) == 1
    assert set(payload["cards"][0]) == set(report_mod.CARD_KEYS)
    assert payload["cards"][0]["citation_count"] == 5

    code, body = ux.h_research_cards({"task_id": "t", "limit": 9999})
    assert code == 400 and body["fields"] == ["limit"]

    # The same read is reachable through the report route's `format=cards`.
    code, body = ux.h_research_report({"task_id": "t", "format": "cards"})
    assert code == 200 and body["payload"]["cards"]
    # ...and the default report shape is unchanged.
    code, body = ux.h_research_report({"task_id": "t"})
    assert code == 200 and body["payload"]["report"]["claim_source_map"]


def test_the_workbench_reads_the_cards_route_and_renders_a_card():
    source = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    assert '"/cards"' in source
    assert "function renderPaperCard" in source
    assert "pf-paper-card" in source
    assert 'renderPaperCard(host, cardFor(claim, null))' in source
    assert "function cardFor" in source
    catalogue = (ROOT / "gui/frontend/i18n.js").read_text(encoding="utf-8")
    for key in ("research.workbench.card.authors",
                "research.workbench.card.verification"):
        assert '"%s"' % key in catalogue, key


# ── DOI -> open access, the frontend half (GAP-CITE-08) ────────────────────


def test_the_evidence_drawer_offers_the_open_access_resolver():
    source = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    assert '"/doi"' in source and "REFERENCES_API" in source
    assert "function doiOf" in source and "function resolveOpenAccess" in source
    assert "function renderOpenAccess" in source
    # Never a fabricated link: the anchor is built only from `result.oa_url`.
    assert 'link.href = result.oa_url' in source
    assert "doi\\.org" in source
    catalogue = (ROOT / "gui/frontend/i18n.js").read_text(encoding="utf-8")
    for key in ("research.workbench.oa.find", "research.workbench.oa.open",
                "research.workbench.oa.no_oa", "research.workbench.oa.unavailable",
                "research.workbench.oa.reason.email",
                "research.workbench.oa.reason.network"):
        assert '"%s"' % key in catalogue, key


# ── breadth parameter (GAP-STEER-10) ───────────────────────────────────────


def test_breadth_is_validated_against_the_one_to_n_vocabulary():
    assert plan_mod.DEFAULT_BREADTH == plan_mod.BREADTH_MAX == plan_mod.BREADTHS[-1]
    assert plan_mod.BREADTHS == tuple(range(1, plan_mod.BREADTH_MAX + 1))
    assert request_mod.normalize()["breadth"] == plan_mod.DEFAULT_BREADTH
    assert request_mod.normalize(breadth=2)["breadth"] == 2
    assert request_mod.normalize(breadth="3")["breadth"] == 3
    for bad in (0, plan_mod.BREADTH_MAX + 1, True, 2.5, "wide", -1):
        with pytest.raises(request_mod.RequestError) as err:
            request_mod.normalize(breadth=bad)
        assert err.value.field == "breadth", bad


def test_breadth_arrives_from_a_plan_answer_but_an_explicit_field_wins():
    plan = plan_mod.build_plan("Question", "general")
    assert request_mod.normalize(plan=plan)["breadth"] == plan_mod.DEFAULT_BREADTH
    plan["answers"]["breadth"] = 2
    assert request_mod.normalize(plan=plan)["breadth"] == 2
    assert request_mod.normalize(breadth=4, plan=plan)["breadth"] == 4


def test_the_request_record_round_trips_breadth_and_an_older_file_defaults(tmp_path):
    request_mod.write(tmp_path, breadth=2)
    assert request_mod.read(tmp_path)["breadth"] == 2
    (tmp_path / request_mod.REQUEST_NAME).write_text(
        json.dumps({"depth": "deep"}), encoding="utf-8")
    assert request_mod.read(tmp_path)["breadth"] == plan_mod.DEFAULT_BREADTH
    with pytest.raises(request_mod.RequestError) as err:
        request_mod.write(tmp_path, breadth=999)
    assert err.value.field == "breadth"


def test_the_plan_asks_a_breadth_question_with_a_bounded_default():
    plan = plan_mod.build_plan("Question", "general")
    rows = [row for row in plan["questions"] if row["id"] == "breadth"]
    assert len(rows) == 1, plan["questions"]
    assert rows[0]["default"] == plan_mod.DEFAULT_BREADTH
    assert [choice["value"] for choice in rows[0]["choices"]] == list(plan_mod.BREADTHS)
    assert rows[0]["why"]
    supplied = plan_mod.build_plan("Question", "general", breadth=2)
    assert "breadth" not in {row["id"] for row in supplied["questions"]}
    assert supplied["answers"]["breadth"] == 2
    assert plan_mod.validate_plan(supplied)["answers"]["breadth"] == 2
    with pytest.raises(plan_mod.PlanError) as err:
        plan_mod.validate_plan(dict(supplied, answers=dict(
            supplied["answers"], breadth=plan_mod.BREADTH_MAX + 1)))
    assert err.value.field == "breadth"


def test_compact_evidence_selects_the_relevant_late_passage():
    from adverge.retrieval import cli as retrieval_cli

    text = ("Unrelated preamble. " * 500) + (
        "Academic year | Minimum stipend GBP | Fee level GBP\n"
        "2026 to 2027 | 21,805 | 5,238\n")
    from adverge.retrieval.report import _query_keys
    snippet = retrieval_cli._compact_evidence(
        text, _query_keys("What is the UKRI minimum doctoral stipend for 2026/27?"),
        max_chars=500)
    assert "21,805" in snippet


def test_lead_query_does_not_drop_planned_questions():
    from adverge.retrieval import loop

    planned = ["q1", "q2", "q3"]
    merged = loop.merge_lead_query(planned, "lead")
    assert merged == ["lead", "q1", "q2", "q3"]
    assert loop.merge_lead_query(planned, "q2") == planned


def test_numbered_questions_become_separate_queries():
    from adverge.retrieval import loop

    queries = loop.plan_queries(
        "Answer these questions:\n"
        "1. What is UKRI's minimum doctoral stipend for 2026/27?\n"
        "2. What does the University of Manchester advertise for 2026/27?\n"
        "3. Does the UK Graduate Route require a minimum salary?\n"
        "Requirements: cite every source with a URL.\n")
    assert len(queries) == 3
    assert "UKRI" in queries[0]
    assert "Manchester" in queries[1]
    assert "Graduate Route" in queries[2]


def test_breadth_default_reproduces_todays_query_fan_out():
    from adverge.retrieval import loop

    today = [
        loop.plan_queries("Does semaglutide reduce major adverse cardiovascular "
                          "events in adults and children?"),
        loop._gap_queries([], loop.plan_queries("Q")),
        ["q%d" % index for index in range(plan_mod.BREADTH_MAX)],
        ["doi:10.1/x"],
    ]
    for queries in today:
        assert loop._cap_queries(queries, plan_mod.DEFAULT_BREADTH) == list(queries)
    # A smaller value narrows; no value can raise the existing ceiling.
    eight = ["q%d" % index for index in range(8)]
    assert loop._cap_queries(eight, 2) == ["q0", "q1"]
    assert loop._cap_queries(eight, plan_mod.BREADTH_MAX + 99) == eight
    assert loop._cap_queries(eight, 0) == ["q0"]


def test_the_loop_caps_each_round_at_the_breadth(tmp_path):
    from adverge.retrieval import loop

    calls = []
    registry = _FakeRegistry(["pubmed", "library"], calls)
    session = _session(tmp_path)
    session.state["breadth"] = 1
    config = {"retrieval": {"budget": {"round_wall_clock_seconds": 5,
                                       "session_cap_seconds": 10},
                            "fanout": 1, "fetch_concurrency": 1},
              "magero": {"enabled": False}}
    try:
        loop.run(session, config,
                 "Does semaglutide reduce MACE in adults and children?",
                 "general", registry=registry)
    finally:
        session.close()
    rows = [json.loads(line) for line in
            (tmp_path / "t-loop" / "retrieval_trace.jsonl").read_text().splitlines()
            if line.strip()]
    by_round = {}
    for row in rows:
        if row.get("adapter") in ("steer", "acquire", "loop"):
            continue
        by_round.setdefault(row.get("round"), set()).add(row.get("query_hash"))
    assert by_round, "the loop issued no round"
    for round_num, hashes in by_round.items():
        assert len(hashes) <= 1, (round_num, hashes)


def test_the_composer_carries_the_breadth_control_and_its_locale_keys():
    source = (ROOT / "gui/frontend/ask-composer.js").read_text(encoding="utf-8")
    assert "function mountBreadthControl" in source
    assert "var BREADTHS = [1, 2, 3, 4, 5, 6, 7, 8]" in source
    assert "var DEFAULT_BREADTH = 8" in source
    assert 'select.name = "breadth"' in source
    assert "breadth: options.breadth" in source
    assert '["depth", "breadth", "output_format", "run_mode"]' in source
    catalogue = (ROOT / "gui/frontend/i18n.js").read_text(encoding="utf-8")
    en = catalogue.split("en: {", 1)[1].split("fr: {", 1)[0]
    fr = catalogue.split("fr: {", 1)[1]
    for key in ("research.ask.breadth", "research.ask.breadth_hint"):
        assert '"%s"' % key in en, key
        assert '"%s"' % key in fr, key


# ── loop integration (no network) ───────────────────────────────────────────


class _FakeAdapter:
    def __init__(self, name, calls):
        self.name = name
        self.calls = calls
        self.rps = 1000.0

    def search(self, query):
        self.calls.append((self.name, query))
        from adverge.retrieval.contract import SourceRecord
        return [SourceRecord(
            id="doi:10.1/%s" % self.name, title="T " + self.name,
            url="https://example.org/" + self.name, retrieved_by=self.name,
            verdict="ok", text=("The %s result reduced the outcome by 20%% in adults. "
                                "The trial included 100 adults." % self.name))]


class _FakeRegistry:
    def __init__(self, active, calls):
        self._active = list(active)
        self._calls = calls
        self.weights = {}
        self._adapters = {name: _FakeAdapter(name, calls) for name in active}

    def active(self):
        return list(self._active)

    def disabled(self):
        return []

    def get(self, adapter_id):
        return self._adapters.get(adapter_id)

    def max_results_for(self, adapter_id):
        return 5

    def price_for(self, adapter_id):
        return 0.0

    def priced(self):
        return True

    def bucket(self, adapter_id):
        class _B:
            def acquire(self):
                return None
        return _B()


def _session(tmp_path, **kw):
    from adverge.retrieval.session import ResearchSession
    return ResearchSession("t-loop", tmp_path / "t-loop", 50, 10, 1.0, **kw)


def test_loop_applies_source_types_and_steering(tmp_path):
    from adverge.retrieval import loop
    calls = []
    registry = _FakeRegistry(["pubmed", "library"], calls)
    session = _session(tmp_path)
    session.state["source_types"] = ["biomedical"]
    steering.request(tmp_path / "t-loop", "focus on the 2024 trial")
    config = {"retrieval": {"budget": {"round_wall_clock_seconds": 5,
                                       "session_cap_seconds": 10},
                            "fanout": 1, "fetch_concurrency": 1},
              "magero": {"enabled": False}}
    try:
        summary = loop.run(session, config, "Does X reduce Y?", "general",
                           registry=registry)
    finally:
        session.close()
    adapters = {name for name, _ in calls}
    assert adapters == {"pubmed"}, adapters
    assert any("2024 trial" in query for _, query in calls)
    assert session.state["interventions"][0]["instruction"] == "focus on the 2024 trial"
    trace = (tmp_path / "t-loop" / "retrieval_trace.jsonl").read_text()
    assert '"adapter": "steer"' in trace
    assert summary["phase"] == "completed"


def test_loop_refuses_an_empty_source_selection(tmp_path):
    from adverge.retrieval import loop
    calls = []
    registry = _FakeRegistry(["pubmed"], calls)
    session = _session(tmp_path)
    session.state["source_types"] = ["library"]
    config = {"retrieval": {"budget": {"round_wall_clock_seconds": 5,
                                       "session_cap_seconds": 10}},
              "magero": {"enabled": False}}
    # `library` is the one allowed adapter and the fake registry does not carry
    # it: the run must halt with the field, not silently search pubmed.
    try:
        loop.run(session, config, "Q", "general", registry=registry)
    finally:
        session.close()
    assert session.state["phase"] == "halted"
    assert session.state["failure"] == "source_types_unavailable"
    assert calls == []


def test_auto_kill_halts_with_its_own_reason(tmp_path):
    from adverge.retrieval import loop
    import time as _time
    calls = []
    registry = _FakeRegistry(["pubmed"], calls)
    session = _session(tmp_path)
    session.state["run_mode"] = "auto_kill"
    session.state["last_progress_at"] = _time.time() - 100
    config = {"retrieval": {"budget": {"round_wall_clock_seconds": 5,
                                       "session_cap_seconds": 10,
                                       "auto_kill_seconds": 1}},
              "magero": {"enabled": False}}
    try:
        loop.run(session, config, "Q", "general", registry=registry)
    finally:
        session.close()
    assert session.state["phase"] == "halted"
    assert session.state["halted_reason"] == "auto_kill"
    assert calls == []


def test_pipeline_writes_a_report_for_a_completed_run(tmp_path, monkeypatch):
    import os
    from adverge.retrieval import pipeline_hook
    from adverge.retrieval import loop as loop_mod
    monkeypatch.chdir(tmp_path)
    (tmp_path / "tasks").mkdir()
    monkeypatch.setattr(loop_mod, "run", lambda session, config, q, c: (
        session.state.update({
            "phase": "completed", "records": _state()["records"],
            "ranked_ids": ["doi:10.1/x"], "refutation": "done"}),
        session.save(),
        {"phase": "completed", "records": 1})[2])
    summary = pipeline_hook.pre_generate(
        "t-report", "Does X reduce Y?", "general",
        {"retrieval": {"enabled": True,
                       "budget": {"max_requests_per_run": 5,
                                  "max_fetches_per_run": 1,
                                  "max_cost_usd": 1.0}}},
        force=True)
    research = summary["research"]
    assert research["report"]["claims"] >= 1
    task_dir = tmp_path / "tasks" / "t-report"
    assert (task_dir / "report.md").is_file()
    assert (task_dir / "verification_result.json").is_file()


# ── the console contract (static; rendering is the node harness's job) ─────


def test_index_carries_the_workbench_and_its_script():
    html = (ROOT / "gui/frontend/index.html").read_text(encoding="utf-8")
    assert 'data-role="workbench"' in html
    assert '<script src="research-workbench.js"></script>' in html
    assert 'data-role="ask-plan"' in html
    assert 'data-role="ask-inject"' in html
    assert 'name="source_types"' in html
    assert 'name="run_mode"' in html
    assert 'name="output_format"' in html


def test_workbench_reads_artifacts_and_never_opens_a_stream():
    source = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    assert '"/tree"' in source and '"/report"' in source and '"/evidence"' in source
    assert "EventSource" not in source
    assert "pf:research-state" in source


def test_research_panel_dispatches_the_structured_state():
    source = (ROOT / "gui/frontend/research-panel.js").read_text(encoding="utf-8")
    assert "pf:research-state" in source
    assert "CustomEvent" in source


def test_both_locales_carry_every_new_workbench_string():
    source = (ROOT / "gui/frontend/i18n.js").read_text(encoding="utf-8")
    en = source.split("en: {", 1)[1].split("fr: {", 1)[0]
    fr = source.split("fr: {", 1)[1]
    prefixes = tuple('"%s' % prefix for prefix in
                     ("research.workbench.", "research.source.", "research.depth.",
                      "research.output.", "research.run_mode."))
    keys = [line.split('"')[1] for line in en.splitlines()
            if line.strip().startswith(prefixes)]
    assert len(keys) >= 30
    for key in keys:
        assert '"%s"' % key in fr, "missing French string: %s" % key


def test_the_composer_controls_carry_the_locale_keys_they_need():
    """A locale switch translates `data-i18n`; a control without one stayed
    English beside French neighbours (measured in the browser, 2026-11-18)."""
    html = (ROOT / "gui/frontend/index.html").read_text(encoding="utf-8")
    panel = html.split('id="panel-research"', 1)[1].split("</section>", 1)[0]
    for key in ("research.ask.sources", "research.ask.depth",
                "research.ask.output", "research.ask.run_mode",
                "research.source.web", "research.source.user_documents",
                "research.depth.standard", "research.output.both",
                "research.run_mode.auto_kill"):
        assert 'data-i18n="%s"' % key in panel, key


def test_the_workbench_tabs_are_keyed_and_re_read_on_locale_change():
    source = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    assert 'setAttribute("data-tab"' in source
    assert "pf:locale" in source
    # The active tab is an identity, not the visible word.
    assert "button.textContent === " not in source


def test_the_composer_controls_do_not_escape_the_control_grammar():
    """Measured in the browser: the composer and the workbench tabs rendered at
    the body's 12.5 px while every other control in the console is 10.5 px.
    `font: inherit` resets the size that theme.css sets, so these rules may
    inherit the family but not the size."""
    css = (ROOT / "gui/frontend/style.css").read_text(encoding="utf-8")
    for selector in (".pf-ask textarea,\n.pf-ask select,\n.pf-ask input {",
                     ".pf-ask-submit,\n.pf-ask-stop {",
                     ".pf-workbench-tab {",
                     ".pf-research-refresh,\n.pf-research-rotate {"):
        block = css[css.index(selector):]
        block = block[:block.index("}")]
        assert "font: inherit;" not in block, (selector, block)


def test_workbench_css_is_a_three_column_grid_with_a_one_column_fallback():
    css = (ROOT / "gui/frontend/style.css").read_text(encoding="utf-8")
    assert ".pf-workbench-body { display: grid" in css
    assert "grid-template-columns: minmax(205px" in css
    assert "@media (max-width: 1100px)" in css


# ── measured fixes from the manual pass ────────────────────────────────────


def test_retrieved_html_is_rendered_as_visible_text(tmp_path):
    state = _state(text="<h4>Background</h4>Semaglutide reduced MACE by 20% in adults.")
    report = report_mod.build_report(state)
    assert report["claim_source_map"], report
    for claim in report["claim_source_map"]:
        assert "<" not in claim["text"] and ">" not in claim["text"]
        assert claim["span_basis"] == "sanitized_html"
        assert claim["source_text_sha256"]


def test_local_only_source_types_do_not_require_a_model_key():
    """A shelf run dispatches no provider; the key gate must be skipped."""
    source = (ROOT / "gui/backend/ask_routes.py").read_text(encoding="utf-8")
    assert 'local_only' in source
    assert 'set(source_types) <= {"library", "user_documents"}' in source
    assert 'if not local_only:' in source


def test_the_api_answer_is_not_cacheable():
    main = (ROOT / "gui/backend/main.py").read_text(encoding="utf-8")
    assert '"Cache-Control", "no-store"' in main
    panel = (ROOT / "gui/frontend/research-panel.js").read_text(encoding="utf-8")
    assert 'cache: "no-store"' in panel
    composer = (ROOT / "gui/frontend/ask-composer.js").read_text(encoding="utf-8")
    assert 'if (!opts.cache) { opts.cache = "no-store"; }' in composer


def test_the_composer_polls_the_task_it_started_not_the_latest_run():
    source = (ROOT / "gui/frontend/ask-composer.js").read_text(encoding="utf-8")
    follow = source.split("function follow(form, taskId)", 1)[1].split("function optionValues", 1)[0]
    assert 'method: "POST"' in follow
    assert "task_id: taskId" in follow
    assert 'phase === "absent" && Date.now() - startedAt < 5000' in follow
    assert "pf:research-refresh" in source


def test_the_workbench_meta_uses_a_singular_label_and_the_artifact_rows_are_pairs():
    source = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    assert "sourceTypeLabel" in source
    assert "pf-evidence-file-name" in source and "pf-evidence-file-size" in source


def test_the_sources_workspace_counts_what_it_renders_and_scrolls_in_place():
    source = (ROOT / "gui/frontend/sources-workspace.js").read_text(encoding="utf-8")
    assert "Math.min(rows.length, RENDER_CAP)" in source
    css = (ROOT / "gui/frontend/density.css").read_text(encoding="utf-8")
    assert ".pf-src-rows { display: flex; flex-direction: column; max-height: 58vh;" in css
    assert "overflow-y: auto" in css


def test_the_plan_version_is_incremented_once_by_the_server():
    composer = (ROOT / "gui/frontend/ask-composer.js").read_text(encoding="utf-8")
    assert "approved.version = (plan.version || 1) + 1" not in composer
    plan = plan_mod.build_plan("Question", "general")
    approved = plan_mod.validate_plan(plan)
    assert approved["version"] == plan["version"] + 1


def test_the_cli_child_merges_the_console_request_instead_of_erasing_it():
    source = (ROOT / "adverge/retrieval/cli.py").read_text(encoding="utf-8")
    block = source.split("def _run_task(", 1)[1].split("def _status_payload", 1)[0]
    assert "existing = _request.read" in block
    assert "if value is not None:" in block


# ── the console's own regressions, pinned ───────────────────────────────────


def test_both_locales_carry_every_workbench_label():
    """A label rendered from a literal is a string one locale never gets.

    The workbench wrote its count line, its table headers, its evidence fact
    labels and its activity prefixes in English beside translated neighbours;
    the keys below are the contract that it reads the catalogue instead.
    """
    import re

    source = (ROOT / "gui/frontend/i18n.js").read_text(encoding="utf-8")

    def table(name):
        start = source.index("\n    %s: {" % name)
        at = start + len("\n    %s: {" % name)
        depth = 1
        while depth:
            char = source[at]
            depth += 1 if char == "{" else (-1 if char == "}" else 0)
            at += 1
        return source[start:at]

    key = re.compile(r'"([^"\\]+)"\s*:')
    en = set(key.findall(table("en")))
    fr = set(key.findall(table("fr")))
    assert en == fr, "the two locales must carry the same key set"
    needed = {
        "research.workbench.counts",
        "research.workbench.th.claim", "research.workbench.th.source",
        "research.workbench.th.evidence", "research.workbench.th.retracted",
        "research.workbench.th.verification",
        "research.workbench.fact.source", "research.workbench.fact.source_id",
        "research.workbench.fact.section", "research.workbench.fact.span",
        "research.workbench.fact.context",
        "research.workbench.record", "research.workbench.run_mode_changed",
        "research.workbench.steer", "research.workbench.round",
        "research.workbench.abstract_only", "research.workbench.tree_hint",
    }
    assert needed <= en


def test_the_workbench_renders_no_untranslated_english_sentence():
    source = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    # These are concatenations, not t() fallbacks: the second argument of t() is
    # allowed to be an English literal, a string built outside the catalogue is not.
    for literal in ('" claims · "', '"run mode "', '"steer: "', '"record "',
                    '["Claim", "Source"'):
        assert literal not in source, "%s is a literal one locale cannot translate" % literal
    for key in ("research.workbench.fact.source_id", "research.workbench.th.claim"):
        assert '"%s"' % key in source


def test_the_tree_moves_with_the_arrow_keys_it_advertises():
    """Roving tabindex makes one row Tab-reachable; the arrows reach the rest."""
    source = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    handler = source.split('item.addEventListener("keydown"', 1)[1].split("list.appendChild(item)", 1)[0]
    for key in ("ArrowDown", "ArrowUp", "Home", "End"):
        assert key in handler, "the tree handler does not handle %s" % key
    assert "focusNode(target)" in handler
    assert "research.workbench.tree_hint" in source


def test_the_workbench_exports_live_state_not_a_load_time_snapshot():
    source = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    api = source.split("global.AdvergeResearchWorkbench = {", 1)[1]
    assert "get state() { return state; }" in api
    assert "state: state," not in api


def test_a_frame_arriving_during_a_read_is_not_swallowed():
    """The stamp is stored after a successful read, and the frame is re-checked."""
    source = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    block = source.split("function refresh(force", 1)[1].split("function onState", 1)[0]
    before_read = block.split("pending = true;", 1)[0]
    assert "stamp = nextStamp;" not in before_read
    assert "stamp = nextStamp;" in block
    assert "if (stampOf(state) !== stamp) { refresh(false); }" in block


def test_a_live_run_is_not_given_a_report_it_did_not_write(tmp_path):
    """The loop writes the report; a reader does not author one mid-run.

    Measured 2026-11-18: opening the workbench during `acquiring` built a
    report out of the records the run was still assessing, and the loop's own
    report replaced it minutes later. Two reports for one run, and the first is
    the one the reader had already believed.
    """
    task = tmp_path / "task"
    task.mkdir()
    state = {"phase": "acquiring", "records": [], "output_format": "prose"}
    (task / "research_session.json").write_text(json.dumps(state), encoding="utf-8")
    assert report_mod.ensure_report(task) is None
    assert not (task / "report.json").exists(), "a live run must not gain a report"

    state["phase"] = "completed"
    (task / "research_session.json").write_text(json.dumps(state), encoding="utf-8")
    built = report_mod.ensure_report(task)
    assert built is not None
    assert (task / "report.json").exists(), "a terminal run backfills its report"


def test_the_mcp_docstring_counts_the_tools_the_router_dispatches():
    """Two counted claims, both checkable, both stale at different times.

    The module docstring said "Seven tools" after the eighth was added, and the
    `initialize` result typed the version as a literal that stayed behind while
    the package moved. The count is measured against `TOOL_NAMES` — the table
    the handler dispatches from — and the version against the constant the build
    stamps, so neither can drift again without failing here.
    """
    import re

    import mcp_routes
    from adverge.retrieval.version import VERSION

    words = {"six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
    stated = re.search(r"\* (\w+) tools, each returning", mcp_routes.__doc__ or "")
    assert stated, "the MCP docstring no longer states a tool count"
    assert words[stated.group(1).lower()] == len(mcp_routes.TOOL_NAMES), (
        stated.group(0), len(mcp_routes.TOOL_NAMES))
    assert mcp_routes.PACKAGE_VERSION == VERSION, (
        mcp_routes.PACKAGE_VERSION, VERSION)
    source = (ROOT / "gui/backend/mcp_routes.py").read_text(encoding="utf-8")
    assert '"version": "9.' not in source, (
        "the MCP version is typed again instead of imported from version.py")
