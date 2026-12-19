"""CHK-1087..CHK-1094 — PART 333: the cost reaches the page.

The result JSON has carried `usage.cost_usd` since PART 332 and no surface showed
it. These tests cover the reader, the route, and the rule that survives the
whole specification: a run with no measurement is not a run that cost nothing.

Run: python3 -m pytest -q tests/test_part333_cost_surface.py
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

from adverge.observability.run_record import compact, find_tasks_root, latest_run

RESULT = {
    "task_id": "run-a",
    "status": "failed",
    "verdict": "none",
    "run_class": "halted",
    "rounds": 2,
    "members": [{"harness": "hermes"}, {"harness": "pi"}],
    "error": "budget_halted",
    "halted_reason": "budget_cost",
    "budget": {"state": "over_budget", "max_cost_usd": 2.0, "calls": 2},
    "usage": {"state": "accounted", "tokens_in": 1000, "tokens_out": 500,
              "cost_usd": 1.75, "cost_state": "accounted", "sources": ["harness"]},
}


def _write(tasks: Path, task_id: str, payload: dict, mtime: float) -> Path:
    directory = tasks / task_id
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "result.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


# ── T-333-01..05 — the reader ──────────────────────────────────────────────


def test_t333_01_latest_by_write_time():
    """CHK-1087. The newest result wins, not the alphabetically last task."""
    with tempfile.TemporaryDirectory() as tmp:
        tasks = Path(tmp) / "tasks"
        _write(tasks, "aaa", dict(RESULT, task_id="aaa"), time.time() - 100)
        _write(tasks, "zzz", dict(RESULT, task_id="zzz", status="completed"), time.time())
        report = latest_run(tasks)
    assert report["runs"] == 2
    assert report["last_run"]["task_id"] == "zzz"
    assert report["last_run"]["status"] == "completed"


def test_t333_02_no_tasks_is_said_not_invented():
    """CHK-1087. A missing directory names itself."""
    with tempfile.TemporaryDirectory() as tmp:
        report = latest_run(Path(tmp) / "tasks")
    assert report["last_run"] is None
    assert report["runs"] == 0
    assert "no task directory" in report["detail"]


def test_t333_03_a_corrupt_result_is_listed_not_dropped():
    """CHK-1088. An unparseable task is a run the page cannot describe."""
    with tempfile.TemporaryDirectory() as tmp:
        tasks = Path(tmp) / "tasks"
        _write(tasks, "good", dict(RESULT, task_id="good"), time.time() - 10)
        bad = tasks / "bad"
        bad.mkdir(parents=True)
        (bad / "result.json").write_text("{ not json", encoding="utf-8")
        report = latest_run(tasks)
    assert report["runs"] == 1
    assert report["last_run"]["task_id"] == "good"
    assert report["unreadable"][0]["task_id"] == "bad"
    assert "not valid JSON" in report["unreadable"][0]["reason"]


def test_t333_04_compact_carries_cost_and_halt():
    """CHK-1089. The page gets the numbers and the reason in one read."""
    row = compact("run-a", RESULT, 1234.0)
    assert row["cost_usd"] == 1.75
    assert row["halted_reason"] == "budget_cost"
    assert row["budget"]["state"] == "over_budget"
    assert row["agent_count"] == 2
    assert row["rounds"] == 2
    assert row["usage"]["tokens_in"] == 1000


def test_t333_05_no_usage_means_no_cost_value():
    """CHK-1089. A run with no accounting has `None`, not a zero."""
    row = compact("plain", {"task_id": "plain", "status": "completed"}, 1.0)
    assert row["usage"] is None
    assert row["budget"] is None
    assert row["cost_usd"] is None


# ── T-333-06..07 — the route ───────────────────────────────────────────────


def test_t333_06_route_answers_the_runs_question():
    """CHK-1090. 200 with `last_run`, `runs`, `root`, `unreadable`."""
    from gui.backend.main import dispatch

    code, payload = dispatch("GET", "/api/v3/runs/status", {})
    body = payload["payload"]
    assert code == 200
    assert set(body) >= {"last_run", "runs", "root", "unreadable"}
    assert isinstance(body["runs"], int)


def test_t333_07_route_is_registered_once():
    """CHK-1090. One GET, one handler, and it is in `registered()`."""
    from gui.backend.main import ROUTES, registered

    entries = [e for e in ROUTES.values() if e["path"] == "/api/v3/runs/status"]
    assert len(entries) == 1
    assert entries[0]["method"] == "GET"
    assert any(e["path"] == "/api/v3/runs/status" for e in registered())


def test_t333_08_find_tasks_root_walks_up():
    """CHK-1090. The route answers the same from a nested directory."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "tasks").mkdir()
        nested = root / "a" / "b"
        nested.mkdir(parents=True)
        assert find_tasks_root(nested) == root / "tasks"


def test_t333_09_route_prefers_the_working_directory(monkeypatch, tmp_path):
    """CHK-1090. Runs are written beside the server, so cwd wins over the module."""
    tasks = tmp_path / "tasks"
    _write(tasks, "cwd-run", dict(RESULT, task_id="cwd-run"), time.time())
    monkeypatch.chdir(tmp_path)
    from gui.backend.main import dispatch

    code, payload = dispatch("GET", "/api/v3/runs/status", {})
    assert code == 200
    assert payload["payload"]["last_run"]["task_id"] == "cwd-run"
