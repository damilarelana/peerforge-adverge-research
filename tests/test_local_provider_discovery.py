"""Local engine discovery: the probe, the bounded report, the route and the CLI.

Every test that exercises the network talks to a fake HTTP server on loopback and
sets the engine base URLs to it, so no test depends on a real Ollama, llama.cpp
or vLLM being installed on the machine. Tests that are about
unavailability use the closed-port fixture instead of probing the default ports.
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from adverge.routing import local_discovery, provider_catalog, provider_store
from peerforge import cli

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/

ENV_BY_ENGINE = {
    "ollama": "OLLAMA_BASE_URL",
    "llamacpp": "LLAMACPP_BASE_URL",
    "vllm": "VLLM_BASE_URL",
    # Magnitude was missing here, so `closed_env` never closed it and the test
    # failed on any machine where the Magnitude service is running (it probes
    # 127.0.0.1:10100 by default). The fixture says "every engine points at a
    # port with nothing on it" — that is now true.
    "magnitude": "MAGNITUDE_BASE_URL",
    "strata": "STRATA_BASE_URL",
}
ALL_ENV = tuple(ENV_BY_ENGINE.values())

CLOUD_ORDER = [
    "deepseek", "openai", "openrouter", "nvidia", "amd",
    "token-habour", "cline", "google", "groq", "mistral", "xai", "together",
    "fireworks", "cerebras", "deepinfra", "nebius", "moonshot", "zai",
    "alibaba", "minimax",
]


# ── fake engine ────────────────────────────────────────────────────────────

class _Handler(BaseHTTPRequestHandler):
    """Answer one path from the server's routes table and record the hit."""

    def log_message(self, *args):
        return

    def do_GET(self):
        path = urlsplit(self.path).path
        self.server.hits.append(path)
        delay = getattr(self.server, "delay", {}).get(path)
        if delay:
            time.sleep(delay)
        route = self.server.routes.get(path)
        if route is None:
            self.send_response(404)
            self.end_headers()
            return
        status, body = route
        raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except OSError:  # the client timed out and closed; nothing to answer
            pass


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        return


@pytest.fixture()
def engine_server():
    """Start fake engines on ephemeral loopback ports; stop every one at teardown."""
    servers = []
    hits = {}

    def start(routes, *, delay=None):
        server = _Server(("127.0.0.1", 0), _Handler)
        server.routes = dict(routes)
        server.hits = []
        server.delay = dict(delay or {})
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        servers.append((server, thread))
        base = "http://127.0.0.1:%d" % server.server_address[1]
        hits[base] = server.hits
        return base

    start.hits = hits
    yield start
    for server, thread in servers:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _closed_port() -> int:
    probe = socket.socket()
    try:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]
    finally:
        probe.close()


@pytest.fixture()
def closed_env(monkeypatch):
    """Every engine points at a port with nothing on it; no default-port probe."""
    port = _closed_port()
    for name in ALL_ENV:
        monkeypatch.setenv(name, "http://127.0.0.1:%d" % port)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    return port


def _point(monkeypatch, engine: str, base_url: str) -> None:
    monkeypatch.setenv(ENV_BY_ENGINE[engine], base_url)


def _row(report, engine):
    for row in report["engines"]:
        if row["engine"] == engine:
            return row
    raise AssertionError("no %s row in %r" % (engine, [r["engine"] for r in report["engines"]]))


# ── the report ─────────────────────────────────────────────────────────────

def test_import_does_not_open_a_socket(engine_server):
    """Import is inert: every base URL pointed at a recorder, and importing probes none."""
    base = engine_server({
        "/api/tags": (200, {"models": []}),
        "/v1/models": (200, {"data": []}),
        "/metrics": (200, {}),
    })
    env = {name: base for name in ALL_ENV}
    env["OPENAI_BASE_URL"] = base
    env["PYTHONPATH"] = str(ROOT)
    subprocess.run([sys.executable, "-c",
                    "import adverge.routing.local_discovery"], cwd=str(ROOT),
                   env=env, check=True, timeout=60)
    assert engine_server.hits[base] == []


def test_ollama_models_are_unioned_and_deduped(engine_server, closed_env, monkeypatch):
    base = engine_server({
        "/api/tags": (200, {"models": [{"name": "qwen3:8b"}, {"name": "llama3:8b"}]}),
        "/v1/models": (200, {"data": [{"id": "llama3:8b"}, {"id": "phi4"}]}),
    })
    _point(monkeypatch, "ollama", base)
    row = _row(local_discovery.discover(timeout=0.5), "ollama")
    assert row["available"] is True
    assert row["models"] == ["qwen3:8b", "llama3:8b", "phi4"]
    assert row["model_count"] == 3
    assert row["reason"] is None


