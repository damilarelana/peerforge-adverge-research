"""Regression coverage for the remaining output/UI issues after the 2026-12-31 closeout."""
from __future__ import annotations

import argparse
import json
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

from adverge.observability.run_record import find_tasks_root
from adverge.paper import readiness
from adverge.retrieval import cli, report, request


def _culture_state():
    return {
        "task_id": "culture-1",
        "question": "Cosmic Garou versus Kaido ... who wins",
        "phase": "completed",
        "refutation": "done",
        "source_types": ["web"],
        "query_understanding": {"domain": "culture"},
        "records": [{
            "id": "web:1",
            "title": "Garou VS Kaidou",
            "url": "https://vsbattles.com/threads/garou-vs-kaidou.138427/page-16",
            "retrieved_by": "deepseek_search",
            "verdict": "ok",
            "authority": 2,
            "evidence_level": 0,
            "text": ("Garou from One-Punch Man fights Kaido from One Piece in "
                     "this anime matchup comparison."),
        }],
        "ranked_ids": ["web:1"],
        "synthesis": {"status": "fallback"},
    }


def test_tasks_root_uses_the_launcher_persistent_override(tmp_path, monkeypatch):
    tasks = tmp_path / "state" / "tasks"
    monkeypatch.setenv("ADVERGE_TASKS_DIR", str(tasks))
    assert find_tasks_root(tmp_path / "somewhere" / "else") == tasks


def test_cli_console_submission_preserves_auto_source_default(monkeypatch):
    monkeypatch.setenv("PEERFORGE_CONSOLE_URL", "http://127.0.0.1:8593")
    monkeypatch.setenv("PEERFORGE_CONSOLE_WAIT", "5")
    calls = []

    def fake_post(url, body, timeout=10.0):
        calls.append((url, body))
        if url.endswith("/research/ask"):
            return {"status": 202, "payload": {
                "task_id": "task-1", "task_dir": "/var/lib/peerforge/tasks/task-1"}}
        return {"status": 200, "payload": {
            "phase": "completed", "session": "task-1",
            "mode": "swarm_convergence", "report_available": True}}

    monkeypatch.setattr(cli, "_post", fake_post)
    options = request.normalize(mode="swarm_convergence")
    result = cli._run_via_console(
        "Cosmic Garou versus Kaido ... who wins", SimpleNamespace(), options)
    assert result["via_console"] is True
    assert result["task_id"] == "task-1"
    assert result["task_dir"] == "/var/lib/peerforge/tasks/task-1"
    ask = calls[0][1]
    assert "source_types" not in ask, "an omitted selection must stay auto-routed"
    assert ask["mode"] == "swarm_convergence"


def test_cli_console_submission_keeps_an_explicit_source_selection(monkeypatch):
    monkeypatch.setenv("PEERFORGE_CONSOLE_URL", "http://127.0.0.1:8593")
    monkeypatch.setenv("PEERFORGE_CONSOLE_WAIT", "5")
    calls = []

    def fake_post(url, body, timeout=10.0):
        calls.append((url, body))
        if url.endswith("/research/ask"):
            return {"status": 202, "payload": {"task_id": "task-2"}}
        return {"status": 200, "payload": {"phase": "completed", "session": "task-2"}}

    monkeypatch.setattr(cli, "_post", fake_post)
    options = request.normalize(source_types=["web"])
    cli._run_via_console("q", SimpleNamespace(), options)
    assert calls[0][1]["source_types"] == ["web"]


def test_cli_console_submission_falls_back_when_unreachable(monkeypatch):
    monkeypatch.setenv("PEERFORGE_CONSOLE_URL", "http://127.0.0.1:8593")

    def fail(*a, **k):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(cli, "_post", fail)
    assert cli._run_via_console(
        "q", SimpleNamespace(), request.normalize()) is None


def test_culture_gap_is_not_medical_and_forum_sources_are_labelled(tmp_path):
    built = report.write_report(tmp_path, _culture_state(), "prose")
    gap = next(row for row in built["gaps"] if row["id"] == "no_high_evidence")
    assert "systematic review" not in gap["text"]
    assert "peer-reviewed" in gap["text"]
    assert built["sources"][0]["source_kind"] == "community forum"
    assert "community forum" in built["markdown"]
    assert "systematic review, trial, cohort" not in built["markdown"]


def test_grouped_single_source_gap_names_every_claim(tmp_path):
    built = report.write_report(tmp_path, _culture_state(), "prose")
    built["research_gaps"] = [
        {"id": "single_source_claim", "text": "Claim c0001 has no corroborating source.",
         "claim_ids": ["c0001"], "source_ids": ["web:1"]},
        {"id": "single_source_claim", "text": "Claim c0002 has no corroborating source.",
         "claim_ids": ["c0002"], "source_ids": ["web:1"]},
    ]
    markdown = report.render_markdown(built)
    assert "claims: c0001, c0002" in markdown
    assert "(2 claims)" not in markdown


def test_culture_report_paper_grounding_is_not_applicable(tmp_path):
    built = report.write_report(tmp_path, _culture_state(), "prose")
    gate = built["paper_grounding"]
    assert gate["ran"] is False
    assert gate["status"] == "not_applicable"
    assert gate["artifact_type"] == "non_scientific"
    assert "## Paper grounding" not in built["markdown"]
    assert readiness.evaluate({"claim_source_map": [], "sources": []},
                              {"query_understanding": {"domain": "culture"}})[
        "status"] == "not_applicable"


def test_launcher_sets_persistent_tasks_and_console_url():
    root = Path(__file__).resolve().parents[1]
    wrapper = (root / "packaging/deb/peerforge").read_text(encoding="utf-8")
    assert "ADVERGE_TASKS_DIR" in wrapper
    assert "PEERFORGE_CONSOLE_URL" in wrapper
