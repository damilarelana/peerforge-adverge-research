"""The native webview has no browser download handler; the console saves it."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gui.backend import research_ux_routes as routes


def test_the_save_route_writes_the_report_markdown(tmp_path, monkeypatch):
    task = tmp_path / "task-1"
    task.mkdir()
    (task / "report.json").write_text(json.dumps({
        "question": "Q", "phase": "completed", "method": "extractive",
        "markdown": "# Q\n\nBody.\n", "claim_source_map": [], "counts": {},
    }), encoding="utf-8")
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    monkeypatch.setattr(routes, "_downloads_dir", lambda: downloads)
    monkeypatch.setattr(routes, "_resolve", lambda body: (task, None))

    status, payload = routes.h_research_final_save(
        {"task_id": "task-1", "format": "md"})
    assert status == 200, payload
    target = downloads / "peerforge-task-1.md"
    assert target.is_file()
    assert target.read_text(encoding="utf-8").startswith("# Q")
    assert payload["payload"]["path"] == str(target)


def test_the_frontend_uses_the_save_route_in_native_shells():
    source = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    assert "__TAURI_INTERNALS__" in source
    assert "final-output-save" in source
    assert "saveFinalOutput" in source


def test_a_single_diagram_can_be_saved(tmp_path, monkeypatch):
    task = tmp_path / "task-1"
    task.mkdir()
    (task / "report.json").write_text(json.dumps({"markdown": "# Q", "sources": []}),
                                      encoding="utf-8")
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    monkeypatch.setattr(routes, "_downloads_dir", lambda: downloads)
    monkeypatch.setattr(routes, "_resolve", lambda body: (task, None))
    monkeypatch.setattr(routes, "_run_diagrams", lambda task_dir, report: [
        {"id": "pipeline", "type": "pipeline", "title": "Pipeline",
         "subtitle": "", "svg": "<svg xmlns=\"http://www.w3.org/2000/svg\"></svg>",
         "width": 10, "height": 10},
    ])
    status, payload = routes.h_research_final_save(
        {"task_id": "task-1", "format": "svg", "diagram_id": "pipeline"})
    assert status == 200, payload
    target = downloads / "peerforge-task-1-pipeline.svg"
    assert target.is_file()
    assert target.read_text(encoding="utf-8").startswith("<svg")
