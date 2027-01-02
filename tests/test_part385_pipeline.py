"""PART 385 — the pipeline spine, the scope review and the citation pass."""
from __future__ import annotations

import json
import sys
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "development" / "code" / "gui" / "backend"))

from adverge.retrieval import literature, progress, prompt_optimizer  # noqa: E402
from adverge.retrieval.session import ResearchSession  # noqa: E402


def _round(number, queries=("q",), records=None, contradicts=False):
    return {"round": number, "status": "complete", "queries": list(queries),
            "records": records or [], "contradicts": contradicts}


def _state(phase="searching", stage="literature_review", **extra):
    state = {
        "phase": phase,
        "stage": stage,
        "question": "Does X reduce Y?",
        "plan": {"version": 1, "approved": True, "defaults_used": True,
                 "questions": [{"id": "depth"}],
                 "answers": {"scope": "Does X reduce Y?", "depth": "standard"}},
        "plan_version": 1,
        "sub_questions": [{"id": "q0", "rounds": []}],
        "records": [],
        "refutation": "not_run",
        "source_types": ["academic"],
        "started_at": 100.0,
        "updated_at": 200.0,
    }
    state.update(extra)
    return state


def _write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value), encoding="utf-8")


def _statuses(pipeline):
    return {row["id"]: row["status"] for row in pipeline["stages"]}


def test_a_live_literature_run_has_one_running_stage_and_no_invented_artifacts(tmp_path):
    state = _state()
    state["sub_questions"][0]["rounds"] = [_round(1, records=[{"retrieved_at": 120.0}])]
    pipeline = progress.derive(tmp_path, state)
    statuses = _statuses(pipeline)
    assert statuses["prompt"] == "complete"
    assert statuses["literature_review"] == "running"
    assert statuses["prompt_optimization"] == "inactive"
    assert [row["id"] for row in pipeline["stages"] if row["status"] == "running"] == [
        "literature_review"]
    assert pipeline["current"] == "literature_review"


def test_a_completed_run_marks_only_missing_artifacts_unrecorded(tmp_path):
    state = _state(phase="completed", stage="report",
                   refutation="done_no_contrary")
    records = [{"id": "doi:10.1/x", "verdict": "ok", "retrieved_by": "pubmed",
                "title": "A trial", "sections": {"results": "X reduced Y."},
                "retrieved_at": 130.0}]
    state["sub_questions"][0]["rounds"] = [
        _round(1, records=records), _round(2, records=records),
        _round(3, records=records)]
    state["records"] = records
    _write_json(tmp_path / "report.json", {
        "generated_at": 140.0,
        "counts": {"claims": 1, "sources_cited": 1, "grounded": 1,
                   "contradicted": 0, "unverified": 0},
        "gaps": []})
    _write_json(tmp_path / "verification_result.json", {
        "generated_at": 140.0,
        "counts": {"grounded": 1, "contradicted": 0, "unverified": 0}})
    pipeline = progress.derive(tmp_path, state)
    statuses = _statuses(pipeline)
    assert statuses["prompt_optimization"] == "unrecorded"
    assert {key: value for key, value in statuses.items()
            if key != "prompt_optimization"} == {
        "prompt": "complete", "literature_review": "complete",
        "refutation": "complete", "evidence_assessment": "complete",
        "synthesis": "complete", "verification": "complete",
        "report": "complete"}


def test_a_halted_search_marks_the_stage_that_failed(tmp_path):
    state = _state(phase="halted", stage="literature_review",
                   halted_reason="no_viable_path")
    pipeline = progress.derive(tmp_path, state)
    statuses = _statuses(pipeline)
    assert statuses["prompt"] == "complete"
    assert statuses["literature_review"] == "failed"
    assert statuses["refutation"] == "inactive"


def test_an_operator_stop_is_stopped_not_a_source_failure(tmp_path):
    state = _state(phase="halted", stage="synthesis",
                   halted_reason="operator_stop")
    statuses = _statuses(progress.derive(tmp_path, state))
    assert statuses["prompt"] == "complete"
    assert statuses["synthesis"] == "stopped"
    assert "failed" not in statuses.values()


