"""Program-discovery task handoff (``adverge-autosim-task/1``)."""
from __future__ import annotations

import json
from pathlib import Path

from adverge import autosim_task


def test_report_has_a_clickable_viewer_link(tmp_path):
    report = autosim_task.build_report(
        dataset="damped_wave", status="completed", kb=tmp_path / "kb.sqlite",
        viewer_url="http://127.0.0.1:8781/", summary="val_rmse=1e-8")
    assert "[Open the full AutoSim viewer](http://127.0.0.1:8781/)" in report
    assert "val_rmse=1e-8" in report


def test_write_task_is_complete_and_does_not_overwrite(tmp_path):
    task = autosim_task.write_task(
        tmp_path, "t1", "# answer\n", dataset="damped_wave",
        kb=tmp_path / "kb.sqlite", viewer_url="http://127.0.0.1:8781/")
    result = json.loads((task / "result.json").read_text())
    assert result["mode"] == "autosim"
    assert result["final_output"] == "final/stage_output.md"
    assert (task / "final" / "stage_output.md").is_file()
    assert json.loads((task / "autosim.json").read_text())["viewer_url"].endswith("/")
    try:
        autosim_task.write_task(tmp_path, "t1", "x", dataset="x", kb=tmp_path / "kb")
    except FileExistsError:
        pass
    else:
        raise AssertionError("existing task was overwritten")


class _Client:
    def __init__(self, kb):
        self.kb = kb

    def health(self):
        return 200, {"ready": True}

    def run(self, app, dataset, iterations=2, kb=None):
        return 201, {"id": "run1", "kb": str(self.kb)}

    def status(self, run_id):
        return 200, {"id": run_id, "status": "completed", "kb": str(self.kb),
                     "log_tail": "done"}

    def viewer(self, kb):
        return 200, {"url": "http://127.0.0.1:8781/"}


def test_run_discovery_writes_a_task(tmp_path):
    kb = tmp_path / "run" / "kb.sqlite"
    kb.parent.mkdir()
    kb.write_text("")
    (kb.parent / "summary.md").write_text("The best version is V2.", encoding="utf-8")
    result = autosim_task.run_discovery(
        _Client(kb), tmp_path / "tasks", app=tmp_path, dataset="damped_wave",
        task_id="run-task")
    assert result["status"] == "completed"
    report = (tmp_path / "tasks" / "run-task" / "final" / "stage_output.md").read_text()
    assert "The best version is V2." in report
    assert "http://127.0.0.1:8781/" in report


class _FailingClient(_Client):
    def status(self, run_id):
        return 200, {"id": run_id, "status": "failed", "kb": str(self.kb),
                     "log_tail": "boom"}


def test_failed_run_is_recorded_without_a_viewer(tmp_path):
    kb = tmp_path / "run" / "kb.sqlite"
    kb.parent.mkdir(); kb.write_text("")
    result = autosim_task.run_discovery(
        _FailingClient(kb), tmp_path / "tasks", app=tmp_path, dataset="damped_wave",
        task_id="failed-task")
    assert result["status"] == "failed"
    assert result["viewer_url"] is None


def test_unready_broker_is_refused(tmp_path):
    class NotReady(_Client):
        def health(self):
            return 200, {"ready": False}
    try:
        autosim_task.run_discovery(NotReady(tmp_path / "kb"), tmp_path / "tasks",
                                   app=tmp_path, dataset="x")
    except RuntimeError as error:
        assert "not ready" in str(error)
    else:
        raise AssertionError("unready broker was accepted")
