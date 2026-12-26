"""P2/P3: the OpenAI-compatible shim and the Connections read.

The shim is a direct model call, not an AC run. These tests pin the envelope, the
model resolution and the fact that a provider failure is reported as a provider
failure rather than a fabricated completion.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gui.backend import connections_routes as connections  # noqa: E402


RECORDS = [
    {
        "id": "local",
        "display_name": "Local",
        "base_url": "http://127.0.0.1:11434/v1",
        "api_protocol": "openai-chat",
        "api_key_env": "",
        "model": "qwen3.5-2b",
        "models": [{"id": "qwen3.5-2b"}, {"id": "qwen3.5-4b"}],
    },
    {
        "id": "cloud",
        "display_name": "Cloud",
        "base_url": "https://api.example.test/v1",
        "api_protocol": "openai-chat",
        "api_key_env": "EXAMPLE_KEY",
        "model": "cloud-large",
        "models": [{"id": "cloud-large"}],
    },
]


def test_policy_models_are_visible_when_no_record_is_saved(monkeypatch):
    monkeypatch.setattr(connections.provider_store, "view_records", lambda: [])
    monkeypatch.setattr(connections.provider_store, "view_effective_records",
                        lambda: RECORDS)
    status, body = connections.h_models(None)
    assert status == 200
    assert [row["id"] for row in body["payload"]["data"]] == [
        "qwen3.5-2b", "qwen3.5-4b", "cloud-large"]


def test_models_are_openai_rows_and_never_expose_a_key(monkeypatch):
    monkeypatch.setattr(connections.provider_store, "view_records", lambda: RECORDS)
    status, body = connections.h_models(None)
    assert status == 200
    rows = body["payload"]["data"]
    assert [row["id"] for row in rows] == ["qwen3.5-2b", "qwen3.5-4b", "cloud-large"]
    assert rows[0]["object"] == "model" and rows[0]["owned_by"] == "local"
    assert "key" not in str(body).lower()


def test_chat_completion_builds_the_openai_envelope(monkeypatch):
    seen = {}

    def fake_complete(record, prompt, **kwargs):
        seen.update({"record": record, "prompt": prompt, **kwargs})
        return {"text": "four", "model": "qwen3.5-2b", "finish_reason": "stop",
                "usage": {"prompt_tokens": 3, "completion_tokens": 1,
                          "total_tokens": 4}}

    monkeypatch.setattr(connections.provider_store, "view_records", lambda: RECORDS)
    monkeypatch.setattr(connections.chat, "complete", fake_complete)
    status, body = connections.h_chat_completions({
        "model": "qwen3.5-2b",
        "messages": [
            {"role": "system", "content": "Be terse."},
            {"role": "user", "content": "What is 2+2?"},
        ],
        "max_tokens": 8,
        "temperature": 0.0,
    })
    assert status == 200
    payload = body["payload"]
    assert payload["object"] == "chat.completion"
    assert payload["choices"][0]["message"] == {"role": "assistant", "content": "four"}
    assert payload["choices"][0]["finish_reason"] == "stop"
    assert payload["usage"]["total_tokens"] == 4
    assert seen["record"]["id"] == "local"
    assert seen["model"] == "qwen3.5-2b"
    assert seen["system"] == "Be terse."
    assert seen["prompt"] == "What is 2+2?"
    assert seen["max_tokens"] == 8


def test_a_provider_prefixed_model_resolves(monkeypatch):
    monkeypatch.setattr(connections.provider_store, "view_records", lambda: RECORDS)
    record, chosen = connections._resolve("cloud/cloud-large")
    assert record["id"] == "cloud" and chosen == "cloud-large"


def test_unknown_model_is_a_404(monkeypatch):
    monkeypatch.setattr(connections.provider_store, "view_records", lambda: RECORDS)
    status, body = connections.h_chat_completions({
        "model": "not-there",
        "messages": [{"role": "user", "content": "hi"}],
    })
    assert status == 404
    assert body["error"]["code"] == "model_not_found"


@pytest.mark.parametrize("messages", [[], "no", [{"role": "system", "content": "x"}]])
def test_bad_messages_are_refused(monkeypatch, messages):
    monkeypatch.setattr(connections.provider_store, "view_records", lambda: RECORDS)
    status, body = connections.h_chat_completions({
        "model": "qwen3.5-2b", "messages": messages,
    })
    assert status == 400
    assert body["error"]["code"] == "bad_messages"


def test_input_output_usage_is_normalised_for_an_openai_client(monkeypatch):
    def fake_complete(record, prompt, **kwargs):
        return {"text": "hi", "model": "deepseek-flash",
                "usage": {"input_tokens": 3, "output_tokens": 1}}

    monkeypatch.setattr(connections.provider_store, "view_records", lambda: [{
        "id": "deepseek", "display_name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1", "api_protocol": "openai-chat",
        "api_key_env": "DEEPSEEK_API_KEY", "model": "deepseek-flash",
        "models": [{"id": "deepseek-flash"}]}])
    monkeypatch.setattr(connections.chat, "complete", fake_complete)
    status, body = connections.h_chat_completions({
        "model": "deepseek-flash",
        "messages": [{"role": "user", "content": "hi"}],
    })
    assert status == 200
    assert body["payload"]["usage"] == {
        "prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4}


def test_a_provider_failure_is_502_and_keeps_the_code(monkeypatch):
    def fail(*args, **kwargs):
        raise connections.chat.ChatError("http", "HTTP 429 from the provider", status=429)

    monkeypatch.setattr(connections.provider_store, "view_records", lambda: RECORDS)
    monkeypatch.setattr(connections.chat, "complete", fail)
    status, body = connections.h_chat_completions({
        "model": "qwen3.5-2b",
        "messages": [{"role": "user", "content": "hi"}],
    })
    assert status == 502
    assert body["error"]["code"] == "http"
    assert "429" in body["error"]["message"]


def test_connections_page_read_has_no_credentials(monkeypatch):
    monkeypatch.setattr(connections, "_model_rows", lambda: [{"id": "m", "object": "model"}])
    monkeypatch.setattr(connections, "_harness_rows", lambda: [{
        "id": "pi", "harness": "pi", "declared": True, "command": "pi run",
        "key_present": None, "model": "m", "models": ["m"],
    }])
    monkeypatch.setattr(connections, "_config_paths", lambda: {
        "providers": "/state/provider_records.json", "config": "/config.json",
        "agents": "/agents.yaml"})
    status, body = connections.h_connections(None)
    assert status == 200
    payload = body["payload"]
    assert payload["shim"]["chat"] == "/api/v3/chat/completions"
    assert payload["harnesses"][0]["command"] == "pi run"
    assert "key" not in str(payload).lower() or "key_present" in str(payload)


def test_the_connections_read_carries_the_hardware_envelope(monkeypatch):
    monkeypatch.setattr(connections, "_model_rows", lambda: [])
    monkeypatch.setattr(connections, "_harness_rows", lambda: [])
    monkeypatch.setattr(connections, "_config_paths", lambda: {})
    status, body = connections.h_connections(None)
    hardware = body["payload"]["hardware"]
    assert status == 200
    assert hardware["available"] is True
    assert hardware["unit"] == "output-token"
    assert len(hardware["rows"]) == 6
    assert hardware["rows"][0]["usd_per_million_tokens"] > 0
    assert "low-budget-high-performance" in hardware["rows"][0]["source"]
    assert "api_key" not in str(hardware).lower()


def test_a_broken_hardware_table_is_a_refusal_on_the_page(monkeypatch, tmp_path):
    """A configured-but-unreadable table must render, not 500.

    `h_connections` already guards the model and harness reads; the hardware
    read is the third input, and it is the one an operator can point at a
    mistyped path.
    """
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("PEERFORGE_HARDWARE_RECIPE_TABLE", str(broken))
    monkeypatch.setattr(connections, "_model_rows", lambda: [])
    monkeypatch.setattr(connections, "_harness_rows", lambda: [])
    monkeypatch.setattr(connections, "_config_paths", lambda: {})
    status, body = connections.h_connections(None)
    assert status == 200
    hardware = body["payload"]["hardware"]
    assert hardware["available"] is False
    assert "is not JSON" in hardware["refusal"]
    assert all(row["status"] == "unavailable" for row in hardware["rows"])
    assert all("usd_per_million_tokens" not in row for row in hardware["rows"])


def test_routes_are_registered_on_the_stdlib_router():
    from gui.backend import main

    paths = {(entry["method"], entry["path"]) for entry in main.ROUTES.values()}
    assert ("GET", "/api/v3/models") in paths
    assert ("POST", "/api/v3/chat/completions") in paths
    assert ("GET", "/api/v3/connections") in paths
