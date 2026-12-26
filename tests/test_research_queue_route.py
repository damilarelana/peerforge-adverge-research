"""The TUI strip's queue depth is measured from the run leases.

Before this route the strip printed ``queue:active|none|unknown`` from the run
state because no route answered a count. The leases already hold the facts: one
``research.lock`` per task directory, validated by
``adverge.storage.leases.lock_is_live``. These tests pin the route, its honest
absences, and the strip that reads it.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from adverge.storage.leases import RunLease
from gui.backend import research_routes as rr
from adverge_tui.state import model


@pytest.fixture()
def tasks(tmp_path, monkeypatch):
    monkeypatch.setattr(rr, "_tasks_dir", lambda: tmp_path)
    return tmp_path


def _live_lock(root: Path, task_id: str) -> Path:
    task = root / task_id
    task.mkdir(parents=True)
    lease = RunLease(task / "research.lock", task_id, owner_pid=1)
    lease.acquire()
    return task / "research.lock"


def test_no_locks_is_a_measured_zero(tasks):
    status, body = rr.h_research_queue(None)

    assert status == 200
    payload = body["payload"]
    assert payload["measured"] is True
    assert payload["depth"] == 0
    assert payload["live"] == []


def test_a_live_lease_is_counted_and_named(tasks):
    _live_lock(tasks, "2026-12-23T090000Z-running")

    status, body = rr.h_research_queue(None)

    payload = body["payload"]
    assert status == 200
    assert payload["measured"] is True
    assert payload["depth"] == 1
    assert [row["task_id"] for row in payload["live"]] == [
        "2026-12-23T090000Z-running"]


def test_a_dead_owner_is_not_a_live_run(tasks):
    # pid 999999 does not exist on the test host, so the lease is stale.
    task = tasks / "2026-12-23T090000Z-dead"
    task.mkdir(parents=True)
    (task / "research.lock").write_text(json.dumps({
        "pid": 999999, "at": 0.0, "lease_id": "x", "task_id": task.name,
        "state": "running", "version": 2}), encoding="utf-8")

    status, body = rr.h_research_queue(None)

    payload = body["payload"]
    assert status == 200
    assert payload["measured"] is True
    assert payload["depth"] == 0
    assert payload["live"] == []


def test_unreadable_tasks_root_is_not_reported_as_zero(tmp_path, monkeypatch):
    not_a_dir = tmp_path / "not-a-dir"
    not_a_dir.write_text("x", encoding="utf-8")
    monkeypatch.setattr(rr, "_tasks_dir", lambda: not_a_dir)

    status, body = rr.h_research_queue(None)

    assert status == 200
    assert body["payload"]["measured"] is False
    assert body["payload"]["depth"] is None
    assert body["payload"]["reason"] == "tasks_not_a_directory"


def test_route_is_registered_and_allowlisted():
    from gui.backend import main as backend
    from adverge_tui import policy
    from adverge_tui.client import runtime

    entry = backend.ROUTES["research/queue"]
    assert entry["method"] == "GET"
    assert entry["path"] == "/api/v3/research/queue"
    assert ("GET", "/api/v3/research/queue") in policy.ALLOWED_ROUTES
    assert ("GET", "/api/v3/research/queue", "research_queue") in runtime.CORE_READS


def _strip(payloads):
    run_view = model.build_run_view(payloads)
    return "  ".join(model.build_bottom_strip(payloads, run_view))


def test_strip_shows_the_measured_count():
    payloads = {"research": {"phase": "running"},
                "runtime": {}, "part311_budget": {},
                "research_queue": {"measured": True, "depth": 3,
                                   "live": []}}

    assert "queue:3" in _strip(payloads)


def test_strip_keeps_the_absence_words_when_nothing_was_measured():
    assert "queue:none" in _strip({"research": {"phase": "completed"},
                                   "runtime": {}, "part311_budget": {}})
    assert "queue:unknown" in _strip({"disconnected": True, "runtime": {},
                                      "part311_budget": {}})
    # A route answer that said it could not measure is not a zero.
    assert "queue:none" in _strip({
        "research": {"phase": "completed"}, "runtime": {}, "part311_budget": {},
        "research_queue": {"measured": False, "depth": None}})
    # Measured-without-a-number is unknown, not a run-state guess.
    assert "queue:unknown" in _strip({
        "research": {"phase": "completed"}, "runtime": {}, "part311_budget": {},
        "research_queue": {"measured": True, "depth": None}})
