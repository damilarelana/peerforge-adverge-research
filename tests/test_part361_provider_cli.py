"""PART 361 gates: the provider records are reachable from the terminal.

The console's Providers page writes `adverge/routing/provider_store.py` through
`gui/backend/providers_routes.py`. Before this Part the terminal had no provider
surface at all, so an endpoint, a default model or a key could only be changed
in a browser — the same asymmetry the sibling repositories fixed by giving their
CLI the same verbs.

These tests drive `peerforge.cli.main` (the real parser, so a renamed flag fails
here) against a temporary `ADVERGE_STATE_DIR`, and they monkeypatch the network
call rather than making one: a test that reaches DeepSeek is a test that fails
on a train.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from adverge.routing import provider_client, provider_store
from peerforge import cli


@pytest.fixture()
def state(monkeypatch, tmp_path):
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    return tmp_path


def run(argv, capsys):
    code = cli.main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_provider_add_uses_the_catalog_endpoint(state, capsys):
    code, out, _ = run(["provider", "add", "deepseek"], capsys)
    assert code == 0, out
    record = provider_store.record("deepseek")
    assert record["base_url"].startswith("https://api.deepseek.com")
    assert record["api_protocol"] == "openai-chat"
    assert "added" in out


def test_provider_edit_changes_the_endpoint_and_keeps_the_model(state, capsys):
    run(["provider", "add", "deepseek", "--model", "deepseek-chat"], capsys)
    code, out, _ = run(["provider", "edit", "deepseek",
                        "--base-url", "https://api.deepseek.com/v1"], capsys)
    assert code == 0, out
    record = provider_store.record("deepseek")
    assert record["base_url"] == "https://api.deepseek.com/v1"
    assert record["model"] == "deepseek-chat"


def test_provider_edit_with_nothing_to_change_is_refused(state, capsys):
    run(["provider", "add", "deepseek"], capsys)
    code, _, err = run(["provider", "edit", "deepseek"], capsys)
    assert code == 2 and "nothing to change" in err


def test_provider_unknown_id_is_refused_not_created(state, capsys):
    code, _, err = run(["provider", "edit", "nope", "--base-url", "https://x.example/v1"],
                       capsys)
    assert code == 2 and "no provider record" in err
    assert provider_store.record("nope") is None


def test_provider_key_is_write_only_and_can_be_cleared(state, capsys, monkeypatch):
    run(["provider", "add", "openrouter"], capsys)

    class FakeStdin:
        def isatty(self):
            return False

        def readline(self):
            return "sk-test-value\n"

    monkeypatch.setattr("sys.stdin", FakeStdin())
    code, out, err = run(["provider", "key", "openrouter"], capsys)
    assert code == 0, err
    assert "sk-test-value" not in out and "sk-test-value" not in err
    assert provider_store.credential_value("openrouter") == "sk-test-value"
    assert provider_store.view_record(provider_store.record("openrouter"))["key_state"] == "present"

    code, out, _ = run(["provider", "key", "openrouter", "--clear"], capsys)
    assert code == 0
    assert not provider_store.credential_value("openrouter")


def test_provider_key_without_input_is_refused(state, capsys, monkeypatch):
    run(["provider", "add", "openrouter"], capsys)

    class EmptyStdin:
        def isatty(self):
            return False

        def readline(self):
            return "\n"

    monkeypatch.setattr("sys.stdin", EmptyStdin())
    code, _, err = run(["provider", "key", "openrouter"], capsys)
    assert code == 2 and "no key supplied" in err
    assert not provider_store.credential_value("openrouter")


def test_provider_list_shows_endpoint_and_key_state(state, capsys):
    run(["provider", "add", "deepseek", "--model", "deepseek-chat"], capsys)
    code, out, _ = run(["provider", "list"], capsys)
    assert code == 0
    assert "deepseek" in out and "https://api.deepseek.com" in out and "deepseek-chat" in out


def test_provider_delete_removes_the_record(state, capsys):
    run(["provider", "add", "deepseek"], capsys)
    code, out, _ = run(["provider", "delete", "deepseek"], capsys)
    assert code == 0 and "removed" in out
    assert provider_store.record("deepseek") is None


def test_provider_discover_uses_the_records_own_url(state, capsys, monkeypatch):
    run(["provider", "add", "deepseek", "--base-url", "https://api.deepseek.com/v1"], capsys)
    seen = {}

    def fake_discover(base_url, protocol, api_key=""):
        seen["base_url"] = base_url
        seen["protocol"] = protocol
        return {"count": 1, "url": provider_client.models_url(base_url, protocol),
                "models": [{"id": "deepseek-flash"}]}

    monkeypatch.setattr(provider_client, "discover_models", fake_discover)
    code, out, _ = run(["provider", "discover", "deepseek"], capsys)
    assert code == 0
    assert seen["base_url"] == "https://api.deepseek.com/v1"
    assert "https://api.deepseek.com/v1/models" in out
    assert "deepseek-flash" in out


def test_provider_discover_reports_a_failure_as_an_error(state, capsys, monkeypatch):
    run(["provider", "add", "deepseek"], capsys)

    def fake_discover(base_url, protocol, api_key=""):
        raise provider_client.DiscoveryError("could not reach %s" % base_url, "network")

    monkeypatch.setattr(provider_client, "discover_models", fake_discover)
    code, _, err = run(["provider", "discover", "deepseek"], capsys)
    assert code == 1 and "network" in err


def test_models_url_is_idempotent_on_a_list_url():
    """The seam that made the sibling bug possible: a base that already names
    /models must not collect a second one."""
    assert provider_client.models_url("https://api.deepseek.com/v1", "openai-chat") == \
        "https://api.deepseek.com/v1/models"
    assert provider_client.models_url("https://api.deepseek.com/v1/models",
                                      "openai-chat") == "https://api.deepseek.com/v1/models"
    assert provider_client.models_url("https://api.gateway.test", "anthropic-messages") == \
        "https://api.gateway.test/v1/models"


def test_provider_zai_default_is_the_specified_api_root():
    """§361.2: the catalog and the specification name one host for z.ai."""
    entry = provider_store.catalog_entry("zai")
    assert entry["base_url"] == "https://api.z.ai/api/paas/v4"
    assert Path("adverge/routing/provider_catalog.py").is_file()


def test_provider_select_round_trips_through_the_real_parser(state, capsys, monkeypatch):
    """PART 363 §363.4: the flags the terminal documents are the flags it parses."""
    run(["provider", "add", "deepseek", "--model", "deepseek-chat",
         "--model", "deepseek-reasoner"], capsys)
    code, _, err = run(["provider", "select", "deepseek",
                        "--curated", "deepseek-reasoner"], capsys)
    assert code == 0, err
    assert provider_store.record("deepseek")["curated"] == ["deepseek-reasoner"]

    code, out, _ = run(["provider", "select", "deepseek"], capsys)
    assert code == 0 and "deepseek-reasoner" in out

    code, _, err = run(["provider", "select", "deepseek", "--free", "no-such-model"],
                       capsys)
    assert code == 2 and "not in deepseek" in err
    assert provider_store.record("deepseek")["free"] == []

    monkeypatch.setattr(provider_client, "discover_models",
                        lambda *a, **k: {"count": 1, "url": "u",
                                         "models": [{"id": "deepseek-chat"}]})
    code, _, err = run(["provider", "discover", "deepseek", "--save",
                        "--default-model", "no-such-model"], capsys)
    assert code == 2 and "not in the fetched list" in err
    assert [row["id"] for row in provider_store.record("deepseek")["models"]] == [
        "deepseek-chat", "deepseek-reasoner"]