def test_unavailable_is_honest(closed_env):
    report = local_discovery.discover(timeout=0.2)
    assert set(report) == {"engines", "scanned_at"}
    assert [row["engine"] for row in report["engines"]] == [
        "ollama", "llamacpp", "vllm", "magnitude", "strata"]
    for row in report["engines"]:
        assert row["available"] is False
        assert row["models"] == [] and row["model_count"] == 0
        assert row["reason"]
        telemetry = row["telemetry"]
        assert telemetry["available"] is False
        assert telemetry["reason"]
        for key in ("speed", "vram", "ram", "active_requests"):
            assert telemetry[key] is None
    assert report["scanned_at"].endswith("Z")


def test_malformed_json_is_reported_not_invented(engine_server, closed_env, monkeypatch):
    base = engine_server({"/api/tags": (200, b"<html>not json</html>"),
                          "/v1/models": (200, b"[]")})
    _point(monkeypatch, "ollama", base)
    row = _row(local_discovery.discover(timeout=0.5), "ollama")
    assert row["available"] is False
    assert row["models"] == []
    assert "malformed JSON" in row["reason"]


def test_one_bad_endpoint_does_not_discard_a_valid_list(engine_server, closed_env,
                                                        monkeypatch):
    base = engine_server({"/api/tags": (500, {"error": "boom"}),
                          "/v1/models": (200, {"data": [{"id": "served"}]})})
    _point(monkeypatch, "ollama", base)
    row = _row(local_discovery.discover(timeout=0.5), "ollama")
    assert row["available"] is True and row["models"] == ["served"]
    assert row["reason"] is None


def test_timeout_is_bounded_and_reported(engine_server, closed_env, monkeypatch):
    base = engine_server({"/api/tags": (200, {"models": []})},
                         delay={"/api/tags": 0.6})
    _point(monkeypatch, "ollama", base)
    started = time.monotonic()
    report = local_discovery.discover(timeout=0.15)
    elapsed = time.monotonic() - started
    assert elapsed < 2.0, elapsed
    row = _row(report, "ollama")
    assert row["available"] is False
    assert "timed out" in row["reason"]


def test_model_lists_are_bounded(engine_server, closed_env, monkeypatch):
    many = [{"id": "m-%04d" % index} for index in range(250)]
    base = engine_server({"/v1/models": (200, {"data": many})})
    _point(monkeypatch, "llamacpp", base)
    row = _row(local_discovery.discover(timeout=0.5), "llamacpp")
    assert len(row["models"]) == local_discovery.MAX_MODELS
    assert row["model_count"] == local_discovery.MAX_MODELS
    assert row["models"][0] == "m-0000"
    assert row["models"][-1] == "m-%04d" % (local_discovery.MAX_MODELS - 1)


def test_env_override_is_normalised_to_an_origin(engine_server, closed_env, monkeypatch):
    base = engine_server({"/api/tags": (200, {"models": [{"name": "qwen3:8b"}]})})
    _point(monkeypatch, "ollama", base + "/v1/")
    row = _row(local_discovery.discover(timeout=0.5), "ollama")
    assert row["base_url"] == base
    assert row["models"] == ["qwen3:8b"]


def test_engines_without_telemetry_report_it_honestly(engine_server, closed_env,
                                                       monkeypatch):
    base = engine_server({"/v1/models": (200, {"data": [{"id": "local-model"}]})})
    _point(monkeypatch, "llamacpp", base)
    telemetry = _row(local_discovery.discover(timeout=0.5), "llamacpp")["telemetry"]
    assert telemetry["available"] is False
    assert telemetry["reason"]


def test_openai_base_url_adds_one_row(engine_server, closed_env, monkeypatch):
    base = engine_server({"/v1/models": (200, {"data": [{"id": "local-model"}]})})
    monkeypatch.setenv("OPENAI_BASE_URL", base)
    report = local_discovery.discover(timeout=0.5)
    assert [row["engine"] for row in report["engines"]][-1] == "openai-compatible"
    assert len(report["engines"]) == 6
    row = _row(report, "openai-compatible")
    assert row["available"] is True and row["models"] == ["local-model"]


def test_invalid_override_is_a_reported_engine_not_a_crash(closed_env, monkeypatch):
    monkeypatch.setenv("VLLM_BASE_URL", "ftp://not-http.example")
    row = _row(local_discovery.discover(timeout=0.2), "vllm")
    assert row["available"] is False and row["base_url"] == ""
    assert "invalid base URL" in row["reason"]


