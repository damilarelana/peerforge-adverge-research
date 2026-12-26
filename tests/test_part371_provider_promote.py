"""Promote is one act with one implementation, offered by both shells.

A model list belongs to the provider store. A record that exists only in
`routing_overrides.providers[]` has no store record to write, so the console
refuses the write and attaches the act that resolves it — a promote. That refusal
and its action were the web's alone: `peerforge provider promote` did not exist,
so the same workspace answered "not possible" in the terminal and "press this" in
the page. The copy now lives in `provider_store.promote_record` and both surfaces
call it, which is also what stops their field lists drifting.
"""
import sys
from pathlib import Path

import pytest

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


sys.path.insert(0, str(_repo_root(1)))

from adverge.routing import provider_store
from peerforge import cli

CONFIG_RECORD = {
    "id": "acme",
    "provider": "acme",
    "display_name": "Acme",
    "base_url": "https://acme.example/v1",
    "api_protocol": "openai-chat",
    "models": ["acme-large", "acme-small"],
    "model": "acme-large",
    "api_key_env": "ACME_API_KEY",
}


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setattr("adverge.config.loader.load_global_config",
                        lambda *a, **k: {"routing_overrides": {"providers": [dict(CONFIG_RECORD)]}})
    return tmp_path / "state"


def test_promote_copies_the_record_fields_intact(store):
    saved = provider_store.promote_record("acme")

    assert saved["id"] == "acme"
    assert saved["base_url"] == "https://acme.example/v1"
    assert saved["api_protocol"] == "openai-chat"
    assert saved["model"] == "acme-large"
    assert saved["api_key_env"] == "ACME_API_KEY"
    assert [row["name"] for row in saved["models"]] == ["acme-large", "acme-small"]
    # The store now answers for the id; the copy is not a second writer.
    assert provider_store.record("acme") is not None


def test_a_second_promote_refuses_rather_than_overwriting(store):
    provider_store.promote_record("acme")

    with pytest.raises(provider_store.RecordError) as raised:
        provider_store.promote_record("acme")

    assert raised.value.code == "already_in_store"
    assert "already has a provider-store record" in str(raised.value)


def test_an_unknown_id_is_not_found(store):
    with pytest.raises(provider_store.RecordError) as raised:
        provider_store.promote_record("ghost")

    assert raised.value.code == "not_found"


def test_the_cli_performs_the_same_copy(store, capsys):
    args = type("Args", (), {"id": "acme", "provider_command": "promote"})()

    code = cli.cmd_promote_provider(args)

    printed = capsys.readouterr().out
    assert code == 0
    assert "copied acme into the provider store" in printed
    assert "https://acme.example/v1" in printed
    assert provider_store.record("acme") is not None


def test_the_cli_refuses_a_second_promote(store, capsys):
    provider_store.promote_record("acme")
    args = type("Args", (), {"id": "acme", "provider_command": "promote"})()

    code = cli.cmd_promote_provider(args)

    assert code == 2
    assert "refused" in capsys.readouterr().out


def test_no_surface_carries_its_own_copy_of_the_field_list():
    """Guards the parity this file exists for: one implementation, two callers."""
    root = _repo_root(1)
    routes = (root / "development" / "code" / "gui" / "backend" / "providers_routes.py").read_text(encoding="utf-8")
    store_source = (root / "development" / "code" / "adverge" / "routing" / "provider_store.py").read_text(encoding="utf-8")

    assert "provider_store.promote_record(" in routes
    # The field list appears once, in the store, and the handler no longer has one.
    assert '"api_key_env", "key_required", "notes"' in store_source
    assert routes.count('"api_key_env", "key_required", "notes"') == 0
