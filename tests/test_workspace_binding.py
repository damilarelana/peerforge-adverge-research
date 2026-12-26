"""Designer/owner workspace binding contract.

Config validation and atomic 0600 writes, marker/writability refusals, precedence
(`--workspace` > workspace.json mode=design > user mode), curated shelf routing,
the publish guard for design/data/work, the Settings API/UI wiring, and setup
notes derived from the live resolvers.
"""
from __future__ import annotations

import importlib.util
import json
import os
import stat
from pathlib import Path

import pytest

from adverge.paths import shelf_default_display, state_root, state_root_display
from adverge.references.curated import shelf_from_config, shelf_root_for
from adverge.workspace import (
    MARKER_NAME, SCHEMA, WorkspaceError, clear_cli_workspace, config_path,
    read_config, resolve_workspace, set_cli_workspace, validate_workspace,
    write_config,
)

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]


def _marker_work(tmp_path: Path, name: str = "work") -> Path:
    work = tmp_path / name
    work.mkdir(parents=True, exist_ok=True)
    (work / MARKER_NAME).write_text('{"schema":"peerforge-workspace/1"}\n',
                                    encoding="utf-8")
    return work


@pytest.fixture(autouse=True)
def _isolated_workspace_env(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("ADVERGE_LIBRARY", raising=False)
    clear_cli_workspace()
    yield
    clear_cli_workspace()


def test_marker_is_tracked_but_work_contents_are_ignored():
    marker = REPO_ROOT / "design" / "data" / "work" / MARKER_NAME
    assert marker.is_file()
    data = json.loads(marker.read_text(encoding="utf-8"))
    assert data["schema"] == SCHEMA
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "/design/data/work/*" in gitignore
    assert "!/design/data/work/.peerforge-workspace.json" in gitignore


def test_atomic_config_write_is_schema_valid_and_0600(tmp_path):
    work = _marker_work(tmp_path)
    target = config_path()
    record = write_config("design", str(work))

    assert target == tmp_path / "config" / "peerforge" / "workspace.json"
    assert target.is_file()
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    on_disk = json.loads(target.read_text(encoding="utf-8"))
    assert on_disk == record
    assert on_disk["schema"] == SCHEMA
    assert on_disk["mode"] == "design"
    assert Path(on_disk["design_workspace"]) == work.resolve()
    assert on_disk["updated_at"].endswith("Z")
    # No temporary file is left behind.
    assert [p.name for p in target.parent.iterdir()] == ["workspace.json"]


def test_atomic_write_keeps_previous_config_when_replace_fails(tmp_path, monkeypatch):
    work = _marker_work(tmp_path)
    target = config_path()
    write_config("design", str(work))
    before = target.read_text(encoding="utf-8")

    import adverge.workspace as workspace
    monkeypatch.setattr(workspace.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("boom")))
    with pytest.raises(OSError):
        workspace.write_config("user")
    assert target.read_text(encoding="utf-8") == before
    assert [p.name for p in target.parent.iterdir()] == ["workspace.json"]


@pytest.mark.parametrize("kind", ["relative", "missing", "file", "no_marker", "unwritable"])
def test_invalid_workspace_paths_raise_naming_the_path(tmp_path, kind):
    work = _marker_work(tmp_path)
    if kind == "relative":
        bad = Path("relative/work")
    elif kind == "missing":
        bad = tmp_path / "does-not-exist"
    elif kind == "file":
        bad = tmp_path / "notes.txt"
        bad.write_text("x", encoding="utf-8")
    elif kind == "no_marker":
        bad = tmp_path / "empty-dir"
        bad.mkdir()
    else:
        bad = work
        bad.chmod(0o555)
    try:
        with pytest.raises(WorkspaceError) as caught:
            validate_workspace(str(bad))
        assert str(bad) in str(caught.value)
        assert caught.value.path == str(bad)
    finally:
        if kind == "unwritable":
            work.chmod(0o755)


def test_precedence_cli_over_config_over_default(tmp_path):
    first = _marker_work(tmp_path, "first")
    second = _marker_work(tmp_path, "second")

    # No config -> default user mode.
    res = resolve_workspace()
    assert res.mode == "user" and res.source == "default" and res.design_workspace is None

    # Persisted design mode.
    write_config("design", str(first))
    res = resolve_workspace()
    assert res.mode == "design" and res.source == "config"
    assert res.design_workspace == first.resolve()
    assert read_config()["mode"] == "design"

    # One-shot CLI workspace wins and is not persisted.
    set_cli_workspace(str(second))
    res = resolve_workspace()
    assert res.mode == "design" and res.source == "cli"
    assert res.design_workspace == second.resolve()
    saved = read_config()
    assert Path(saved["design_workspace"]) == first.resolve()

    # Direct argument wins too and does not write the config.
    res = resolve_workspace(str(first))
    assert res.source == "cli" and res.design_workspace == first.resolve()

    # An invalid one-shot path refuses; it never falls back to user data.
    bad = tmp_path / "missing"
    with pytest.raises(WorkspaceError) as caught:
        resolve_workspace(str(bad))
    assert str(bad) in str(caught.value)


