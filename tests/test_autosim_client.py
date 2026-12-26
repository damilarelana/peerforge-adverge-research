"""The console's AutoSim seam (``adverge-autosim-client/1``).

Two facts are separate and the tests keep them separate: *available* (a token
this process can read and a broker that answers) and *ready* (the broker's
AutoSim runtime answers ``--version``). The payload must never carry the token,
and an application directory is resolved from a name under a configured root —
never from a path a browser sent.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from adverge import autosim_client as seam
from adverge import autosim_service as service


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
    server = service.make_server(broker, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _stop(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


def _point(monkeypatch, broker):
    monkeypatch.setenv("PEERFORGE_AUTOSIM_URL", "http://127.0.0.1:%d" % broker.port)
    monkeypatch.setenv("PEERFORGE_AUTOSIM_TOKEN", broker.token)


# ------------------------------------------------------------------ config
def test_broker_url_defaults_to_loopback_and_never_invents_a_remote_host():
    assert seam.broker_url({}) == "http://127.0.0.1:8795"
    assert seam.broker_url({"PEERFORGE_AUTOSIM_URL": " http://127.0.0.1:9000/ "}) \
        == "http://127.0.0.1:9000"
    assert seam.broker_url({"PEERFORGE_AUTOSIM_URL": ""}) == seam.DEFAULT_URL


def test_token_candidates_put_the_system_broker_first(tmp_path):
    rows = seam.token_candidates({}, home=tmp_path)
    assert rows[0] == ("system broker", seam.SYSTEM_STATE / "token")
    assert rows[-1] == ("user broker", tmp_path / ".local" / "state"
                        / "peerforge-autosim" / "token")


def test_an_explicit_token_file_is_tried_first(tmp_path):
    rows = seam.token_candidates({"PEERFORGE_AUTOSIM_TOKEN_FILE": str(tmp_path / "t")},
                                 home=tmp_path)
    assert rows[0] == ("PEERFORGE_AUTOSIM_TOKEN_FILE", tmp_path / "t")


def test_resolve_reads_the_first_token_file_and_names_it(tmp_path):
    state = tmp_path / "var"
    state.mkdir()
    (state / "token").write_text("s3cret\n", encoding="utf-8")
    resolved = seam.resolve({"PEERFORGE_AUTOSIM_TOKEN_FILE": str(state / "token")},
                            home=tmp_path)
    assert resolved["token"] == "s3cret"
    assert resolved["token_source"] == "PEERFORGE_AUTOSIM_TOKEN_FILE"
    assert resolved["missing"] == []


def test_resolve_prefers_the_environment_and_says_so(tmp_path):
    resolved = seam.resolve({"PEERFORGE_AUTOSIM_TOKEN": "env-token"}, home=tmp_path)
    assert resolved["token"] == "env-token"
    assert resolved["token_source"] == "environment"


def test_no_token_is_a_named_gap_with_every_path(tmp_path):
    resolved = seam.resolve({}, home=tmp_path)
    assert resolved["token"] is None
    assert resolved["missing"] == ["broker token"]
    assert str(seam.SYSTEM_STATE / "token") in resolved["token_candidates"]


# ------------------------------------------------------------- availability
def test_without_a_token_the_card_names_the_system_path(tmp_path):
    view = seam.availability({}, home=tmp_path)
    assert view["available"] is False and view["ready"] is False
    assert str(seam.SYSTEM_STATE / "token") in view["reason"]
    assert view["missing"] == ["broker token"]
    assert view["operator_path"] == seam.DOC
    assert "runs" in view and view["runs"] == []


def test_a_token_without_a_broker_is_unavailable_and_says_why(tmp_path, monkeypatch):
    token = tmp_path / "token"
    token.write_text("t", encoding="utf-8")
    monkeypatch.setenv("PEERFORGE_AUTOSIM_TOKEN_FILE", str(token))
    monkeypatch.setenv("PEERFORGE_AUTOSIM_URL", "http://127.0.0.1:9")
    view = seam.availability()
    assert view["available"] is False
    assert "did not answer" in view["reason"]
    assert view["missing"] == ["broker at http://127.0.0.1:9"]


def test_a_live_broker_is_available_and_ready(fake_autosim, tmp_path, monkeypatch):
    broker = service.Broker(str(fake_autosim), agent="pi:acme/model-a",
                            state_dir=tmp_path / "state")
    server, thread = _serve(broker)
    try:
        _point(monkeypatch, broker)
        view = seam.availability()
        assert view["available"] is True and view["ready"] is True
        assert view["autosim"] == "9.9.9"
        assert view["agent"] == "pi:acme/model-a"
        assert broker.token not in json.dumps(view)
    finally:
        _stop(server, thread)


def test_a_broker_without_its_runtime_is_available_but_not_ready(tmp_path, monkeypatch):
    missing = tmp_path / "no-such-autosim"
    broker = service.Broker(str(missing), state_dir=tmp_path / "state",
                            backend="external")
    server, thread = _serve(broker)
    try:
        _point(monkeypatch, broker)
        view = seam.availability()
        assert view["available"] is True
        assert view["ready"] is False
        assert "autosim_provision.py" in view["reason"]
        assert "autosim binary" in view["missing"]
    finally:
        _stop(server, thread)


def test_a_broker_without_external_runtime_auto_uses_local_backend(tmp_path, monkeypatch):
    missing = tmp_path / "no-such-autosim"
    broker = service.Broker(str(missing), state_dir=tmp_path / "state",
                            backend="auto")
    server, thread = _serve(broker)
    try:
        _point(monkeypatch, broker)
        view = seam.availability()
        assert view["available"] is True
        assert view["ready"] is True
        assert view["autosim"] == "local-deterministic/1"
    finally:
        _stop(server, thread)


def test_the_run_list_crosses_the_seam_without_a_token(fake_autosim, tmp_path,
                                                      monkeypatch):
    broker = service.Broker(str(fake_autosim), state_dir=tmp_path / "state")
    app = tmp_path / "app"
    app.mkdir()
    server, thread = _serve(broker)
    try:
        _point(monkeypatch, broker)
        holder = service.Client(seam.broker_url(), broker.token)
        code, started = holder.run(app, "toy", iterations=1)
        assert code in (200, 201)
        view = seam.availability()
        assert [row["id"] for row in view["runs"]] == [started["id"]]
        assert broker.token not in json.dumps(view)
    finally:
        _stop(server, thread)


# ---------------------------------------------------------------- app names
def test_apps_lists_only_directories_with_safe_names(tmp_path):
    root = tmp_path / "apps"
    root.mkdir()
    (root / "probe-one").mkdir()
    (root / "probe.two").mkdir()
    (root / "not a name").mkdir()
    (root / ".hidden").mkdir()
    (root / "a-file").write_text("x", encoding="utf-8")
    rows = seam.apps([root])
    assert [row["name"] for row in rows] == ["probe-one", "probe.two"]
    assert rows[0]["path"] == str(root / "probe-one")


def test_an_application_repository_resolves_to_its_autosim_subdirectory(tmp_path):
    """`autosim example copy` produces `<repo>/autosim`; that is what --app takes."""
    root = tmp_path / "apps"
    repo = root / "damped-wave"
    (repo / "autosim").mkdir(parents=True)
    rows = seam.apps([root])
    assert rows == [{"name": "damped-wave", "root": str(root),
                     "repo": str(repo), "path": str(repo / "autosim")}]
    assert seam.resolve_app("damped-wave", [root]) == (repo / "autosim").resolve()


def test_a_symlinked_repository_that_leaves_the_root_is_refused(tmp_path):
    root = tmp_path / "apps"; root.mkdir()
    outside = tmp_path / "outside"; (outside / "autosim").mkdir(parents=True)
    (root / "escape").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        seam.resolve_app("escape", [root])


def test_the_same_app_name_in_two_roots_is_listed_once(tmp_path):
    first = tmp_path / "a"; (first / "toy").mkdir(parents=True)
    second = tmp_path / "b"; (second / "toy").mkdir(parents=True)
    rows = seam.apps([first, second])
    assert [row["name"] for row in rows] == ["toy"]
    assert rows[0]["root"] == str(first)


@pytest.mark.parametrize("name", ["..", "../x", "a/b", "/etc", "", " spaced", "x" * 80])
def test_resolve_app_refuses_anything_that_is_not_a_single_name(tmp_path, name):
    root = tmp_path / "apps"; root.mkdir()
    with pytest.raises(ValueError):
        seam.resolve_app(name, [root])


def test_resolve_app_refuses_a_symlink_that_leaves_the_root(tmp_path):
    root = tmp_path / "apps"; root.mkdir()
    outside = tmp_path / "outside"; outside.mkdir()
    (root / "escape").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        seam.resolve_app("escape", [root])


def test_resolve_app_returns_the_child_of_the_root(tmp_path):
    root = tmp_path / "apps"; (root / "toy").mkdir(parents=True)
    assert seam.resolve_app("toy", [root]) == (root / "toy").resolve()


def test_apps_roots_default_under_the_state_dir(tmp_path):
    assert seam.apps_roots({}, state_dir=tmp_path) == [tmp_path / "autosim" / "apps"]


def test_apps_roots_read_the_operator_list(tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    env = {"PEERFORGE_AUTOSIM_APPS": "%s:%s" % (first, second)}
    assert seam.apps_roots(env) == [first, second]