def test_negative_timeout_is_refused():
    with pytest.raises(ValueError):
        local_discovery.discover(timeout=0)
    with pytest.raises(ValueError):
        local_discovery.discover(timeout="soon")


# ── Strata ─────────────────────────────────────────────────────────────────

def test_strata_is_discovered_while_listening_with_no_model(engine_server,
                                                            closed_env, monkeypatch):
    base = engine_server({
        "/api/serving": (200, {"running": True, "port": 47831}),
        "/api/models": (200, {"loaded": None, "current": None, "variants": [
            {"id": "qwen3-30b-iq2m", "state": "available"}]}),
        "/v1/models": (200, {"object": "list", "data": []}),
    })
    _point(monkeypatch, "strata", base)
    row = _row(local_discovery.discover(timeout=0.5), "strata")
    assert row["available"] is False
    assert row["listening"] is True
    assert row["models"] == []
    assert "no model" in row["reason"]


def test_strata_reports_a_loaded_model_and_its_runtime_context(engine_server,
                                                               closed_env, monkeypatch):
    base = engine_server({
        "/api/serving": (200, {"running": True, "port": 47831}),
        "/api/models": (200, {"loaded": "inkling-2-mini-sq-20", "current": None,
                              "variants": [{"id": "inkling-2-mini-sq-20",
                                            "state": "loaded",
                                            "contextMax": 262144}]}),
        "/v1/models": (200, {"object": "list", "data": [{
            "id": "inkling-2-mini-sq-20", "context_length": 65536,
            "meta": {"n_ctx": 65536, "label": "Inkling-2-Mini"}}]}),
    })
    _point(monkeypatch, "strata", base)
    row = _row(local_discovery.discover(timeout=0.5), "strata")
    assert row["available"] is True
    assert row["models"] == ["inkling-2-mini-sq-20"]
    # The runtime window is clamped to the local 8K working ceiling.
    assert row["model_contexts"] == {"inkling-2-mini-sq-20": 8192}


def test_strata_does_not_offer_an_installed_but_unloaded_catalog_row(engine_server,
                                                                    closed_env,
                                                                    monkeypatch):
    base = engine_server({
        "/api/serving": (200, {"running": True}),
        "/api/models": (200, {"loaded": None, "variants": [
            {"id": "inkling-2-mini-sq-20", "state": "installed",
             "contextMax": 65536}]}),
        "/v1/models": (200, {"data": []}),
    })
    _point(monkeypatch, "strata", base)
    row = _row(local_discovery.discover(timeout=0.5), "strata")
    assert row["available"] is False
    assert row["models"] == []


def test_a_generic_openai_model_publishes_its_context(engine_server, closed_env,
                                                       monkeypatch):
    base = engine_server({"/v1/models": (200, {"data": [
        {"id": "local", "context_length": 65536}]})})
    _point(monkeypatch, "vllm", base)
    row = _row(local_discovery.discover(timeout=0.5), "vllm")
    assert row["model_contexts"] == {"local": 8192}


def test_vllm_max_model_len_is_the_context(engine_server, closed_env, monkeypatch):
    base = engine_server({"/v1/models": (200, {"data": [
        {"id": "vllm-model", "max_model_len": 32768}]})})
    _point(monkeypatch, "vllm", base)
    row = _row(local_discovery.discover(timeout=0.5), "vllm")
    assert row["model_contexts"] == {"vllm-model": 8192}


def test_a_4k_local_model_stays_4k(engine_server, closed_env, monkeypatch):
    base = engine_server({"/v1/models": (200, {"data": [
        {"id": "small", "max_model_len": 4096}]})})
    _point(monkeypatch, "vllm", base)
    row = _row(local_discovery.discover(timeout=0.5), "vllm")
    assert row["model_contexts"] == {"small": 4096}


def test_ollama_loaded_context_comes_from_ps(engine_server, closed_env, monkeypatch):
    base = engine_server({
        "/api/tags": (200, {"models": [{"name": "ornith-1.5:9b"}]}),
        "/api/ps": (200, {"models": [{"name": "ornith-1.5:9b",
                                      "context_length": 32768}]}),
        "/v1/models": (200, {"data": [{"id": "ornith-1.5:9b"}]}),
    })
    _point(monkeypatch, "ollama", base)
    row = _row(local_discovery.discover(timeout=0.5), "ollama")
    assert row["model_contexts"] == {"ornith-1.5:9b": 8192}


# ── catalog presets ────────────────────────────────────────────────────────