def test_trace_events_are_mapped_to_the_stage_that_issued_them(tmp_path):
    trace = [
        {"ts": 101.0, "round": 1, "adapter": "pubmed", "verdict": "ok",
         "latency_ms": 12, "cached": False, "bytes": 10},
        {"ts": 102.0, "round": 3, "adapter": "pubmed", "verdict": "empty",
         "latency_ms": 4, "cached": True, "bytes": 0},
    ]
    (tmp_path / "retrieval_trace.jsonl").write_text(
        "\n".join(json.dumps(row) for row in trace) + "\n", encoding="utf-8")
    state = _state()
    pipeline = progress.derive(tmp_path, state)
    stages = [row["stage"] for row in pipeline["events"] if row["source"] == "trace"]
    assert stages == ["literature_review", "refutation"]
    assert pipeline["metrics"]["requests"] == 2
    assert pipeline["metrics"]["cache_hits"] == 1
    # `empty` is a successful call that found nothing: a warning in the log,
    # not an error in the metric strip.
    assert pipeline["metrics"]["errors"] == 0
    assert [row["level"] for row in pipeline["events"]
            if row["source"] == "trace"] == ["ok", "warn"]


def test_an_empty_console_has_eight_grey_stages_and_no_events():
    pipeline = progress.empty()
    assert [row["status"] for row in pipeline["stages"]] == ["inactive"] * 8
    assert pipeline["events"] == []


def test_scope_review_counts_what_it_read_and_recommends_deep_for_abstracts_only():
    records = [
        {"id": "1", "verdict": "ok", "retrieved_by": "pubmed", "title":
         "Vitamin D reduced mortality in adults", "text": "Vitamin D reduced mortality.",
         "citation_count": 12},
        {"id": "2", "verdict": "ok", "retrieved_by": "pubmed", "title":
         "Vitamin D mortality trial", "text": "Mortality was reduced.",
         "citation_count": 3},
    ]
    review = prompt_optimizer.optimize("Does vitamin D reduce mortality?", {}, records)
    assert review["source_counts"] == {
        "ok": 2, "full_text": 2, "abstract_only": 0, "retracted": 0,
        "citation_counts": 2, "adapters": 1}
    assert "reduced" in review["focus_terms"]
    assert "vitamin" not in review["focus_terms"]
    assert review["recommended_depth"] == "deep"
    assert "single_adapter" in review["unresolved"]


def test_scope_review_accepts_the_loops_source_records():
    from adverge.retrieval.contract import SourceRecord

    record = SourceRecord(id="1", retrieved_by="pubmed", retrieved_at=1.0,
                          verdict="ok", title="Vitamin D reduced mortality",
                          text="Vitamin D reduced mortality.")
    review = prompt_optimizer.optimize("Does vitamin D reduce mortality?", {}, [record])
    assert review["source_counts"]["ok"] == 1
    assert review["status"] == "completed"


def test_scope_review_is_written_atomically_and_reads_back(tmp_path):
    review = prompt_optimizer.optimize("Q", {"answers": {"scope": "Q"}}, [])
    path = prompt_optimizer.write(tmp_path, review)
    assert path.name == "prompt_optimization.json"
    assert prompt_optimizer.load(tmp_path)["status"] == "insufficient_evidence"


def test_citation_contexts_are_off_by_default_and_explain_why(tmp_path):
    result = literature.enrich(tmp_path, [{"id": "doi:10.1/x", "verdict": "ok"}], {})
    assert result["status"] == "disabled"
    assert result["reason"] == "configuration"
    assert not (tmp_path / "citation_graph.json").exists()


