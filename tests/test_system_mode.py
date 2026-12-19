"""Research System adapter: five role reports and a bounded handoff chain."""
from __future__ import annotations

from pathlib import Path

from adverge.modes import swarm_system


def test_research_system_runs_five_roles(tmp_path, monkeypatch):
    calls = []

    def fake_pre(sub_id, description, category, config, force=False, options=None):
        calls.append((sub_id, description))
        report = tmp_path / sub_id / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("# report\n", encoding="utf-8")
        return {"research": {"phase": "completed",
                              "report": {"path": str(report), "claims": 1,
                                          "sources_cited": 1, "gaps": 0}}}

    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_system.run_swarm_system(
        "sys-research", "investigate", {"agents": []}, {},
        pre_generate_fn=fake_pre)
    assert result["status"] == "completed"
    assert len(calls) == 5
    assert [row["role"] for row in result["system"]["roles"]] == list(swarm_system.ROLES)
    assert (tmp_path / "sys-research" / "system" / "summary.json").is_file()
