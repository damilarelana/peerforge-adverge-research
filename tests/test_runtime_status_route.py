"""The research console's runtime route: latest-run replay for the status strip."""
from __future__ import annotations

import json

from gui.backend import main as server


def _events(tmp_path, task="run-1"):
    directory = tmp_path / "tasks" / task / "runtime"
    directory.mkdir(parents=True)
    path = directory / "events.jsonl"
    rows = [
        {"event": "unit_created", "id": "subagent-1", "kind": "subagent",
         "owner": task, "label": "explore/critic", "state": "queued"},
        {"event": "unit_started", "id": "subagent-1", "kind": "subagent",
         "owner": task, "label": "explore/critic", "state": "running"},
    ]
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n",
                    encoding="utf-8")


def test_the_route_replays_the_latest_run(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _events(tmp_path)
    status, body = server.h_runtime_status(None)
    assert status == 200
    payload = body["payload"]
    assert payload["task"] == "run-1"
    assert payload["runtime"]["live"] == 1
    assert payload["status_line"] == "1 sub-agent"


def test_the_route_is_registered(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert "runtime" in server.ROUTES
    assert server.ROUTES["runtime"]["path"] == "/api/v3/runtime/status"


def test_the_route_is_idle_without_runs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    status, body = server.h_runtime_status(None)
    assert status == 200
    assert body["payload"]["status_line"] == "idle"