def test_local_catalog_presets_are_openai_compatible():
    rows = {row["id"]: row for row in provider_catalog.catalog_rows()}
    expected = {
        "ollama": "http://127.0.0.1:11434/v1",
        "llamacpp": "http://127.0.0.1:8081/v1",
        "vllm": "http://127.0.0.1:8000/v1",
        "strata": "http://127.0.0.1:8080/v1",
    }
    for ident, base in expected.items():
        row = rows[ident]
        assert row["base_url"] == base
        assert row["protocol"] == "openai-chat"
        assert row["key_required"] is False
        assert row["api_key_env"] == ""
        assert row["local"] is True


def test_cloud_catalog_order_and_ids_are_unchanged():
    ids = [row["id"] for row in provider_catalog.catalog_rows()]
    assert ids[:len(CLOUD_ORDER)] == CLOUD_ORDER
    assert ids[len(CLOUD_ORDER):] == ["ollama", "llamacpp", "vllm", "magnitude", "strata"]


def test_a_local_preset_builds_a_keyless_record(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    saved = provider_store.save_record({"id": "llamacpp"})
    assert saved["base_url"] == "http://127.0.0.1:8081/v1"
    assert saved["api_protocol"] == "openai-chat"
    assert saved["key_required"] is False
    assert saved["api_key_env"] == ""
    assert saved["key_state"] == "none"


# ── the read route ─────────────────────────────────────────────────────────

REPORT = {
    "engines": [{
        "engine": "ollama",
        "base_url": "http://127.0.0.1:11434",
        "available": True,
        "reason": None,
        "models": ["qwen3:8b"],
        "model_count": 1,
        "telemetry": {"available": False, "reason": "no telemetry",
                      "source": None, "speed": None, "vram": None,
                      "ram": None, "active_requests": None},
    }],
    "scanned_at": "2026-11-21T00:00:00Z",
}


def _report() -> dict:
    return json.loads(json.dumps(REPORT))


def test_read_route_is_registered_beside_the_post(monkeypatch):
    from gui.backend import main
    from gui.backend import providers_routes

    monkeypatch.setattr(local_discovery, "discover", _report)
    assert main.allowed_methods("/api/v3/providers/discover") == ["GET", "POST"]
    status, reply = main.dispatch("GET", "/api/v3/providers/discover")
    assert status == 200
    assert set(reply["payload"]) == {"engines", "scanned_at", "selection"}
    assert reply["payload"]["engines"][0]["engine"] == "ollama"
    # The same path still answers its existing POST form.
    assert main.dispatch("POST", "/api/v3/providers/discover", {})[0] == 400
    # Discovery is read-only: asking does not create a provider record.
    assert providers_routes.h_providers_discover_local(None)[0] == 200


def test_read_route_returns_no_secret(monkeypatch):
    from gui.backend import main

    monkeypatch.setattr(local_discovery, "discover", _report)
    status, reply = main.dispatch("GET", "/api/v3/providers/discover")
    dumped = json.dumps(reply)
    assert status == 200
    assert "api_key" not in dumped
    assert "Authorization" not in dumped


# ── the CLI ────────────────────────────────────────────────────────────────

def test_cli_local_scan_json(monkeypatch, capsys):
    monkeypatch.setattr(local_discovery, "discover", _report)
    code = cli.main(["provider", "discover", "--json"])
    out = capsys.readouterr().out
    assert code == 0
    payload = json.loads(out)
    assert payload["engines"][0]["engine"] == "ollama"
    assert payload["scanned_at"] == REPORT["scanned_at"]


def test_cli_local_scan_human(monkeypatch, capsys):
    monkeypatch.setattr(local_discovery, "discover", _report)
    code = cli.main(["provider", "discover"])
    out = capsys.readouterr().out
    assert code == 0
    assert "Local engines" in out and "ollama" in out
    assert "available" in out


def test_cli_local_scan_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    monkeypatch.setattr(local_discovery, "discover", _report)
    assert cli.main(["provider", "discover", "--json"]) == 0
    capsys.readouterr()
    assert provider_store.records() == []


def test_cli_record_discover_keeps_its_contract(tmp_path, monkeypatch, capsys):
    """`provider discover <id>` is unchanged; the local-only flags need no id."""
    from adverge.routing import provider_client

    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    assert cli.main(["provider", "add", "deepseek"]) == 0
    capsys.readouterr()
    monkeypatch.setattr(
        provider_client, "discover_models",
        lambda base, protocol, key="": {"models": [{"id": "deepseek-chat"}],
                                        "count": 1, "url": "x", "pages": 1})
    assert cli.main(["provider", "discover", "deepseek"]) == 0
    out = capsys.readouterr().out
    assert "deepseek-chat" in out
    assert cli.main(["provider", "discover", "deepseek", "--json"]) == 2
    assert cli.main(["provider", "discover", "--save"]) == 2
