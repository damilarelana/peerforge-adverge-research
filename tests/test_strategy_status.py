import io
import json
import sys
from pathlib import Path

import pytest

from adverge.pipeline import strategy_status


def _write_task(root: Path, *, task_id: str = "demo-1") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "strategy_lead.json").write_text(json.dumps({
        "schema": "adverge.strategy_lead/1",
        "lead": "strategy_publication",
        "task_id": task_id,
        "decision": "hold",
        "status": "held",
        "approved": False,
        "gate_verdict": "FAIL",
        "artifact_check": {"ok": False, "path": "report.md",
                           "actual": "", "reason": "reviewed artifact changed"},
        "substantive_evidence": {"status": "passed", "ok": True, "reasons": []},
        "final_verification": {"status": "passed", "blocked": False},
        "reasons": ["gate verdict FAIL does not approve promotion"],
        "recorded_at": "2026-12-28T00:00:00Z",
    }), encoding="utf-8")
    (root / "strategy_charter.json").write_text(json.dumps({
        "schema": "adverge.strategy_charter/1",
        "lead": "strategy_publication",
        "coordinator": "meta_harness",
        "task_id": task_id,
        "stopping_conditions": {"max_rounds": 2},
        "human_contact": "strategy_lead_only",
        "chartered_at": "2026-12-28T00:00:00Z",
    }), encoding="utf-8")
    (root / "strategy_mailbox.jsonl").write_text("\n".join([
        json.dumps({"ts": "2026-12-28T00:00:00Z", "sender": "strategy_publication",
                    "recipient": "meta_harness", "kind": "charter",
                    "message": "Stopping conditions fixed"}),
        json.dumps({"ts": "2026-12-28T00:01:00Z", "sender": "meta_harness",
                    "recipient": "strategy_publication", "kind": "decision",
                    "message": "Held on gate"}),
    ]) + "\n", encoding="utf-8")
    (root / "repair_lineage.json").write_text(json.dumps({
        "status": "exhausted", "rounds": 2, "changed_stages": ["synthesis"],
        "stop_reason": "no_progress",
    }), encoding="utf-8")
    return root


def test_load_status_reads_all_two_lead_artifacts(tmp_path):
    root = _write_task(tmp_path / "tasks" / "demo-1")
    status = strategy_status.load_status(root)
    assert status["found"] is True
    assert status["complete"] is True
    assert status["task_id"] == "demo-1"
    assert status["decision"] == "hold"
    assert status["approved"] is False
    assert status["gate_verdict"] == "FAIL"
    assert status["mailbox_count"] == 2
    assert status["stopping_conditions"] == {"max_rounds": 2}
    assert status["reasons"] == ["gate verdict FAIL does not approve promotion"]
    assert status["lineage"]["rounds"] == 2


def test_missing_task_is_unavailable_not_invented(tmp_path):
    root = tmp_path / "tasks" / "empty"
    root.mkdir(parents=True)
    status = strategy_status.load_status(root)
    assert status["found"] is False
    assert status["decision"] == "unknown"
    assert status["status"] == "unavailable"
    lines = strategy_status.render_lines(status)
    assert any("decision: unknown" in line for line in lines)
    assert any("mailbox: 0 entries" == line for line in lines)


def test_render_lines_includes_decision_charter_mailbox_and_lineage(tmp_path):
    root = _write_task(tmp_path / "tasks" / "demo-1")
    lines = strategy_status.render_lines(strategy_status.load_status(root), width=120)
    text = "\n".join(lines)
    assert "Strategic" not in text  # uses the installed lead name, no invented label
    assert "decision: hold" in text
    assert "gate: FAIL" in text
    assert "charter: present" in text
    assert "max_rounds: 2" in text
    assert "mailbox: 2 entries" in text
    assert "Held on gate" in text
    assert "repair lineage:" in text
    assert "no_progress" in text


def test_task_id_and_latest_resolution(tmp_path):
    tasks = tmp_path / "tasks"
    older = _write_task(tasks / "older", task_id="older")
    newer = _write_task(tasks / "newer", task_id="newer")
    import os
    os.utime(older / "strategy_lead.json", (1000, 1000))
    os.utime(newer / "strategy_lead.json", (2000, 2000))

    found = strategy_status.resolve_task_dir(
        task_id="older", extra_roots=[str(tasks)])
    assert found is not None and found.name == "older"
    latest = strategy_status.resolve_task_dir(extra_roots=[str(tasks)])
    assert latest is not None and latest.name == "newer"


def test_cli_text_json_and_missing_exit(tmp_path, capsys):
    root = _write_task(tmp_path / "tasks" / "demo-1")

    assert strategy_status.main(["--task-dir", str(root)]) == 0
    out = capsys.readouterr().out
    assert "decision: hold" in out and "mailbox: 2 entries" in out

    assert strategy_status.main(["--task-dir", str(root), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == strategy_status.SCHEMA
    assert payload["decision"] == "hold"
    assert payload["mailbox_count"] == 2

    missing = tmp_path / "no-such-task"
    assert strategy_status.main(["--task-dir", str(missing)]) == 1
    err = capsys.readouterr().err
    assert "no task record found" in err

    assert strategy_status.main(["--task-dir", str(missing), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["found"] is False
    assert payload["status"] == "unavailable"


def test_add_arguments_without_json_uses_common_flag(tmp_path):
    import argparse
    root = _write_task(tmp_path / "tasks" / "demo-1")
    parser = argparse.ArgumentParser()
    strategy_status.add_arguments(parser, include_json=False)
    args = parser.parse_args(["--task-dir", str(root)])
    assert strategy_status.from_namespace(args) == 0
