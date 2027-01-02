"""Program discovery routes: four calls, four rules.

A read never starts a search, the browser sends an application *name* (never a
path), no payload carries the broker token, and a missing broker/runtime is a
named refusal with the operator path rather than a dead button.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

from adverge import autosim_service as service
from gui.backend import autosim_routes as routes


@pytest.fixture()
def fake_autosim(tmp_path):
    path = tmp_path / "autosim"
    path.write_text("""#!/bin/sh
case "$1" in
  --version) echo "9.9.9"; exit 0 ;;
  viz) echo "AutoSim viewer: http://127.0.0.1:8781/"; sleep 30; exit 0 ;;
  run)
    prev=""
    kb=""
    for a in "$@"; do
      [ "$prev" = "--kb" ] && kb="$a"
      prev="$a"
    done
    [ -n "$kb" ] && : > "$kb"
    echo "fake run: $*"
    exit 0 ;;
esac
exit 0
""", encoding="utf-8")
    path.chmod(0o755)
    return path


@pytest.fixture()
def broker(fake_autosim, tmp_path):
    instance = service.Broker(str(fake_autosim), state_dir=tmp_path / "broker-state")
    server = service.make_server(instance, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield instance
    instance.stop_viewer()
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


@pytest.fixture()
def pointed(monkeypatch, broker, tmp_path):
    monkeypatch.setenv("PEERFORGE_AUTOSIM_URL", "http://127.0.0.1:%d" % broker.port)
    monkeypatch.setenv("PEERFORGE_AUTOSIM_TOKEN", broker.token)
    state = tmp_path / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "provider_records.json").write_text(json.dumps({"providers": [{
        "id": "acme", "provider": "acme", "display_name": "Acme",
        "base_url": "https://acme.example.test/v1",
        "api_protocol": "openai-chat", "api_key_env": "ACME_KEY",
        "key_required": False, "model": "model-a",
        "models": [{"id": "model-a"}]}]}))
    (state / "harness_mappings.json").write_text(json.dumps({"mappings": {
        "pi": {"provider_id": "acme", "model_id": "model-a", "enabled": True}}}))
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(state))
    return broker


def _make_app(monkeypatch, tmp_path, name="toy"):
    root = tmp_path / "state" / "autosim" / "apps"
    (root / name).mkdir(parents=True)
    return root / name


# ------------------------------------------------------------------- status
def test_status_without_a_broker_is_a_named_gap_not_an_error(monkeypatch, tmp_path):
    monkeypatch.delenv("PEERFORGE_AUTOSIM_TOKEN", raising=False)
    monkeypatch.delenv("PEERFORGE_AUTOSIM_TOKEN_FILE", raising=False)
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    status, body = routes.h_status(None)
    assert status == 200
    payload = body["payload"]
    assert payload["available"] is False
    assert payload["reason"]
    assert payload["operator_path"] == routes.DOC
    assert payload["runs"] == []
    assert payload["apps"] == []
    assert payload["limits"] == {"iterations": [1, routes.autosim_client.MAX_ITERATIONS]}


def test_status_reads_the_broker_and_lists_apps(pointed, monkeypatch, tmp_path):
    app = _make_app(monkeypatch, tmp_path)
    status, body = routes.h_status(None)
    payload = body["payload"]
    assert status == 200
    assert payload["available"] is True and payload["ready"] is True
    assert payload["autosim"] == "9.9.9"
    assert [row["name"] for row in payload["apps"]] == [app.name]
    assert all(row["path"] == str(app) for row in payload["apps"])
    assert pointed.token not in json.dumps(body)


def test_a_read_never_starts_a_run(pointed):
    before = points = dict(pointed._runs)
    status, _body = routes.h_status(None)
    assert status == 200 and points == before


# ------------------------------------------------------------------ discover
def test_discover_without_a_broker_is_503(monkeypatch, tmp_path):
    monkeypatch.delenv("PEERFORGE_AUTOSIM_TOKEN", raising=False)
    monkeypatch.delenv("PEERFORGE_AUTOSIM_TOKEN_FILE", raising=False)
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    status, body = routes.h_discover({"app": "toy", "dataset": "d"})
    assert status == 503
    assert body["error"] == "autosim_unavailable"
    assert body["operator_path"] == routes.DOC


@pytest.mark.parametrize("name", ["../escape", "/etc", "a/b", ""])
def test_discover_refuses_a_path_instead_of_a_name(pointed, monkeypatch, tmp_path, name):
    _make_app(monkeypatch, tmp_path)
    status, body = routes.h_discover({"app": name, "dataset": "d"})
    assert status == 400
    assert body["error"] == "app_unknown"


def test_discover_refuses_an_unknown_app_and_lists_the_known_ones(pointed, monkeypatch,
                                                                 tmp_path):
    _make_app(monkeypatch, tmp_path)
    status, body = routes.h_discover({"app": "nope", "dataset": "d"})
    assert status == 400 and body["error"] == "app_unknown"
    assert body["apps"] == ["toy"]


def test_discover_requires_a_dataset(pointed, monkeypatch, tmp_path):
    _make_app(monkeypatch, tmp_path)
    status, body = routes.h_discover({"app": "toy", "dataset": "  "})
    assert status == 400 and body["error"] == "dataset_required"


@pytest.mark.parametrize("value", [0, 21, -3, "two"])
def test_discover_refuses_a_bad_iteration_count(pointed, monkeypatch, tmp_path, value):
    _make_app(monkeypatch, tmp_path)
    payload = {"app": "toy", "dataset": "toy"}
    if value is not None:
        payload["iterations"] = value
    status, body = routes.h_discover(payload)
    assert status == 400 and body["error"] == "bad_iterations"


def test_discover_starts_one_run_with_the_resolved_directory(pointed, monkeypatch,
                                                             tmp_path):
    app = _make_app(monkeypatch, tmp_path)
    status, body = routes.h_discover({"app": "toy", "dataset": "toy", "iterations": 2})
    assert status == 201
    payload = body["payload"]
    assert payload["app"] == "toy" and payload["dataset"] == "toy"
    assert payload["iterations"] == 2
    row = pointed._runs[payload["run_id"]]
    assert row["app"] == str(app)
    assert row["dataset"] == "toy" and row["iterations"] == 2
    assert pointed.token not in json.dumps(body)


# -------------------------------------------------------------------- viewer
def test_viewer_needs_a_run_id(pointed):
    status, body = routes.h_viewer({})
    assert status == 400 and body["error"] == "run_required"


def test_viewer_refuses_an_unknown_run(pointed):
    status, body = routes.h_viewer({"run_id": "run-nope"})
    assert status == 404 and body["error"] == "broker_refused"


def test_viewer_starts_and_stops(pointed, monkeypatch, tmp_path):
    _make_app(monkeypatch, tmp_path)
    _s, started = routes.h_discover({"app": "toy", "dataset": "toy"})
    run_id = started["payload"]["run_id"]
    deadline = time.monotonic() + 5
    while pointed._runs[run_id]["status"] == "running" and time.monotonic() < deadline:
        time.sleep(0.05)
    status, body = routes.h_viewer({"run_id": run_id})
    assert status == 200
    assert body["payload"]["url"] == "http://127.0.0.1:8781/"
    status, body = routes.h_viewer({"run_id": run_id, "action": "stop"})
    assert status == 200 and body["payload"]["action"] == "stop"


def test_viewer_refuses_an_unknown_action(pointed, monkeypatch, tmp_path):
    _make_app(monkeypatch, tmp_path)
    _s, started = routes.h_discover({"app": "toy", "dataset": "toy"})
    status, body = routes.h_viewer({"run_id": started["payload"]["run_id"],
                                    "action": "destroy"})
    assert status == 400


# ------------------------------------------------------------------- handoff
def _wait(client, run_id, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        _code, row = client.status(run_id)
        if row.get("status") in ("completed", "failed"):
            return row
        time.sleep(0.05)
    raise AssertionError("the fake run did not finish")


def test_handoff_writes_a_task_once(pointed, monkeypatch, tmp_path):
    monkeypatch.setattr(routes, "_tasks_root", lambda: tmp_path / "tasks")
    _make_app(monkeypatch, tmp_path)
    _s, started = routes.h_discover({"app": "toy", "dataset": "toy"})
    run_id = started["payload"]["run_id"]
    holder = service.Client("http://127.0.0.1:%d" % pointed.port, pointed.token)
    row = _wait(holder, run_id)
    assert row["status"] == "completed"
    status, body = routes.h_handoff({"run_id": run_id})
    assert status == 201
    task = Path(body["payload"]["task_dir"])
    assert task == tmp_path / "tasks" / ("autosim-" + run_id)
    report = (task / "final" / "stage_output.md").read_text(encoding="utf-8")
    assert "Open the full AutoSim viewer" in report
    assert (task / "result.json").is_file()
    assert (task / "autosim.json").is_file()
    record = json.loads((task / "report.json").read_text(encoding="utf-8"))
    assert record["external_handoff"] is True
    assert record["engine"] == "autosim"
    assert record["viewer_url"] == "http://127.0.0.1:8781/"
    text = json.dumps(record["synthesis"])
    assert "http://127.0.0.1:8781/" in text
    assert "Open the full AutoSim viewer" in text
    status, body = routes.h_handoff({"run_id": run_id})
    assert status == 409 and body["error"] == "handoff_refused"


def test_the_library_reads_the_handoff_without_a_model_call(pointed, monkeypatch,
                                                           tmp_path):
    """Opening an external hand-off must not spend a model call."""
    from gui.backend import research_ux_routes

    def explode(*args, **kwargs):
        raise AssertionError("the direct-answer floor ran on an external hand-off")

    monkeypatch.setattr(research_ux_routes, "_tasks_dir", lambda: tmp_path / "tasks")
    monkeypatch.setattr(routes, "_tasks_root", lambda: tmp_path / "tasks")
    monkeypatch.setattr("adverge.retrieval.direct_answer.maybe", explode)
    _make_app(monkeypatch, tmp_path)
    _s, started = routes.h_discover({"app": "toy", "dataset": "toy"})
    run_id = started["payload"]["run_id"]
    holder = service.Client("http://127.0.0.1:%d" % pointed.port, pointed.token)
    _wait(holder, run_id)
    assert routes.h_handoff({"run_id": run_id})[0] == 201
    status, body = research_ux_routes.h_research_final_output(
        {"task_id": "autosim-" + run_id})
    assert status == 200
    payload = body["payload"]
    assert payload["kind"] == "text"
    assert payload["synthesis"]["sections"]
    assert payload["floor"]["needed"] is False
    assert payload["floor"]["reason"] == "external_handoff"


def test_handoff_refuses_a_run_that_is_not_complete(pointed):
    status, body = routes.h_handoff({"run_id": "run-nope"})
    assert status == 404


# --------------------------------------------------------------------- wiring
def test_routes_are_registered_on_the_stdlib_router():
    from gui.backend import main

    paths = {(entry["method"], entry["path"]) for entry in main.ROUTES.values()}
    assert ("GET", "/api/v3/autosim/status") in paths
    assert ("POST", "/api/v3/autosim/discover") in paths
    assert ("POST", "/api/v3/autosim/viewer") in paths
    assert ("POST", "/api/v3/autosim/handoff") in paths


def test_the_page_ships_the_card_and_never_asks_for_a_token():
    frontend = Path(__file__).resolve().parents[1] / "gui" / "frontend"
    html = (frontend / "connections.html").read_text(encoding="utf-8")
    js = (frontend / "connections.js").read_text(encoding="utf-8")
    assert 'id="pf-conn-autosim-form"' in html
    # The form starts hidden: without JavaScript and without a broker there is
    # no button to press, not a button that fails.
    start = html.index('id="pf-conn-autosim-form"')
    assert "hidden" in html[start:start + 200]
    assert 'var API = "/api/v3";' in js
    for path in ("status", "discover", "viewer", "handoff"):
        assert '"/autosim/%s"' % path in js
    assert "X-AutoSim-Token" not in js
    assert "PEERFORGE_AUTOSIM_TOKEN" not in js
    assert "type=\"password\"" not in html


# ------------------------------------------------------------------ agent pin
def test_the_default_pin_is_inherit_and_reports_the_agent(pointed, monkeypatch, tmp_path):
    status, body = routes.h_status(None)
    payload = body["payload"]
    assert status == 200
    assert payload["pin"]["mode"] == "inherit"
    assert payload["resolved"]["ok"] is True
    assert payload["resolved"]["agent"].startswith("pi:")


def test_an_unverified_model_needs_the_explicit_override(pointed, monkeypatch, tmp_path):
    status, body = routes.h_agent_save({"mode": "model", "provider": "nvidia",
                                        "model": "not-in-any-record"})
    assert status == 409
    assert body["error"] == "unverified_model"
    status, body = routes.h_agent_save({"mode": "model", "provider": "nvidia",
                                        "model": "not-in-any-record",
                                        "allow_unverified": True})
    assert status == 200
    assert body["payload"]["pin"]["mode"] == "model"


def test_a_disabled_pin_refuses_a_discovery(pointed, monkeypatch, tmp_path):
    _make_app(monkeypatch, tmp_path)
    routes.h_agent_save({"mode": "disabled"})
    status, body = routes.h_discover({"app": "toy", "dataset": "damped_wave",
                                      "iterations": 1})
    assert status == 409
    assert body["error"] == "agent_unresolved"


def test_a_discovery_freezes_the_resolved_agent(pointed, monkeypatch, tmp_path):
    _make_app(monkeypatch, tmp_path)
    captured = {}

    def fake_start(environ, app, dataset, iterations, agent=""):
        captured["agent"] = agent
        return 201, {"id": "run-test", "status": "running", "agent": agent}

    monkeypatch.setattr(routes.autosim_client, "start", fake_start)
    status, body = routes.h_discover({"app": "toy", "dataset": "damped_wave",
                                      "iterations": 1})
    assert status == 201
    payload = body["payload"]
    assert captured["agent"] == payload["agent"]
    assert payload["agent"].startswith("pi:")
    assert payload["agent_source"] == "inherit"
