"""Cross-mode visualization robustness: status, artifacts and lane views.

The Swarm Activity / Live Swarm Map projections and the TUI lanes must keep
reading a run when the swarm mode changes from convergence or task-tree to
phased/pattern/sequential. These tests exercise the real writer and reader
paths, not only synthetic payloads.
"""
from __future__ import annotations

import json
from pathlib import Path


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_phased_run_writes_result_json_and_the_activity_view_reads_it(tmp_path, monkeypatch):
    from adverge.modes import swarm_phased
    from adverge.observability.run_record import compact
    from adverge.observability.swarm_activity import build_swarm_activity
    from adverge.observability.swarm_map import build_swarm_map

    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)

    def fake_pre_generate(sub_id, description, category, config, force=False, options=None):
        report = tmp_path / sub_id / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        body = ("VERDICT: ACCEPT\nre-derived\n" if "Result under review" in description
                else "# proof\n\nthe answer\n")
        report.write_text(body, encoding="utf-8")
        return {"research": {"phase": "completed",
                             "report": {"path": str(report)}}}

    def judge(role, prompt, meta, scope):
        return {"text": "VERDICT: ACCEPT\nre-derived"}

    result = swarm_phased.run_swarm_phased(
        "phased-run", "prove the claim",
        {"modes": {"swarm_phased": {"explorers": 1, "team": 1, "rounds": 1,
                                    "workers": 1}}},
        {"category": "general"}, pre_generate_fn=fake_pre_generate, judge_fn=judge)
    result_path = tmp_path / "phased-run" / "result.json"
    assert result_path.is_file()
    saved = json.loads(result_path.read_text(encoding="utf-8"))
    assert saved["mode"] == "swarm_phased"
    assert saved["status"] == result["status"] == "completed"
    assert saved["verdict"] == "ACCEPT"

    activity = build_swarm_activity(tmp_path, "phased-run")
    assert activity["available"] is True
    assert activity["mode"] == "swarm_phased"
    assert activity["status"] == "completed"
    assert activity["agents"]
    assert {row["phase"] for row in activity["phases"]} >= {"explore", "prove", "judge"}

    # The map falls back to runtime units when there is no swarm graph.
    swarm_map = build_swarm_map(tmp_path, "phased-run")
    assert swarm_map["available"] is True
    assert swarm_map["components"]

    row = compact("phased-run", saved, result_path.stat().st_mtime)
    assert row["mode"] == "swarm_phased"
    assert row["agent_count"] >= 1


def test_research_status_reads_phased_result_and_report_only_tasks(tmp_path, monkeypatch):
    from gui.backend import research_routes

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)

    task = tmp_path / "phased-result"
    _write(task / "result.json", {
        "task_id": "phased-result", "mode": "swarm_phased",
        "status": "completed", "verdict": "ACCEPT",
        "phased": {
            "explorers": 1, "team": 1, "rounds": 1, "attempts": 1,
            "max_retries": 0, "verdict": "ACCEPT",
            "reason": "accepted", "archive": [],
            "attempt_rows": [{"attempt": 1, "status": "completed",
                              "verdict": "ACCEPT", "reason": "accepted"}],
            "phase_calls": {"explore": [{"phase": "explore",
                                         "role": "explorer-01",
                                         "status": "completed"}]},
            "final_output": str(task / "final" / "verified_result.md"),
        },
    })
    code, reply = research_routes.h_research_status({"task_id": "phased-result"})
    assert code == 200
    payload = reply["payload"]
    assert payload["mode"] == "swarm_phased"
    assert payload["status"] == "completed"
    assert payload["phased"]["verdict"] == "ACCEPT"
    assert payload["phased"]["explorers"] == 1

    # The same status payload drives the TUI phased lane without a fixture.
    from adverge_tui import fixtures as tui_fixtures
    from adverge_tui.state import model as tui_model

    view = tui_model.build_run_view({
        "research": payload,
        "modes": tui_fixtures.build_fixture("convergence")["modes"],
    })
    assert view["mode_lane"]["kind"] == "phased"
    labels = [row["label"] for row in view["phased"]["phases"]]
    assert "Exploration passes" in labels and "Final decision" in labels
    assert any(row["status"] == "recorded" for row in view["phased"]["phases"])

    older = tmp_path / "phased-report"
    _write(older / "phases" / "report.json", {
        "mode": "swarm_phased", "status": "exhausted", "verdict": "REJECT",
        "structure": "explore-apart/prove-together/judge-independently",
        "explorers": 2, "team": 2, "rounds": 1, "attempts": 1,
        "max_retries": 0, "reason": "judge rejected",
        "phase_calls": {"judge": [{"phase": "judge", "role": "judge",
                                   "status": "completed"}]},
    })
    code, reply = research_routes.h_research_status({"task_id": "phased-report"})
    assert code == 200
    payload = reply["payload"]
    assert payload["mode"] == "swarm_phased"
    assert payload["status"] == "exhausted"
    assert payload["phased"]["verdict"] == "REJECT"

    # Latest selection includes phased runs when no research_session exists.
    code, reply = research_routes.h_research_status(None)
    assert code == 200
    payload = reply["payload"]
    assert payload["mode"] == "swarm_phased"
    assert payload["session"] in ("phased-result", "phased-report")