def test_switch_to_user_mode_writes_mode_user_and_keeps_config_valid(tmp_path):
    work = _marker_work(tmp_path)
    write_config("design", str(work))
    record = write_config("user")
    assert record["schema"] == SCHEMA
    assert record["mode"] == "user"
    assert record["design_workspace"] == ""
    res = resolve_workspace()
    assert res.mode == "user" and res.design_workspace is None


def test_broken_config_refuses_instead_of_falling_back(tmp_path):
    target = config_path()
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps({
        "schema": SCHEMA, "mode": "design",
        "design_workspace": str(tmp_path / "gone")}), encoding="utf-8")
    with pytest.raises(WorkspaceError) as caught:
        resolve_workspace()
    assert str(tmp_path / "gone") in str(caught.value)

    target.write_text(json.dumps({"schema": "wrong/9", "mode": "user"}),
                      encoding="utf-8")
    with pytest.raises(WorkspaceError) as caught:
        resolve_workspace()
    assert str(target) in str(caught.value)


def test_shelf_and_uploads_route_to_design_workspace_but_state_root_stays(tmp_path, monkeypatch):
    work = _marker_work(tmp_path)
    write_config("design", str(work))
    state = tmp_path / "state"
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(state))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ADVERGE_LIBRARY", str(tmp_path / "ignored-library"))

    assert shelf_root_for({"references": {"dir": "references"}}) == work.resolve()
    store = shelf_from_config({"references": {"dir": "references"}, "max_items": 10})
    assert store.root == work.resolve()
    assert state_root() == state


def test_user_mode_keeps_existing_shelf_behavior(tmp_path, monkeypatch):
    monkeypatch.delenv("ADVERGE_STATE_DIR", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg-state"))
    monkeypatch.chdir(tmp_path)
    root = shelf_root_for({"references": {"dir": "shelf"}})
    assert root.is_relative_to(tmp_path / "xdg-state")
    assert root.name == "shelf"


def test_publish_guard_allows_only_the_workspace_marker():
    spec = importlib.util.spec_from_file_location(
        "check_tracked_data", ROOT / "scripts" / "check_tracked_data.py")
    gate = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(gate)

    assert gate.scan_path("design/data/work/.peerforge-workspace.json") == []
    for bad in ("design/data/work/sources/item.json",
                "design/data/work/uploads/doc.pdf",
                "design/data/work/wiki/page.md",
                "design/data/work/.peerforge-workspace.json.bak"):
        findings = gate.scan_path(bad)
        assert findings and "operator path" in findings[0], bad


def test_settings_workspace_api_open_status_and_switch(tmp_path):
    from gui.backend import settings_routes

    work = _marker_work(tmp_path)
    (work / "sources").mkdir()
    (work / "sources" / "kept.json").write_text("{}\n", encoding="utf-8")

    status, body = settings_routes.h_settings_workspace_open({"path": str(work)})
    assert status == 200
    payload = body["payload"]
    assert payload["mode"] == "design"
    assert payload["design_workspace"] == str(work.resolve())
    assert payload["active_path"] == str(work.resolve())
    assert payload["badge"] == "Local workspace"
    assert Path(payload["config_path"]) == config_path()

    status, shown = settings_routes.h_settings_workspace(None)
    assert status == 200 and shown["payload"]["mode"] == "design"

    # Invalid path is an explicit refusal naming the path, not a fallback.
    bad = tmp_path / "missing"
    status, refused = settings_routes.h_settings_workspace_open({"path": str(bad)})
    assert status == 400
    assert refused["error"] == "invalid_workspace"
    assert str(bad) in refused["reason"]

    # Switching back to user mode leaves the corpus untouched.
    status, switched = settings_routes.h_settings_workspace_use_user({})
    assert status == 200
    assert switched["payload"]["mode"] == "user"
    assert switched["payload"]["badge"] == "User data"
    assert (work / "sources" / "kept.json").is_file()
    assert json.loads(config_path().read_text(encoding="utf-8"))["mode"] == "user"

    for key in ("settings/workspace", "settings/workspace/open",
                "settings/workspace/use-user"):
        assert key in settings_routes.ROUTES_EXTENSION


def test_settings_ui_wires_workspace_controls_with_titles():
    page = (ROOT / "gui" / "frontend" / "settings-page.js").read_text(encoding="utf-8")
    for needle in (
        "/api/v3/settings/workspace",
        "/api/v3/settings/workspace/open",
        "/api/v3/settings/workspace/use-user",
        "Open workspace…",
        "Switch to user data",
        "Local workspace",
        "User data",
        "workspacePanel",
    ):
        assert needle in page, needle
    assert "alert(" not in page and "confirm(" not in page


def test_setup_notes_derive_workspace_and_resolver_paths():
    spec = importlib.util.spec_from_file_location(
        "setup_notes", ROOT / "scripts" / "setup_notes.py")
    notes = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(notes)

    text = notes.render()
    assert state_root_display() in text
    assert shelf_default_display() in text
    assert "--workspace PATH" in text
    assert "design/data/work" not in text
    assert "development/code" not in text
    tracked = (ROOT / "docs" / "setup-notes.md").read_text(encoding="utf-8")
    assert tracked == text
