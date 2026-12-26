"""AutoSim runs the workflow model by default, and may be pinned explicitly.

AutoSim's agent sits inside the program-synthesis loop (it writes, runs and
revises candidate programs), so its model is a quality input, not a housekeeping
detail. It therefore follows the same model tier the workflow binds to its
harnesses. This test fails if the unit pin and the agent matrix drift apart.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

UNIT = ROOT / "packaging/systemd/peerforge-autosim.service"
CONFIG = ROOT / "adverge/config.json"


def test_the_unit_does_not_pin_a_vendor_agent():
    text = UNIT.read_text(encoding="utf-8")
    assert "Environment=AUTOSIM_AGENT=" not in text
    assert "Environment=ADVERGE_STATE_DIR=/var/lib/peerforge" in text
    assert "EnvironmentFile=-/etc/peerforge/autosim.env" in text


def test_the_default_agent_comes_from_the_operator_binding(tmp_path, monkeypatch):
    from adverge import autosim_service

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
    monkeypatch.delenv("AUTOSIM_AGENT", raising=False)
    assert autosim_service.default_agent() == "pi:acme/model-a"


def test_there_is_no_separate_model_choice_to_drift():
    selection = (ROOT / "scripts/local_engine_selection.py").read_text(encoding="utf-8")
    assert "auxiliary" not in selection
    assert "--aux" not in selection


# ----------------------------------------------------- inherit is the default
def test_no_saved_pin_means_inherit(monkeypatch, tmp_path):
    from adverge import autosim_client

    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    pin = autosim_client.agent_pin()
    assert pin["mode"] == "inherit"
    assert pin["provider"] == "" and pin["model"] == ""


def test_inherit_follows_the_workflow_provider(monkeypatch, tmp_path):
    from adverge import autosim_client

    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    pin = autosim_client.agent_pin()
    resolved = autosim_client.resolve_agent(
        pin, workflow_provider="tokenharbour", workflow_model="model-x")
    assert resolved["ok"] is True
    assert resolved["agent"].startswith("pi:tokenharbour/")
    assert resolved["source"] == "inherit"


def test_an_explicit_pin_names_its_own_model(monkeypatch, tmp_path):
    from adverge import autosim_client

    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    saved = autosim_client.save_agent_pin(
        {"mode": "model", "provider": "nvidia", "model": "deepseek-r1"})
    assert saved["mode"] == "model"
    resolved = autosim_client.resolve_agent(
        autosim_client.agent_pin(), workflow_provider="deepseek",
        workflow_model="deepseek-chat")
    assert resolved["agent"] == "pi:nvidia/deepseek-r1"
    assert resolved["source"] == "pin"


def test_a_disabled_pin_refuses_the_run(monkeypatch, tmp_path):
    from adverge import autosim_client

    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    autosim_client.save_agent_pin({"mode": "disabled"})
    resolved = autosim_client.resolve_agent(autosim_client.agent_pin())
    assert resolved["ok"] is False
    assert resolved["reason"]


def test_the_pin_file_is_private(monkeypatch, tmp_path):
    from adverge import autosim_client

    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    autosim_client.save_agent_pin({"mode": "inherit"})
    path = autosim_client._pin_file()
    assert path.exists()
    assert (path.stat().st_mode & 0o777) == 0o600
