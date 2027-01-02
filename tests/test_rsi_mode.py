"""Research RSI adapter: report trials, deterministic report measurement."""
from __future__ import annotations

import json
from pathlib import Path

from adverge.modes import swarm_rsi


def test_research_rsi_runs_report_trials(tmp_path, monkeypatch):
    calls = []

    def fake_pre_generate(sub_id, description, category, config, force=False, options=None):
        calls.append((sub_id, dict(options or {})))
        report = tmp_path / sub_id / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("# report\n\nA supported claim [1].\n", encoding="utf-8")
        return {"research": {"phase": "completed",
                              "report": {"path": str(report), "claims": 1,
                                          "sources_cited": 1, "gaps": 0}}}

    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_rsi.run_swarm_rsi(
        "rsi-research", "investigate the evidence",
        {"modes": {"swarm_rsi": {"max_trials": 2}}},
        {"category": "general"}, pre_generate_fn=fake_pre_generate)
    assert result["status"] == "completed"
    assert len(calls) == 2
    assert (tmp_path / "rsi-research" / "rsi" / "summary.json").is_file()
    assert (tmp_path / "rsi-research" / "final" / "stage_output.md").is_file()
    assert result["rsi"]["trials"] == 2
