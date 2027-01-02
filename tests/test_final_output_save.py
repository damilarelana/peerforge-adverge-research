"""The native webview has no browser download handler; the console saves it."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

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


def test_the_frontend_uses_the_native_window_save_commands():
    source = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    assert "__TAURI_INTERNALS__" in source
    assert "pf_choose_save_dir" in source
    assert "pf_save_file" in source
    assert "saveFinalOutput" in source
    assert "/final-output-save" not in source, (
        "the modal must write through the desktop user's window, not the service account")


def test_native_window_exposes_and_grants_the_save_commands():
    main = (ROOT / "native-gui/window/src/main.rs").read_text(encoding="utf-8")
    for token in ("fn pf_choose_save_dir", "fn pf_save_file", "generate_handler![",
                  "SelectFolder", "write_saved_file", "decode_base64"):
        assert token in main, token
    capability = json.loads(
        (ROOT / "native-gui/window/capabilities/main.json").read_text(encoding="utf-8"))
    assert "allow-pf-choose-save-dir" in capability["permissions"]
    assert "allow-pf-save-file" in capability["permissions"]
    permissions = (ROOT / "native-gui/window/permissions/save.toml").read_text(encoding="utf-8")
    assert "pf_choose_save_dir" in permissions and "pf_save_file" in permissions


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_modal_save_session_asks_once_and_resets_on_close():
    harness = ROOT / "tests/final_output_save_harness.mjs"
    proc = subprocess.run(["node", str(harness), str(ROOT)],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout[-1200:] + proc.stderr[-1200:]
    assert "OK" in proc.stdout


def test_the_style_pane_exports_use_the_same_session_hooks():
    style = (ROOT / "gui/frontend/pf-doc-style.js").read_text(encoding="utf-8")
    for token in ("options.prepareSave", "options.saveFile", "deliverFile",
                  'setAttribute("data-save-action", "true")'):
        assert token in style, token
    workbench = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    assert "prepareSave: function ()" in workbench
    assert "saveFile: function (name, data, mime)" in workbench
    # The style pane is inside the final-output modal, so its save controls
    # must carry the save-action marker the dialog's context menu listens for.
    assert style.count('setAttribute("data-save-action", "true")') >= 2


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
