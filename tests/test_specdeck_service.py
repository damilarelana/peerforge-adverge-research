"""SpecDeck optional system service: discovery, MCP probe and Connections card."""
from __future__ import annotations

import json
import os
import shutil
import stat
import sys
from pathlib import Path

import pytest

from adverge import specdeck

ROOT = Path(__file__).resolve().parents[1]


def _exec(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def _fake_install(tmp_path: Path) -> Path:
    root = tmp_path / "specdeck"
    plugin = root / "plugin"
    (plugin / "src").mkdir(parents=True)
    (plugin / "runtime").mkdir(parents=True)
    (plugin / "src" / "mcp-launch.mjs").write_text("// fake\n", encoding="utf-8")
    (plugin / "runtime" / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    (plugin / "plugin.json").write_text(json.dumps({
        "name": "specdeck", "version": "0.1.0",
        "repository": "https://github.com/oxpig/SpecDeck",
    }), encoding="utf-8")
    for name in ("specdeck", "experimental-analysis", "create-scientific-report",
                 "render-3d-molecules", "setup"):
        skill = plugin / "skills" / name
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: %s\n---\n" % name, encoding="utf-8")
    (root / "manifest.json").write_text(json.dumps({"commit": "abc123"}),
                                       encoding="utf-8")
    node_home = root / "node"
    node_home.mkdir()
    (node_home / "node-v22.23.4-linux-x64").mkdir()
    node = _exec(node_home / "node-v22.23.4-linux-x64" / "node",
                 "#!/bin/sh\necho v22.23.4\n")
    (node_home / "selected-node").write_text(str(node), encoding="utf-8")
    env_root = root / "science" / "environments" / "fp"
    active = env_root / "env-abc"
    (active / "environment" / "bin").mkdir(parents=True)
    python = _exec(active / "environment" / "bin" / "python",
                   "#!/bin/sh\nexit 0\n")
    (env_root / "active.json").write_text(json.dumps({
        "directory": "env-abc", "fingerprint": "fp",
    }), encoding="utf-8")
    (root / "bin").mkdir()
    mcp = _exec(root / "bin" / "specdeck-mcp", "#!/bin/sh\nexit 0\n")
    assert python.is_file() and mcp.is_file()
    return root


def _fake_mcp(tmp_path: Path) -> Path:
    script = tmp_path / "fake-specdeck-mcp"
    _exec(script, """#!%s
import json, sys
for line in sys.stdin:
    msg = json.loads(line)
    method = msg.get("method")
    if method == "initialize":
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {
            "protocolVersion": "2024-11-05",
            "serverInfo": {"name": "specdeck", "version": "0.1.0"}}}))
    elif method == "tools/list":
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {
            "tools": [{"name": "list_reports", "description": "List saved reports"},
                      {"name": "prepare_spectra", "description": "Prepare spectra"}]}}))
    elif method == "tools/call":
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {
            "structuredContent": {"reports": [], "total": 0}}}))
    sys.stdout.flush()
""" % sys.executable)
    return script


def test_status_reports_a_complete_install_without_starting_mcp(tmp_path):
    root = _fake_install(tmp_path)
    env = {
        "PEERFORGE_SPEC_DECK_ROOT": str(root),
        "PEERFORGE_SPEC_DECK_MCP": str(root / "bin" / "specdeck-mcp"),
        "PEERFORGE_SPEC_DECK_URL": "http://127.0.0.1:1",
        "PEERFORGE_SPEC_DECK_TOKEN_FILE": str(tmp_path / "missing-token"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
    }
    view = specdeck.status(env, home=tmp_path)
    assert view["installed"] and view["available"] and view["ready"], view
    assert view["version"] == "0.1.0" and view["commit"] == "abc123"
    assert view["node"]["version"] == "v22.23.4"
    assert view["science"]["ready"] is True
    assert view["skills"] == sorted(["specdeck", "experimental-analysis",
                                     "create-scientific-report",
                                     "render-3d-molecules", "setup"])
    assert view["library_root"] == str(tmp_path / "data" / "SpecDeck2" / "library")
    assert view["reports_root"] == str(tmp_path / "data" / "SpecDeck2" / "reports")
    assert view["mcp_config"]["mcpServers"]["specdeck"]["command"] == str(
        root / "bin" / "specdeck-mcp")
    assert view["no_daemon"] is True
    assert view["operator_path"] == "docs/SPEC_DECK_SERVICE.md"


def test_status_reports_service_store_when_warm_service_is_ready(tmp_path):
    root = _fake_install(tmp_path)
    env = {
        "PEERFORGE_SPEC_DECK_ROOT": str(root),
        "PEERFORGE_SPEC_DECK_MCP": str(root / "bin" / "specdeck-mcp"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
    }
    original = specdeck.service_status
    specdeck.service_status = lambda *a, **k: {
        "ok": True, "available": True, "ready": True,
        "library_root": "/var/lib/peerforge-specdeck/library",
        "reports_root": "/var/lib/peerforge-specdeck/reports",
    }
    try:
        view = specdeck.status(env, home=tmp_path)
    finally:
        specdeck.service_status = original
    assert view["library_root"] == "/var/lib/peerforge-specdeck/library"
    assert view["reports_root"] == "/var/lib/peerforge-specdeck/reports"
    assert view["local_library_root"] == str(tmp_path / "data" / "SpecDeck2" / "library")


def test_mcp_bridge_uses_warm_service_for_tools(monkeypatch):
    from adverge import specdeck_mcp

    monkeypatch.setattr(specdeck, "service_tools", lambda *a, **k: {
        "ok": True, "tools": [{"name": "list_reports", "description": "List"}]})
    monkeypatch.setattr(specdeck, "service_call", lambda name, args, *a, **k: {
        "ok": True, "result": {"structuredContent": {"total": 0}}})
    listed = specdeck_mcp.handle_message({"jsonrpc": "2.0", "id": 1,
                                           "method": "tools/list"})
    assert listed["result"]["tools"][0]["name"] == "list_reports"
    called = specdeck_mcp.handle_message({"jsonrpc": "2.0", "id": 2,
                                          "method": "tools/call",
                                          "params": {"name": "list_reports",
                                                     "arguments": {}}})
    assert called["result"]["structuredContent"]["total"] == 0
    assert specdeck_mcp.handle_message({"jsonrpc": "2.0", "method":
                                        "notifications/initialized"}) is None


def test_missing_install_is_a_named_refusal(tmp_path):
    env = {
        "PEERFORGE_SPEC_DECK_ROOT": str(tmp_path / "absent"),
        "PEERFORGE_SPEC_DECK_MCP": str(tmp_path / "absent" / "specdeck-mcp"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
    }
    view = specdeck.status(env, home=tmp_path)
    assert view["installed"] is False
    assert view["available"] is False and view["ready"] is False
    assert "not installed" in view["reason"]
    assert view["missing"]
    assert view["operator_path"] == "docs/SPEC_DECK_SERVICE.md"


def test_mcp_probe_lists_tools_and_calls_list_reports(tmp_path):
    fake = _fake_mcp(tmp_path)
    env = dict(os.environ)
    env["PEERFORGE_SPEC_DECK_MCP"] = str(fake)
    tools = specdeck.mcp_tools(env, timeout=10)
    assert tools["ok"] is True, tools
    assert tools["server"]["name"] == "specdeck"
    assert [row["name"] for row in tools["tools"]] == [
        "list_reports", "prepare_spectra"]
    reply = specdeck.mcp_call("list_reports", {}, environ=env, timeout=10)
    assert reply["ok"] is True
    assert reply["result"]["structuredContent"] == {"reports": [], "total": 0}


def test_mcp_probe_refuses_a_missing_command(tmp_path):
    env = dict(os.environ)
    env["PEERFORGE_SPEC_DECK_MCP"] = str(tmp_path / "missing")
    result = specdeck.mcp_tools(env, timeout=5)
    assert result["ok"] is False
    assert "not installed" in result["error"]
    assert result["tools"] == []


def test_route_and_connections_card_are_wired(monkeypatch):
    from gui.backend import main
    from gui.backend import specdeck_routes

    paths = {(entry["method"], entry["path"]) for entry in main.ROUTES.values()}
    assert ("GET", "/api/v3/specdeck/status") in paths
    monkeypatch.setattr(specdeck_routes.specdeck, "status", lambda: {
        "schema": "adverge-specdeck-client/1", "installed": True,
        "available": True, "ready": True, "version": "0.1.0",
        "mcp_command": ["/usr/local/bin/specdeck-mcp"],
        "mcp_config": {"mcpServers": {}}, "missing": [], "reason": "",
        "operator_path": "docs/SPEC_DECK_SERVICE.md",
    })
    code, body = specdeck_routes.h_status(None)
    assert code == 200 and body["payload"]["ready"] is True

    frontend = ROOT / "gui" / "frontend"
    html = (frontend / "connections.html").read_text(encoding="utf-8")
    js = (frontend / "connections.js").read_text(encoding="utf-8")
    assert 'id="pf-conn-specdeck"' in html
    assert 'id="pf-conn-specdeck-state"' in html
    assert '"/specdeck/status"' in js
    assert "Copy MCP config" in js


def test_cli_parser_resolves_status():
    parser = specdeck.build_parser()
    args = parser.parse_args(["status"])
    assert args.action == "status"


@pytest.mark.skipif(
    not (Path("/opt/specdeck/plugin/plugin.json").is_file()
         and (Path("/usr/bin/specdeck-mcp").is_file()
              or Path("/usr/local/bin/specdeck-mcp").is_file())),
    reason="system-wide SpecDeck install is not present",
)
def test_system_install_is_ready_and_probes_real_mcp(tmp_path):
    env = dict(os.environ)
    env["HOME"] = str(tmp_path)
    env["XDG_DATA_HOME"] = str(tmp_path / "data")
    env["PEERFORGE_SPEC_DECK_SERVICE"] = "0"
    view = specdeck.status(env, home=tmp_path)
    assert view["installed"] and view["available"] and view["ready"], view
    tools = specdeck.mcp_tools(env, timeout=30)
    assert tools["ok"] is True, tools
    names = {row["name"] for row in tools["tools"]}
    assert {"prepare_spectra", "list_reports", "open_report"} <= names
    reply = specdeck.mcp_call("list_reports", {}, environ=env, timeout=30)
    assert reply["ok"] is True, reply
    assert reply["result"]["structuredContent"]["result"]["total"] >= 0
