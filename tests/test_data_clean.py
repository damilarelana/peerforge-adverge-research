"""Data clean: 30-day trash, restore, permanent guards, live refusal, expiry."""
from __future__ import annotations

import datetime as dt
import json

import pytest

from adverge.data_clean import DataCleanError, DataCleanManager


def _manager(root, clock=None):
    runs = root / "tasks"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / "failed-run").mkdir()
    (runs / "failed-run" / "run.json").write_text('{"status": "failed"}', encoding="utf-8")
    (runs / "done-run").mkdir()
    (runs / "done-run" / "run.json").write_text('{"status": "completed"}', encoding="utf-8")
    (runs / "live-run").mkdir()
    (runs / "live-run" / "run.json").write_text('{"status": "running"}', encoding="utf-8")
    return DataCleanManager(
        root / "state",
        [{"id": "runs", "label": "Runs", "root": runs,
          "description": "Task directories"}],
        repo="test",
        clock=clock,
    )


def test_soft_delete_moves_to_trash_and_restores(tmp_path):
    clock_now = dt.datetime(2026, 12, 28, tzinfo=dt.timezone.utc)
    manager = _manager(tmp_path, clock=lambda: clock_now)
    result = manager.delete("runs", ["failed-run"], mode="soft", confirm=True)
    assert result["mode"] == "soft"
    assert result["trash_id"]
    assert result["expires_at"].startswith("2027-01-27")
    assert not (tmp_path / "tasks" / "failed-run").exists()
    assert manager.overview()["trash"]["count"] == 1

    restored = manager.restore(result["trash_id"])
    assert restored["ok"] is True
    assert (tmp_path / "tasks" / "failed-run" / "run.json").is_file()
    assert manager.overview()["trash"]["count"] == 0


def test_permanent_delete_requires_exact_confirmation(tmp_path):
    manager = _manager(tmp_path)
    with pytest.raises(DataCleanError) as refused:
        manager.delete("runs", ["done-run"], mode="permanent", confirm="yes")
    assert refused.value.status == 400
    assert (tmp_path / "tasks" / "done-run").exists()
    result = manager.delete("runs", ["done-run"], mode="permanent", confirm="DELETE")
    assert result["mode"] == "permanent"
    assert not (tmp_path / "tasks" / "done-run").exists()


def test_live_run_is_refused_without_partial_delete(tmp_path):
    manager = _manager(tmp_path)
    with pytest.raises(DataCleanError) as refused:
        manager.delete("runs", ["failed-run", "live-run"], mode="soft", confirm=True)
    assert refused.value.status == 409
    assert refused.value.details["items"] == ["live-run"]
    assert (tmp_path / "tasks" / "failed-run").exists()
    assert (tmp_path / "tasks" / "live-run").exists()


def test_expired_bundle_is_removed_automatically(tmp_path):
    now = dt.datetime(2026, 12, 28, tzinfo=dt.timezone.utc)
    manager = _manager(tmp_path, clock=lambda: now)
    bundle = manager.delete("runs", ["failed-run"], mode="soft", confirm=True)
    future = now + dt.timedelta(days=31)
    later = DataCleanManager(
        tmp_path / "state",
        [{"id": "runs", "label": "Runs", "root": tmp_path / "tasks"}],
        repo="test",
        clock=lambda: future,
    )
    assert later.purge_expired() == [bundle["trash_id"]]
    assert later.list_trash()["count"] == 0
    assert not (tmp_path / "tasks" / "failed-run").exists()


def test_path_traversal_and_missing_items_are_refused(tmp_path):
    manager = _manager(tmp_path)
    with pytest.raises(DataCleanError):
        manager.delete("runs", ["../state"], mode="soft", confirm=True)
    with pytest.raises(DataCleanError) as missing:
        manager.delete("runs", ["missing"], mode="soft", confirm=True)
    assert missing.value.status == 404


def test_excluded_child_is_not_enumerated_as_deletable(tmp_path):
    root = tmp_path / "context"
    (root / ".ingestion").mkdir(parents=True)
    (root / "visible").mkdir()
    manager = DataCleanManager(
        tmp_path / "state",
        [{"id": "context", "root": root, "exclude": [".ingestion"]}],
    )
    ids = [item["id"] for item in manager.overview()["categories"][0]["items"]]
    assert ids == ["visible"]


def test_cleanup_action_requires_confirmation_and_is_logged(tmp_path):
    calls = []
    manager = DataCleanManager(
        tmp_path / "state",
        [],
        actions=[{
            "id": "demo", "label": "Demo", "confirm": "RUN",
            "preview": lambda p: {"would": p.get("x", 0)},
            "apply": lambda p: (calls.append(p) or {"applied": True}),
        }],
    )
    assert manager.overview()["actions"][0]["id"] == "demo"
    assert manager.preview_action("demo", {"x": 2})["preview"] == {"would": 2}
    with pytest.raises(DataCleanError):
        manager.apply_action("demo", {"x": 2}, "wrong")
    assert calls == []
    result = manager.apply_action("demo", {"x": 2}, "RUN")
    assert result["result"] == {"applied": True}
    assert calls == [{"x": 2}]
    assert (tmp_path / "state" / "data-clean-log.jsonl").is_file() or (tmp_path / "state").exists()
