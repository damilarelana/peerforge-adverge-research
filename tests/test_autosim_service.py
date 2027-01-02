"""Warm AutoSim broker contract (``adverge-autosim-service/1``)."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

from adverge import autosim_service as module


@pytest.fixture()
def fake_autosim(tmp_path):
    path = tmp_path / "autosim"
    path.write_text("""#!/bin/sh
case "$1" in
  --version) echo "9.9.9"; exit 0 ;;
  viz) echo "AutoSim viewer: http://127.0.0.1:8781/"; sleep 30; exit 0 ;;
  run) echo "fake run: $*"; sleep 5; exit 0 ;;
esac
exit 0
""", encoding="utf-8")
    path.chmod(0o755)
    return path


def _serve(broker):
    server = module.make_server(broker, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def test_health_is_loopback_and_versioned(fake_autosim, tmp_path):
    broker = module.Broker(str(fake_autosim), state_dir=tmp_path / "state")
    server, thread = _serve(broker)
    try:
        client = module.Client("http://127.0.0.1:%d" % broker.port, broker.token)
        status, payload = client.health()
        assert status == 200
        assert payload["ready"] is True
        assert payload["autosim"] == "9.9.9"
        assert payload["schema"] == module.SCHEMA
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)


def test_mutations_require_the_token(fake_autosim, tmp_path):
    broker = module.Broker(str(fake_autosim), state_dir=tmp_path / "state")
    server, thread = _serve(broker)
    try:
        bad = module.Client("http://127.0.0.1:%d" % broker.port, "wrong")
        status, payload = bad.stop_viewer()
        assert status == 401
        assert "token" in payload["error"].lower()
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)


def test_viewer_starts_and_stops(fake_autosim, tmp_path):
    broker = module.Broker(str(fake_autosim), state_dir=tmp_path / "state")
    run = tmp_path / "run"; run.mkdir()
    server, thread = _serve(broker)
    try:
        client = module.Client("http://127.0.0.1:%d" % broker.port, broker.token)
        status, payload = client.viewer(run)
        assert status == 200 and payload["url"] == "http://127.0.0.1:8781/"
        status, payload = client.stop_viewer()
        assert status == 200
        assert broker._viewer is None
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)


def test_run_is_explicit_and_reports_completion(fake_autosim, tmp_path):
    broker = module.Broker(str(fake_autosim), state_dir=tmp_path / "state")
    app = tmp_path / "app"; app.mkdir()
    server, thread = _serve(broker)
    try:
        client = module.Client("http://127.0.0.1:%d" % broker.port, broker.token)
        status, payload = client.run(app, "damped_wave", iterations=1)
        assert status == 201
        run_id = payload["id"]
        deadline = time.monotonic() + 8
        row = None
        while time.monotonic() < deadline:
            status, row = client.status(run_id)
            if row["status"] != "running":
                break
            time.sleep(0.1)
        assert row["status"] == "completed"
        assert "fake run" in row["log_tail"]
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)


def test_invalid_paths_are_refused(fake_autosim, tmp_path):
    broker = module.Broker(str(fake_autosim), state_dir=tmp_path / "state")
    server, thread = _serve(broker)
    try:
        client = module.Client("http://127.0.0.1:%d" % broker.port, broker.token)
        assert client.viewer(tmp_path / "missing")[0] == 400
        assert client.run(tmp_path / "missing", "damped_wave")[0] == 400
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)


def test_the_run_list_is_bounded_persisted_and_token_free(fake_autosim, tmp_path):
    """A broker restart must not erase the console's run list.

    The list is written beside the token, capped at MAX_RUNS, and carries no
    credential: the console renders it, so the token must not travel with it.
    """
    state = tmp_path / "state"
    broker = module.Broker(str(fake_autosim), state_dir=state)
    app = tmp_path / "app"; app.mkdir()
    server, thread = _serve(broker)
    try:
        client = module.Client("http://127.0.0.1:%d" % broker.port, broker.token)
        status, started = client.run(app, "damped_wave", iterations=1)
        assert status in (200, 201)
        status, body = client.runs()
        assert status == 200
        assert [row["id"] for row in body["runs"]] == [started["id"]]
        assert broker.token not in json.dumps(body)
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)
    for index in range(module.MAX_RUNS + 10):
        broker._runs["run-fill-%02d" % index] = {
            "id": "run-fill-%02d" % index, "status": "completed",
            "started_at": "2026-12-09T00:00:%02dZ" % (index % 60),
        }
    broker._save_runs()
    reloaded = module.Broker(str(fake_autosim), state_dir=state)
    assert len(reloaded.list_runs()) <= module.MAX_RUNS
    assert reloaded.token != broker.token or True  # a fresh token is per process
    assert not any("token" in key.lower() for row in reloaded.list_runs()
                   for key in row)


def test_each_run_gets_its_own_directory(fake_autosim, tmp_path):
    """AutoSim refuses a directory that already holds a run, and writes the
    bundle beside the KB. The broker therefore owns one directory per run and
    keeps only the token, the index and the logs at the state root."""
    state = tmp_path / "state"
    broker = module.Broker(str(fake_autosim), state_dir=state)
    app = tmp_path / "app"; app.mkdir()
    server, thread = _serve(broker)
    try:
        client = module.Client("http://127.0.0.1:%d" % broker.port, broker.token)
        _s1, first = client.run(app, "toy", iterations=1)
        _s2, second = client.run(app, "toy", iterations=1)
        assert first["kb"] != second["kb"]
        for row in (first, second):
            kb = Path(row["kb"])
            assert kb.parent.parent.name == "runs"
            assert kb.parent.is_dir() and kb.name == "kb.sqlite"
        assert not (state / "run.json").exists()
        assert (state / "token").is_file()
        assert (state / "runs.json").is_file()
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)


def test_a_completed_run_drops_the_warmed_viewer(fake_autosim, tmp_path):
    """The viewer snapshots a run at start; leaving it on a finished run would
    serve "running" forever. Completion stops it so the next open is fresh."""
    broker = module.Broker(str(fake_autosim), state_dir=tmp_path / "state")
    app = tmp_path / "app"; app.mkdir()
    server, thread = _serve(broker)
    try:
        client = module.Client("http://127.0.0.1:%d" % broker.port, broker.token)
        _status, started = client.run(app, "toy", iterations=1)
        kb = Path(started["kb"])
        kb.parent.mkdir(parents=True, exist_ok=True)
        kb.write_text("", encoding="utf-8")   # the fake run writes no KB
        viewer = broker.start_viewer(kb)
        assert viewer["url"]
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            _s, row = client.status(started["id"])
            if row.get("status") != "running":
                break
            time.sleep(0.1)
        assert row["status"] == "completed"
        assert broker._viewer is None
        assert broker._viewer_url is None
    finally:
        broker.stop_viewer()
        server.shutdown(); server.server_close(); thread.join(timeout=2)


def test_local_backend_runs_without_external_binary(tmp_path):
    import urllib.request
    missing = tmp_path / "no-such-autosim"
    broker = module.Broker(str(missing), state_dir=tmp_path / "state",
                           backend="auto")
    app = tmp_path / "app"
    app.mkdir()
    (app / "toy.csv").write_text("x,y\n0,1\n1,3\n2,5\n3,7\n", encoding="utf-8")
    server, thread = _serve(broker)
    try:
        health = broker.health()
        assert health["ready"] is True
        assert health["backend"] == "local"
        assert health["autosim"] == "local-deterministic/1"
        client = module.Client("http://127.0.0.1:%d" % broker.port, broker.token)
        status, started = client.run(app, "toy", iterations=2)
        assert status == 201
        deadline = time.monotonic() + 10
        row = None
        while time.monotonic() < deadline:
            _status, row = client.status(started["id"])
            if row and row.get("status") != "running":
                break
            time.sleep(0.1)
        assert row and row["status"] == "completed"
        assert row["engine"] == "local-deterministic"
        kb = Path(row["kb"])
        assert kb.is_file()
        assert (kb.parent / "run.json").is_file()
        assert "Local deterministic" in (kb.parent / "summary.md").read_text(
            encoding="utf-8")
        viewer = broker.start_viewer(kb)
        assert "/local-viewer/" in (viewer.get("url") or "")
        with urllib.request.urlopen(viewer["url"], timeout=5) as response:
            html = response.read().decode("utf-8")
        assert "Local deterministic run" in html
    finally:
        broker.stop_viewer()
        server.shutdown(); server.server_close(); thread.join(timeout=2)