def test_citation_contexts_accept_the_loops_source_records(tmp_path, monkeypatch):
    from adverge.references import s2_client
    from adverge.retrieval.contract import SourceRecord

    seen = {}

    def fake(records, config, max_papers=2, opener=None):
        seen["rows"] = list(records)
        return {"schema_version": 1, "generated_at": 50.0,
                "provider": "semantic_scholar", "papers": {}, "skipped": []}

    monkeypatch.setattr(s2_client, "citation_graph_for_records", fake)
    config = {"retrieval": {"literature": {"citation_graph": True}}}
    record = SourceRecord(id="doi:10.1/x", retrieved_by="pubmed",
                          retrieved_at=1.0, verdict="ok")
    result = literature.enrich(tmp_path, [record], config)
    assert result["status"] == "skipped"
    assert len(seen["rows"]) == 1


def test_citation_contexts_are_written_when_configured(tmp_path, monkeypatch):
    from adverge.references import s2_client

    def fake(records, config, max_papers=2, opener=None):
        return {
            "schema_version": 1,
            "generated_at": 50.0,
            "provider": "semantic_scholar",
            "papers": {
                "doi:10.1/x": {
                    "status": "ok", "citing_status": "ok",
                    "citing_contexts": [{"paper_id": "p", "contexts": ["supports"]}],
                },
            },
            "skipped": [],
        }

    monkeypatch.setattr(s2_client, "citation_graph_for_records", fake)
    config = {"retrieval": {"literature": {"citation_graph": True}}}
    result = literature.enrich(tmp_path, [{"id": "doi:10.1/x", "verdict": "ok"}], config)
    assert result["status"] == "measured"
    assert result["checked"] == 1
    assert result["citing_contexts"] == 1
    assert (tmp_path / "citation_graph.json").is_file()


def test_the_session_records_the_stage_and_refuses_an_unknown_one(tmp_path):
    session = ResearchSession("t385", tmp_path, max_requests=1, max_fetches=1,
                              max_usd=0.0)
    try:
        assert session.state["stage"] == "prompt"
        session.set_stage("literature_review")
        assert json.loads((tmp_path / "research_session.json").read_text())[
            "stage"] == "literature_review"
        try:
            session.set_stage("invented")
        except ValueError as exc:
            assert "invented" in str(exc)
        else:  # pragma: no cover - a missing refusal is the failure
            raise AssertionError("an unknown stage was accepted")
    finally:
        session.close()


def test_the_status_route_publishes_the_pipeline(tmp_path, monkeypatch):
    import research_routes

    tasks = tmp_path / "tasks"
    task = tasks / "t385"
    task.mkdir(parents=True)
    session = {
        "task_id": "t385", "phase": "completed", "stage": "report",
        "question": "Does X reduce Y?",
        "plan": {"approved": True, "version": 1, "questions": [],
                 "answers": {"scope": "Does X reduce Y?"}},
        "sub_questions": [{"rounds": [_round(1)]}],
        "records": [{"id": "doi:10.1/x", "verdict": "ok",
                     "retrieved_by": "pubmed", "title": "T",
                     "retrieved_at": 10.0}],
        "refutation": "done", "started_at": 1.0, "updated_at": 20.0,
    }
    _write_json(task / "research_session.json", session)
    _write_json(task / "report.json", {"generated_at": 20.0,
                                       "counts": {"claims": 1}})
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tasks)
    status, payload = research_routes.h_research_status({"task_id": "t385"})
    assert status == 200
    body = payload["payload"]
    assert body["pipeline"]["current"] == "report"
    assert body["pipeline"]["metrics"]["requests"] == 0
    assert [row["id"] for row in body["pipeline"]["stages"]] == list(
        progress.STAGE_IDS)


def test_the_status_route_answers_an_empty_pipeline_with_no_session(tmp_path, monkeypatch):
    import research_routes

    tasks = tmp_path / "tasks"
    tasks.mkdir()
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tasks)
    status, payload = research_routes.h_research_status({})
    assert status == 200
    body = payload["payload"]
    assert body["phase"] == "absent"
    assert [row["status"] for row in body["pipeline"]["stages"]] == [
        "inactive"] * 8
