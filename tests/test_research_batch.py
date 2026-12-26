"""W5 research adapter: independent questions through the integral BatchRunner.

These tests replace the deep-research loop with a fake ``pre_generate`` so the
batch contract is exercised without a model call: one scope per item/attempt,
accepted reports aggregated, a halted question retried then quarantined, and
the capability row measured from the real layer.
"""
from __future__ import annotations

import json
from adverge.modes import swarm_batch as batch_mode
from adverge.orchestration import capabilities


def _fake_questions(tmp_path, monkeypatch, outcomes):
    """Patch tasks_root + pre_generate; return the calls it received."""
    root = tmp_path / "tasks"
    root.mkdir(parents=True, exist_ok=True)
    calls = []

    def fake_pre_generate(task_id, question, category, config, *, force,
                          options=None):
        calls.append({"task_id": task_id, "question": question,
                      "category": category, "force": force,
                      "options": dict(options or {})})
        outcome = outcomes.get(task_id, True)
        phase = "completed" if outcome else "halted"
        report = root / task_id / "report.md"
        if outcome:
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text("# %s\n" % question, encoding="utf-8")
        return {"research": {
            "phase": phase,
            "halted_reason": None if outcome else "no_viable_path",
            "report": {"path": str(report)} if outcome else {},
        }}

    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: root)
    monkeypatch.setattr("adverge.retrieval.pipeline_hook.pre_generate",
                        fake_pre_generate)
    return root, calls


def test_parse_questions_reads_headings_bullets_and_paragraphs():
    assert batch_mode.parse_questions("# One\n\n# Two\n") == ["One", "Two"]
    assert batch_mode.parse_questions("- One?\n2. Two?\n") == ["One?", "Two?"]
    assert batch_mode.parse_questions("One?\n\nTwo?\n") == ["One?", "Two?"]
    # A title heading above the list is not a question.
    assert batch_mode.parse_questions("# Batch\n- One?\n- Two?\n") == [
        "One?", "Two?"]
    assert batch_mode.parse_questions("  \n") == []


def test_each_question_runs_in_its_own_scope_and_report(tmp_path, monkeypatch):
    root, calls = _fake_questions(tmp_path, monkeypatch, {})
    result = batch_mode.run_swarm_batch(
        "batch1", "- Does A hold?\n- Does B hold?\n",
        {"mode": "swarm_solo"},
        {"category": "general", "source_types": ["library"]})

    assert result["status"] == "completed"
    assert result["question_count"] == 2 and result["completed"] == 2
    assert result["batch"]["artifacts"] == [
        str(root / "batch1_q001" / "report.md"),
        str(root / "batch1_q002" / "report.md")]
    assert [row["question"] for row in result["questions"]] == [
        "Does A hold?", "Does B hold?"]
    assert all(call["force"] is True for call in calls)
    assert all(call["options"]["mode"] == "swarm_solo" for call in calls)
    assert all(call["options"]["source_types"] == ["library"] for call in calls)
    for index in (1, 2):
        scope = next((tmp_path / "tasks" / "batch1" / "items" /
                      ("%03d" % index) / "invocations").iterdir())
        summary = json.loads((scope / "summary.json").read_text(encoding="utf-8"))
        assert summary["ok"] is True
    assert (tmp_path / "tasks" / "batch1" / "final" /
            "batch_report.json").exists()


def test_a_halted_question_is_retried_then_quarantined(tmp_path, monkeypatch):
    _root, calls = _fake_questions(
        tmp_path, monkeypatch, {"batch1_q002": False})
    result = batch_mode.run_swarm_batch(
        "batch1", ["One?", "Two?"], {"mode": "swarm_solo"})

    assert result["status"] == "completed_with_failures"
    assert result["partial"] is True
    assert [row["status"] for row in result["questions"]] == [
        "completed", "quarantined"]
    assert [call["task_id"] for call in calls] == [
        "batch1_q001", "batch1_q002", "batch1_q002"]
    scopes = sorted((tmp_path / "tasks" / "batch1" / "items" / "002" /
                     "invocations").iterdir())
    assert len(scopes) == 2
    assert all((scope / "handoff.json").exists() for scope in scopes)


def test_an_empty_batch_is_an_error_without_a_runner(tmp_path, monkeypatch):
    _root, calls = _fake_questions(tmp_path, monkeypatch, {})
    result = batch_mode.run_swarm_batch("batch1", "   ", {"mode": "swarm_solo"})

    assert result["status"] == "error"
    assert result["error"] == "No research questions found in the batch input"
    assert calls == []


def test_the_capability_is_available_and_integral():
    row = capabilities.row("batch")
    assert row["available"] is True
    assert row["integral"] is True
    assert row["entry"] == "adverge.modes.swarm_batch:run_swarm_batch"
    assert "BatchRunner" in row["reason"]


def test_each_item_records_its_own_work_kind(tmp_path, monkeypatch):
    """A mixed batch is not silently one kind of work.

    Each question is a child unit of the batch workflow: the classifier records
    what it is (review vs creative writing vs general) beside the row, for the
    operator and for any later pattern choice.
    """
    _root, _calls = _fake_questions(tmp_path, monkeypatch, {})
    questions = ("- Please review this draft: check the evidence and the argument.\n"
                 "- Write a short story from a premise with a consequential choice.\n"
                 "- What should we investigate next?\n")
    result = batch_mode.run_swarm_batch(
        "batch-kinds", questions, {"mode": "swarm_solo"},
        {"category": "general"})
    kinds = [row["work_kind"] for row in result["questions"]]
    assert kinds == ["review", "creative_writing", "general"]
    assert [row["pattern"] for row in result["questions"]] == [
        "review_a_draft", "write_a_story", "general"]
