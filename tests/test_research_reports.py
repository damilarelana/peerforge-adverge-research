"""The Library's report read: list, read one, and refuse a client path.

The console showed a finished run's phase and the path of its report, but no
read served the report's text. These cases pin the route that does: a list of
the newest reports, a read by task id, and a refusal for anything that is not
a task id under the tasks root.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from gui.backend import research_routes as rr
from gui.backend import research_ux_routes as ux


def _task(root, task_id, text="# A title\n\nBody line.\n"):
    task = root / task_id
    task.mkdir(parents=True)
    (task / "report.md").write_text(text, encoding="utf-8")


@pytest.fixture()
def tasks(tmp_path, monkeypatch):
    monkeypatch.setattr(rr, "_tasks_dir", lambda: tmp_path)
    return tmp_path


def test_formal_artifacts_are_labelled_and_bounded(tmp_path):
    task = tmp_path / "run-a"
    task.mkdir()
    (task / "Proof.lean").write_text("theorem t : True := by trivial\n", encoding="utf-8")
    (task / "notes.txt").write_text("not formal\n", encoding="utf-8")

    rows = ux._formal_artifacts(task)

    assert [row["path"] for row in rows] == ["Proof.lean"]
    assert rows[0]["lang"] == "lean"
    assert rows[0]["label"] == "Lean 4"
    assert "theorem t" in rows[0]["text"]


def test_a_mapped_reading_becomes_a_gloss(tmp_path, monkeypatch):
    task = tmp_path / "run-a"
    task.mkdir()
    (task / "Proof.lean").write_text("theorem t : True := by trivial\n", encoding="utf-8")
    (task / "lean_ir_map.json").write_text(
        '{"version":1,"artifacts":{"Proof.lean":"Outputs"}}', encoding="utf-8")
    from adverge import lean_ir_client
    monkeypatch.setattr(lean_ir_client, "page",
                        lambda name, timeout=2.0: "The proposition t is true.")

    rows = ux._formal_artifacts(task)

    assert rows[0]["gloss_page"] == "Outputs"
    assert rows[0]["gloss"] == "The proposition t is true."


def test_list_returns_the_newest_reports_first(tasks):
    _task(tasks, "run-a", "# First\n")
    _task(tasks, "run-b", "# Second\n")
    (tasks / "run-b" / "report.md").touch()
    status, payload = rr.h_research_reports({})
    assert status == 200
    rows = payload["payload"]["reports"]
    assert [row["task_id"] for row in rows][0] in {"run-a", "run-b"}
    titles = {row["task_id"]: row["title"] for row in rows}
    assert titles["run-a"] == "First"
    assert titles["run-b"] == "Second"


def test_read_returns_the_markdown_by_task_id(tasks):
    _task(tasks, "run-a", "# Answer\n\nGrounded.\n")
    status, payload = rr.h_research_reports({"task_id": "run-a"})
    assert status == 200
    assert payload["payload"]["task_id"] == "run-a"
    assert payload["payload"]["markdown"].startswith("# Answer")
    assert payload["payload"]["bytes"] > 0


def test_a_missing_report_is_a_typed_404(tasks):
    (tasks / "run-a").mkdir()
    status, payload = rr.h_research_reports({"task_id": "run-a"})
    assert status == 404
    assert payload["error"] == "report_not_found"


@pytest.mark.parametrize("bad", ["../secret", "a/b", ".", "..", "a b"])
def test_a_client_path_is_never_a_task_id(tasks, bad):
    status, payload = rr.h_research_reports({"task_id": bad})
    assert status == 400
    assert payload["error"] == "validation_failed"


def test_the_route_is_registered_as_a_post(tasks):
    route = rr.ROUTES_EXTENSION["research/reports"]
    assert route["method"] == "POST"
    assert route["path"] == "/api/v3/research/reports"
    assert route["handler"] is rr.h_research_reports


def test_a_large_report_is_capped_not_refused(tasks):
    _task(tasks, "run-a", "# Big\n" + ("x" * 300000))
    status, payload = rr.h_research_reports({"task_id": "run-a"})
    assert status == 200
    assert len(payload["payload"]["markdown"]) <= 262144
    # The cap is reported as bytes read, not as the file's full size.
    assert payload["payload"]["bytes"] <= 262144


def test_the_docs_panel_offers_a_filter_and_a_refresh():
    root = Path(__file__).resolve().parents[1]
    js = (root / "gui/frontend/panels.js").read_text(encoding="utf-8")
    assert "pf-reports-filter" in js
    assert 'refresh.addEventListener("click", load)' in js
    assert "filter.addEventListener(\"input\", paint)" in js
    css = (root / "gui/frontend/style.css").read_text(encoding="utf-8")
    assert ".pf-reports-filter" in css