def test_research_status_reads_engine_result_for_rounds_lane(tmp_path, monkeypatch):
    from adverge_tui import fixtures as tui_fixtures
    from adverge_tui.state import model as tui_model
    from gui.backend import research_routes

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "engine-run"
    _write(task / "result.json", {
        "task_id": "engine-run", "mode": "swarm_solo",
        "status": "completed", "verdict": "converged",
        "rounds": 2, "run_class": "adversarial",
        "final_output": str(task / "final" / "verified_result.md"),
    })
    code, reply = research_routes.h_research_status({"task_id": "engine-run"})
    assert code == 200
    payload = reply["payload"]
    assert payload["mode"] == "swarm_solo"
    assert payload["status"] == "completed"
    assert payload["phase"] == "completed"
    assert payload["round"] == 2
    assert payload["gate"] == "converged"

    modes = tui_fixtures.build_fixture("convergence")["modes"]
    view = tui_model.build_run_view({"research": payload, "modes": modes,
                                     "runs": {"recent": [], "last_run": None}})
    assert view["mode_lane"]["kind"] == "rounds"
    assert view["mode_plan"]["critique"] is False
    assert view["mode_plan"]["verify"] is True

    # Latest selection includes an engine result when no research session exists.
    code, reply = research_routes.h_research_status(None)
    assert code == 200
    assert reply["payload"]["mode"] == "swarm_solo"


def test_stop_and_recovery_read_generic_terminal_result_across_modes(tmp_path, monkeypatch):
    from gui.backend import ask_routes

    root = tmp_path / "tasks"
    task_dir = root / "phased-done"
    task_dir.mkdir(parents=True)
    _write(task_dir / "task.md", "prove it")
    _write(task_dir / "research_request.json",
           {"mode": "swarm_phased", "category": "general"})
    _write(task_dir / "ask_launch.json", {
        "mode": "swarm_phased", "category": "general", "agents": [],
        "sequence": [], "restart_count": 0})
    _write(task_dir / "result.json", {
        "task_id": "phased-done", "mode": "swarm_phased",
        "status": "completed", "verdict": "ACCEPT"})
    # Existing modes also write a coordination board; a terminal result must
    # win over the board fallback instead of looking like a running task tree.
    _write(task_dir / "coordination" / "board.json", {"tasks": []})
    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: root)
    monkeypatch.setattr(ask_routes, "_ACTIVE", {})
    code, reply = ask_routes.h_research_stop({"task_id": "phased-done"})
    assert code == 409 and reply["error"] == "not_running"
    assert ask_routes.recover_interrupted()["requeued"] == []
