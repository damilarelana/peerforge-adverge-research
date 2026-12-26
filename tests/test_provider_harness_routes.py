"""Harness routes: bind a confirmed provider + model, and reach the spawn.

A route is a dispatch fact, not a note. These tests cover the three places it
lands: the resolver the runner calls before a spawn, the console's route handlers,
and the terminal verbs.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

import pytest

from adverge.agents.registry import provider_for_harness
from adverge.routing import provider_store
from peerforge import cli as peerforge_cli

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/


@pytest.fixture()
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    return tmp_path


def _record(name="relay-1", models=("acme-large", "acme-small"), model="acme-large"):
    return provider_store.save_record({
        "id": name, "provider": name, "display_name": "Relay One",
        "base_url": "https://relay.example.com/v1", "api_protocol": "openai-chat",
        "api_key_env": "RELAY_ONE_API_KEY", "key_required": False,
        "models": [{"id": item} for item in models], "model": model,
    })


def _provider_args(**overrides):
    values = {"provider_command": "routes", "id": "", "harness": "",
              "provider_id": "", "model": "", "save": False, "default_model": ""}
    values.update(overrides)
    return argparse.Namespace(**values)


# ── the resolver the runner uses ───────────────────────────────────────────

def test_a_route_outranks_the_config_record(state, monkeypatch):
    _record()
    provider_store.save_mappings({"opencode": {
        "provider_id": "relay-1", "model_id": "acme-small", "enabled": True}})
    config = {"routing_overrides": {"providers": [
        {"id": "llm-a", "provider": "deepseek", "model": "deepseek-chat",
         "base_url": "https://api.deepseek.com/v1"}]}}

    record = provider_for_harness(config, "opencode", "llm-a")
    assert record["provider"] == "relay-1"
    assert record["model"] == "acme-small"
    assert record["base_url"] == "https://relay.example.com/v1"

    # A harness with no route keeps the config record for its llm id.
    assert provider_for_harness(config, "hermes", "llm-a")["provider"] == "deepseek"


def test_a_disabled_or_dangling_route_falls_back(state):
    _record()
    provider_store.save_mappings({
        "opencode": {"provider_id": "relay-1", "model_id": "acme-large", "enabled": False},
        "hermes": {"provider_id": "gone", "model_id": "x", "enabled": True},
    })
    config = {"routing_overrides": {"providers": [
        {"id": "llm-a", "provider": "deepseek", "model": "deepseek-chat"}]}}
    assert provider_for_harness(config, "opencode", "llm-a")["provider"] == "deepseek"
    assert provider_for_harness(config, "hermes", "llm-a")["provider"] == "deepseek"


def test_a_binding_may_name_a_console_record(state):
    """The console writes `routing_overrides.providers[]`; a route may name one."""
    provider_store.save_mappings({"omp": {
        "provider_id": "console-1", "model_id": "m-1", "enabled": True}})
    config = {"routing_overrides": {"providers": [
        {"id": "console-1", "provider": "nvidia", "model": "m-1",
         "base_url": "https://integrate.api.nvidia.com/v1"}]}}
    record = provider_for_harness(config, "omp", "")
    assert record["provider"] == "nvidia" and record["model"] == "m-1"


# ── the terminal verbs ─────────────────────────────────────────────────────

def test_cli_bind_routes_and_unbind(state, monkeypatch, capsys):
    _record()
    monkeypatch.setattr(peerforge_cli, "_harness_ids", lambda: ["opencode", "hermes"])

    assert peerforge_cli.cmd_provider(_provider_args(
        provider_command="bind", harness="opencode", provider_id="relay-1",
        model="acme-small")) == 0
    assert provider_store.load_mappings()["opencode"] == {
        "provider_id": "relay-1", "model_id": "acme-small", "enabled": True}

    capsys.readouterr()
    assert peerforge_cli.cmd_provider(_provider_args(provider_command="routes")) == 0
    listing = capsys.readouterr().out
    assert "opencode" in listing and "relay-1" in listing and "acme-small" in listing

    assert peerforge_cli.cmd_provider(_provider_args(
        provider_command="unbind", harness="opencode")) == 0
    assert provider_store.load_mappings() == {}


def test_cli_bind_refuses_an_unknown_harness_or_unlisted_model(state, monkeypatch, capsys):
    _record()
    monkeypatch.setattr(peerforge_cli, "_harness_ids", lambda: ["opencode"])
    assert peerforge_cli.cmd_provider(_provider_args(
        provider_command="bind", harness="ghost", provider_id="relay-1")) == 2
    assert "unknown harness" in capsys.readouterr().err
    assert peerforge_cli.cmd_provider(_provider_args(
        provider_command="bind", harness="opencode", provider_id="relay-1",
        model="not-listed")) == 2
    assert "not in relay-1" in capsys.readouterr().err


def test_cli_discover_save_stores_the_list(state, monkeypatch, capsys):
    _record(models=(), model="")
    from adverge.routing import provider_client

    monkeypatch.setattr(provider_client, "discover_models",
                        lambda *a, **k: {"count": 2, "url": "u",
                                         "models": [{"id": "acme-large"},
                                                    {"id": "acme-small"}]})
    assert peerforge_cli.cmd_provider(_provider_args(
        provider_command="discover", id="relay-1", save=True)) == 0
    record = provider_store.record("relay-1")
    assert [row["id"] for row in record["models"]] == ["acme-large", "acme-small"]
    assert record["model"] == "acme-large"


def test_cli_routes_names_why_a_route_cannot_dispatch(state, monkeypatch, capsys):
    """A route that cannot run says so in the terminal, not just in the console."""
    _record()
    monkeypatch.setattr(peerforge_cli, "_harness_ids",
                        lambda: ["opencode", "hermes", "omp"])
    provider_store.save_mappings({
        "opencode": {"provider_id": "deleted-record", "model_id": "x", "enabled": True},
        "hermes": {"provider_id": "relay-1", "model_id": "", "enabled": True},
        "omp": {"provider_id": "relay-1", "model_id": "acme-small", "enabled": False},
    })
    capsys.readouterr()
    assert peerforge_cli.cmd_provider(_provider_args(provider_command="routes")) == 0
    listing = capsys.readouterr().out
    assert "blocked: record deleted-record does not exist" in listing
    assert "blocked: no model is selected" in listing
    assert "disabled" in listing


def test_a_corrupt_route_file_never_fails_the_spawn(state):
    """An unreadable mapping is a fallback, not an exception into the run."""
    state.mkdir(parents=True, exist_ok=True)
    (state / provider_store.MAPPINGS_FILE).write_text("{not json", encoding="utf-8")
    config = {"routing_overrides": {"providers": [
        {"id": "llm-a", "provider": "deepseek", "model": "deepseek-chat"}]}}
    record = provider_for_harness(config, "opencode", "llm-a")
    assert record["provider"] == "deepseek"


# ── the roster is the real harness set ─────────────────────────────────────

def test_the_example_agents_file_declares_exactly_the_roster(state):
    """Copying the example must give a pool the matrix accepts.

    The example used to declare five retired identifiers and omit `omp`, so an
    operator who followed the header (`copy to agents.yaml`) built a pool the
    matrix refuses with `not_in_roster` — half the harnesses unusable, and no
    sentence saying why.
    """
    import yaml

    from adverge.agents.registry import load_registry
    from adverge.matrix.cells import ROSTER

    example = ROOT / "adverge/agents.yaml.example"
    declared = yaml.safe_load(example.read_text(encoding="utf-8"))
    harnesses = [row["harness"] for row in declared["agents"]]
    assert set(harnesses) == set(ROSTER), (harnesses, ROSTER)
    assert len(harnesses) == len(set(harnesses)), "POOL-2: a harness appears twice"

    copied = state / "agents.yaml"
    copied.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
    registry = load_registry(path=copied)
    assert sorted(registry.harnesses()) == sorted(ROSTER)
    for spec in registry.specs():
        assert spec.command, "%s declares no command" % spec.harness


def test_the_roster_is_listed_without_an_agents_file(state, monkeypatch, capsys):
    """Six installed harnesses must not read as "no harnesses"."""
    from adverge.matrix.cells import ROSTER

    monkeypatch.setattr(peerforge_cli, "_declared_harnesses", lambda: [])
    assert peerforge_cli._harness_ids() == list(ROSTER)

    assert peerforge_cli.cmd_provider(_provider_args(provider_command="routes")) == 0
    listing = capsys.readouterr().out
    for harness in ROSTER:
        assert harness in listing
    assert "no agent command (agents.yaml)" in listing


def test_a_route_on_an_undeclared_harness_is_stored_and_says_why(state, monkeypatch):
    """The route is real state; the missing command is a separate, visible fact."""
    from gui.backend import providers_routes

    _record()
    monkeypatch.setattr(providers_routes, "_declared_harnesses", lambda: [])
    status, reply = providers_routes.h_provider_route_save(
        {"harness": "omp", "provider_id": "relay-1", "model_id": "acme-small"})
    assert status == 200
    row = reply["payload"]["routes"]["omp"]
    assert row["bound"] is True and row["declared"] is False
    assert row["schedulable"] is False
    assert row["last_error"] == "no agent command in agents.yaml"
    assert provider_store.load_mappings()["omp"]["provider_id"] == "relay-1"


# ── the console handlers ───────────────────────────────────────────────────

def test_routes_list_effective_provider_records_and_bind_policy_rows(state, monkeypatch):
    """Saved seam rows and packaged policy rows share the route picker.

    A fresh install has policy provider rows and no seam records. Reading only
    the seam left the picker with "— config default —" while the records table
    named seven providers, so no harness route could be configured.
    """
    from gui.backend import providers_routes

    policy = {"id": "policy-1", "provider": "policy", "display_name": "Policy",
              "base_url": "http://127.0.0.1:9/v1", "models": [{"id": "pol-m"}],
              "model": "pol-m"}
    monkeypatch.setattr(providers_routes, "_harness_ids", lambda: ["opencode"])
    monkeypatch.setattr(providers_routes, "_declared_harnesses", lambda: ["opencode"])
    monkeypatch.setattr(provider_store, "record", lambda *a, **k: None)
    monkeypatch.setattr(provider_store, "effective_record",
                        lambda wanted, *a, **k: policy if wanted == "policy-1" else None)
    monkeypatch.setattr(provider_store, "view_records", lambda *a, **k: [])
    monkeypatch.setattr(provider_store, "view_effective_records",
                        lambda *a, **k: [dict(policy, source="policy")])

    status, reply = providers_routes.h_provider_routes(None)
    assert status == 200
    assert "policy-1" in [row["id"] for row in reply["payload"]["providers"]]

    status, reply = providers_routes.h_provider_route_save(
        {"harness": "opencode", "provider_id": "policy-1", "model_id": "pol-m"})
    assert status == 200
    route = reply["payload"]["routes"]["opencode"]
    assert route["provider_id"] == "policy-1" and route["schedulable"] is True


def test_console_routes_read_bind_and_unbind(state, monkeypatch):
    from gui.backend import providers_routes

    _record()
    monkeypatch.setattr(providers_routes, "_harness_ids", lambda: ["opencode"])
    monkeypatch.setattr(providers_routes, "_declared_harnesses", lambda: ["opencode"])

    status, reply = providers_routes.h_provider_routes(None)
    payload = reply["payload"]
    assert status == 200 and payload["routes"]["opencode"]["bound"] is False
    assert payload["providers"][0]["models"] == ["acme-large", "acme-small"]

    status, reply = providers_routes.h_provider_route_save(
        {"harness": "opencode", "provider_id": "relay-1", "model_id": "acme-small"})
    assert status == 200
    assert reply["payload"]["routes"]["opencode"]["bound"] is True
    assert reply["payload"]["routes"]["opencode"]["schedulable"] is True
    # The reply carries the full payload, provider list included, so the panel
    # repaints from it instead of issuing a second read.
    by_id = {row["id"]: row for row in reply["payload"]["providers"]}
    assert "relay-1" in by_id
    assert by_id["relay-1"]["models"] == ["acme-large", "acme-small"]

    status, payload = providers_routes.h_provider_route_save(
        {"harness": "opencode", "provider_id": "relay-1", "model_id": "nope"})
    assert status == 400 and payload["error"] == "model_not_listed"

    status, payload = providers_routes.h_provider_route_remove({"harness": "opencode"})
    assert status == 200 and provider_store.load_mappings() == {}


def test_console_saves_a_fetched_list_on_the_record(state):
    from gui.backend import providers_routes

    _record(models=(), model="")
    status, reply = providers_routes.h_provider_record_models({
        "id": "relay-1",
        "models": [{"id": "acme-large", "name": "Acme Large"}, {"id": "acme-small"}]})
    assert status == 200 and reply["payload"]["model_count"] == 2
    record = provider_store.record("relay-1")
    assert [row["id"] for row in record["models"]] == ["acme-large", "acme-small"]
    assert record["model"] == "acme-large"


# ── PART 363: one saved list, two subsets, no third list ───────────────────

def test_a_fetch_replaces_the_list_in_place_and_prunes_the_subsets(state):
    """The single-list invariant: a fetch is the list, not an append to it."""
    _record(models=("acme-large", "acme-small", "acme-tiny"), model="acme-small")
    provider_store.select_subsets("relay-1", curated=["acme-large", "acme-small"],
                                  free=["acme-tiny"])

    first = provider_store.replace_models("relay-1", [
        {"id": "acme-large"}, {"id": "acme-large"}, {"id": "acme-small"}])
    record = provider_store.record("relay-1")
    # replaced in place and deduped, never appended to the old list
    assert [row["id"] for row in record["models"]] == ["acme-large", "acme-small"]
    assert record["model"] == "acme-small"          # still published, so kept
    assert record["curated"] == ["acme-large", "acme-small"]
    assert first["pruned"] == {"free": ["acme-tiny"]}

    second = provider_store.replace_models("relay-1", [{"id": "acme-mini"}])
    record = provider_store.record("relay-1")
    assert [row["id"] for row in record["models"]] == ["acme-mini"]
    assert record["curated"] == [] and record["free"] == []
    assert second["default"] == "acme-mini" and second["default_changed"] is True
    assert second["previous_default"] == "acme-small"


def test_a_selection_outside_the_saved_list_is_refused(state):
    _record()
    with pytest.raises(provider_store.RecordError) as caught:
        provider_store.select_subsets("relay-1", curated=["not-a-model"])
    assert caught.value.code == "not_listed" and caught.value.field == "curated"
    assert provider_store.record("relay-1")["curated"] == []

    # The same rule on the record writer: a payload carrying a subset is an
    # operator's selection, so it is refused rather than pruned.
    with pytest.raises(provider_store.RecordError) as caught:
        provider_store.save_record({"free": ["not-a-model"]},
                                   existing=provider_store.record("relay-1"))
    assert caught.value.code == "not_listed" and caught.value.field == "free"


def test_a_default_outside_the_saved_list_is_reported_not_kept(state):
    import json

    (state / provider_store.RECORDS_FILE).write_text(json.dumps({
        "version": 1,
        "providers": [{
            "id": "relay-1", "provider": "relay-1", "display_name": "Relay One",
            "base_url": "https://relay.example.com/v1", "api_protocol": "openai-chat",
            "api_key_env": "RELAY_ONE_API_KEY", "key_required": False,
            "model": "acme-gone", "models": [{"id": "acme-large", "name": "acme-large"}],
        }],
    }), encoding="utf-8")
    view = provider_store.view_record(provider_store.record("relay-1"))
    assert view["model_state"] == "not-in-list" and view["default_in_list"] is False

    provider_store.save_mappings({"opencode": {
        "provider_id": "relay-1", "model_id": "acme-gone", "enabled": True}})
    assert provider_store.mapping_problems("opencode") == [
        "model acme-gone is not in the saved list"]

    from gui.backend import providers_routes

    row = providers_routes.route_rows()["opencode"]
    assert row["model_in_list"] is False and row["schedulable"] is False
    assert "not in the saved list" in row["last_error"]


def test_free_candidates_are_the_label_plus_the_operators_picks(state):
    """A provider that serves a free model without saying so needs the pick."""
    _record(models=("acme-large", "acme-small", "acme-free:1"), model="acme-large")
    view = provider_store.view_record(provider_store.record("relay-1"))
    assert view["free"] == [] and view["free_candidates"] == ["acme-free:1"]

    chosen = provider_store.select_subsets("relay-1", free=["acme-small"])
    assert chosen["free_candidates"] == ["acme-small", "acme-free:1"]


def test_console_selection_sets_the_subsets_and_the_default(state):
    from gui.backend import providers_routes

    _record(models=("acme-large", "acme-small", "acme-free:1"), model="acme-large")
    status, reply = providers_routes.h_provider_record_selection({
        "id": "relay-1", "curated": ["acme-small"], "free": ["acme-large"]})
    assert status == 200
    assert reply["payload"]["record"]["curated"] == ["acme-small"]
    assert reply["payload"]["record"]["free"] == ["acme-large"]
    # The reply is the whole routes payload, so the panel repaints from it.
    assert reply["payload"]["providers"][0]["curated"] == ["acme-small"]

    status, reply = providers_routes.h_provider_record_selection(
        {"id": "relay-1", "default": "acme-free:1"})
    assert status == 200 and reply["payload"]["record"]["model"] == "acme-free:1"

    status, payload = providers_routes.h_provider_record_selection(
        {"id": "relay-1", "curated": ["ghost"]})
    assert status == 400 and payload["error"] == "not_listed"
    assert provider_store.record("relay-1")["curated"] == ["acme-small"]


def test_console_refetch_prunes_and_reports(state):
    from gui.backend import providers_routes

    _record(models=("acme-large", "acme-small", "acme-tiny"), model="acme-large")
    provider_store.select_subsets("relay-1", curated=["acme-small"], free=["acme-tiny"])
    status, reply = providers_routes.h_provider_record_models({
        "id": "relay-1", "models": [{"id": "acme-large"}]})
    assert status == 200
    assert reply["payload"]["pruned"] == {"curated": ["acme-small"],
                                          "free": ["acme-tiny"]}
    assert reply["payload"]["record"]["curated"] == []
    assert reply["payload"]["record"]["free"] == []


def test_the_status_payload_carries_the_subsets_of_a_store_record(state):
    from gui.backend import providers_routes

    _record(models=("acme-large", "acme-small"), model="acme-large")
    provider_store.select_subsets("relay-1", curated=["acme-small"])
    row = next(item for item in providers_routes.provider_status()["providers"]
               if item["id"] == "relay-1")
    assert row["models"] == ["acme-large", "acme-small"]
    assert row["curated"] == ["acme-small"] and row["free"] == []
    assert row["record_source"] == "store" and row["default_in_list"] is True


def test_a_configuration_record_is_not_copied_into_the_store(state, monkeypatch):
    """One record id, one owner: a model list write never duplicates the record."""
    from gui.backend import providers_routes

    monkeypatch.setattr(providers_routes, "_config_record",
                        lambda rid: ({"id": "console-1", "provider": "deepseek",
                                      "model": "deepseek-chat"}
                                     if rid == "console-1" else None))
    status, payload = providers_routes.h_provider_record_selection(
        {"id": "console-1", "curated": []})
    assert status == 409 and payload["error"] == "record_not_in_store"
    status, payload = providers_routes.h_provider_record_models(
        {"id": "console-1", "models": [{"id": "deepseek-chat"}]})
    assert status == 409 and payload["error"] == "record_not_in_store"
    assert provider_store.record("console-1") is None


def test_the_refusal_names_the_one_act_that_resolves_it(state, monkeypatch):
    """A dead end is a defect: the refusal carries the copy, not a shell command."""
    from gui.backend import providers_routes

    monkeypatch.setattr(providers_routes, "_config_record",
                        lambda rid: ({"id": "console-1", "provider": "deepseek"}
                                     if rid == "console-1" else None))
    status, payload = providers_routes.h_provider_record_models(
        {"id": "console-1", "models": [{"id": "deepseek-chat"}]})
    assert status == 409
    action = payload["action"]
    assert action["kind"] == "promote" and action["id"] == "console-1"
    assert "console-1" in action["label"]
    # The old message sent the operator to `provider add`, which writes a *blank*
    # record — a wrong instruction, not just an inconvenient one.
    assert "provider add" not in payload["fields"]["id"]


def test_promoting_a_configuration_record_keeps_its_fields(state, monkeypatch):
    """The copy is the record: base URL, key variable and models come with it."""
    from gui.backend import providers_routes

    monkeypatch.setattr(providers_routes, "_config_record",
                        lambda rid: ({"id": "nvidia", "provider": "nvidia",
                                      "display_name": "NVIDIA NIM",
                                      "base_url": "https://integrate.api.nvidia.com/v1",
                                      "api_key_env": "NVIDIA_API_KEY",
                                      "models": ["meta/llama-3.1-70b-instruct"],
                                      "model": "meta/llama-3.1-70b-instruct"}
                                     if rid == "nvidia" else None))
    status, reply = providers_routes.h_provider_record_promote({"id": "nvidia"})
    assert status == 200 and reply["payload"]["promoted"] is True
    row = provider_store.record("nvidia")
    assert row["base_url"] == "https://integrate.api.nvidia.com/v1"
    assert row["api_key_env"] == "NVIDIA_API_KEY"
    assert [item["id"] for item in row["models"]] == ["meta/llama-3.1-70b-instruct"]
    assert row["model"] == "meta/llama-3.1-70b-instruct"
    # And the write that was refused now lands.
    status, saved = providers_routes.h_provider_record_models(
        {"id": "nvidia", "models": [{"id": "meta/llama-3.1-70b-instruct"},
                                    {"id": "nvidia/nemotron-4-340b"}]})
    assert status == 200 and saved["payload"]["model_count"] == 2


def test_promotion_refuses_what_the_store_already_holds(state, monkeypatch):
    """A copy that overwrote a store record would swap ownership on every visit."""
    from gui.backend import providers_routes

    _record(models=("acme-large",), model="acme-large")
    monkeypatch.setattr(providers_routes, "_config_record",
                        lambda rid: {"id": "relay-1", "provider": "acme"}
                        if rid == "relay-1" else None)
    status, payload = providers_routes.h_provider_record_promote({"id": "relay-1"})
    assert status == 409 and payload["error"] == "already_in_store"
    assert [item["id"] for item in provider_store.record("relay-1")["models"]] == ["acme-large"]


def test_promotion_refuses_an_unknown_record(state):
    from gui.backend import providers_routes

    status, payload = providers_routes.h_provider_record_promote({"id": "no-such-thing"})
    assert status == 404 and payload["error"] == "not_found"
    status, payload = providers_routes.h_provider_record_promote({})
    assert status == 400 and payload["error"] == "invalid_record"


def test_cli_select_prints_both_subsets_and_refuses_an_unlisted_id(state, capsys):
    _record(models=("acme-large", "acme-small", "acme-free:1"), model="acme-large")
    capsys.readouterr()
    assert peerforge_cli.cmd_provider(_provider_args(
        provider_command="select", id="relay-1")) == 0
    listing = capsys.readouterr().out
    assert "curated" in listing and "free: " in listing and "acme-free:1" in listing
    assert "in-list" in listing
    # The no-flag form is a read.
    assert provider_store.record("relay-1")["curated"] == []

    assert peerforge_cli.cmd_provider(_provider_args(
        provider_command="select", id="relay-1", curated="acme-small",
        free="acme-free:1")) == 0
    record = provider_store.record("relay-1")
    assert record["curated"] == ["acme-small"] and record["free"] == ["acme-free:1"]

    assert peerforge_cli.cmd_provider(_provider_args(
        provider_command="select", id="relay-1", curated="ghost")) == 2
    assert "not in relay-1" in capsys.readouterr().err
    assert provider_store.record("relay-1")["curated"] == ["acme-small"]

    # An empty value clears a subset; "absent" and "empty" are different acts.
    assert peerforge_cli.cmd_provider(_provider_args(
        provider_command="select", id="relay-1", curated="")) == 0
    assert provider_store.record("relay-1")["curated"] == []


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_selection_ui_harness_passes():
    script = CHECKOUT / "design/specs/audits/part363_refimpl/selection_test.js"
    run = subprocess.run(["node", str(script), str(ROOT)],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "SUMMARY: 11/11" in run.stdout
