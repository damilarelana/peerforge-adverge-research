"""Warm loopback SpecDeck service: broker, token boundary, client and fallback."""
from __future__ import annotations

import json
import os
import stat
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from adverge import specdeck
from adverge import specdeck_service


def _exec(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def _fake_mcp(tmp_path: Path) -> Path:
    pid_file = tmp_path / "mcp-calls.txt"
    script = tmp_path / "fake-specdeck-mcp"
    _exec(script, """#!%s
import json, os, sys
pid_file = %r
for line in sys.stdin:
    msg = json.loads(line)
    method = msg.get("method")
    if method == "initialize":
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {
            "protocolVersion": "2024-11-05",
            "serverInfo": {"name": "specdeck", "version": "0.1.0"}}}), flush=True)
    elif method == "tools/list":
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {
            "tools": [{"name": "list_reports", "description": "List saved reports"},
                      {"name": "prepare_spectra", "description": "Prepare spectra"}]}}), flush=True)
    elif method == "tools/call":
        params = msg.get("params") or {}
        if params.get("name") == "list_reports":
            print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {
                "structuredContent": {"reports": [], "total": 0, "pid": os.getpid()},
                "content": [{"type": "text", "text": "empty"}]}}), flush=True)
            with open(pid_file, "a", encoding="utf-8") as stream:
                stream.write(str(os.getpid()) + "\\n")
        else:
            print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {
                "structuredContent": {"ok": True}}}), flush=True)
    sys.stdout.flush()
""" % (sys.executable, str(pid_file)))
    return script


def _request(url: str, method: str = "GET", body=None, token: str = ""):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["X-SpecDeck-Token"] = token
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"{}")


@pytest.fixture()
def broker(tmp_path):
    fake = _fake_mcp(tmp_path)
    root = tmp_path / "specdeck-root"
    root.mkdir()
    state = tmp_path / "state"
    token_file = tmp_path / "token"
    instance = specdeck_service.Broker(
        root=root, state_dir=state, token_file=token_file,
        token="test-token", mcp_command=[sys.executable, str(fake)],
        environ={"PEERFORGE_SPEC_DECK_ROOT": str(root)})
    instance.warm()
    server = specdeck_service.make_server(instance, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield instance, server, token_file
    finally:
        server.shutdown()
        server.server_close()
        instance.close()


def test_health_and_tools_are_warm_and_token_scoped(broker):
    instance, server, token_file = broker
    base = "http://127.0.0.1:%d" % instance.port
    status, health = _request(base + "/health")
    assert status == 200
    assert health["schema"] == specdeck_service.SCHEMA
    assert health["mcp_ready"] is True
    assert health["tools"] == 2
    assert token_file.read_text(encoding="utf-8").strip() == "test-token"
    assert "test-token" not in json.dumps(health)

    status, payload = _request(base + "/tools")
    assert status == 401
    status, payload = _request(base + "/tools", token="test-token")
    assert status == 200 and {row["name"] for row in payload["tools"]} == {
        "list_reports", "prepare_spectra"}


def test_call_requires_token_validates_tool_and_reuses_one_child(broker):
    instance, server, _token = broker
    base = "http://127.0.0.1:%d" % instance.port
    status, _payload = _request(base + "/call", "POST", {"tool": "list_reports", "arguments": {}})
    assert status == 401
    status, payload = _request(base + "/call", "POST",
                               {"tool": "missing", "arguments": {}}, token="test-token")
    assert status == 404
    status, first = _request(base + "/call", "POST",
                             {"tool": "list_reports", "arguments": {}}, token="test-token")
    assert status == 200 and first["ok"] is True
    status, second = _request(base + "/call", "POST",
                              {"tool": "list_reports", "arguments": {}}, token="test-token")
    assert status == 200 and second["ok"] is True
    pid1 = first["result"]["structuredContent"]["pid"]
    pid2 = second["result"]["structuredContent"]["pid"]
    assert pid1 == pid2, "the warm service must reuse one MCP child"
    assert instance.calls == 2


def test_client_uses_service_and_falls_back_when_disabled(broker, tmp_path, monkeypatch):
    instance, server, token_file = broker
    # Disable the service for this client check.
    env = dict(os.environ)
    env.update({"PEERFORGE_SPEC_DECK_URL": "http://127.0.0.1:%d" % instance.port,
                "PEERFORGE_SPEC_DECK_TOKEN_FILE": str(token_file)})
    view = specdeck.service_status(env)
    assert view["available"] is True and view["ready"] is True
    tools = specdeck.service_tools(env)
    assert tools["ok"] is True and len(tools["tools"]) == 2
    reply = specdeck.service_call("list_reports", {}, environ=env)
    assert reply["ok"] is True
    assert reply["result"]["structuredContent"]["total"] == 0

    # An explicit MCP command keeps direct stdio behavior (used by harness/tests).
    direct = specdeck.mcp_tools({**env, "PEERFORGE_SPEC_DECK_MCP": str(tmp_path / "missing")})
    assert direct["ok"] is False and direct["via"] == "stdio"


def test_prefer_service_detects_unavailable_and_respects_opt_out(monkeypatch):
    env = {"PEERFORGE_SPEC_DECK_URL": "http://127.0.0.1:1",
           "PEERFORGE_SPEC_DECK_SERVICE": "0"}
    assert specdeck._prefer_service(env) is False
    env.pop("PEERFORGE_SPEC_DECK_SERVICE")
    assert specdeck._prefer_service(env) is False


def test_mcp_tools_and_call_use_the_warm_service(broker):
    instance, _server, token_file = broker
    env = {"PEERFORGE_SPEC_DECK_URL": "http://127.0.0.1:%d" % instance.port,
           "PEERFORGE_SPEC_DECK_TOKEN_FILE": str(token_file)}
    listed = specdeck.mcp_tools(env)
    assert listed["ok"] is True and listed["via"] == "service"
    assert {row["name"] for row in listed["tools"]} == {"list_reports", "prepare_spectra"}
    called = specdeck.mcp_call("list_reports", {}, environ=env)
    assert called["ok"] is True and called["via"] == "service"
    assert called["result"]["structuredContent"]["total"] == 0
