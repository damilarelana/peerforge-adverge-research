"""Rocq4All warm service: health, token auth, fail-closed client, cached checks."""
from __future__ import annotations

import json
import stat
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from adverge import rocq4all_client as client
from adverge import rocq4all_service as service


def _fake_checker(path: Path) -> Path:
    path.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "if '--help' in sys.argv:\n"
        "    print('usage: checker.exe INPUT'); sys.exit(3)\n"
        "data = open(sys.argv[-1], 'rb').read()\n"
        "if b'ACCEPT' in data:\n"
        "    print('ACCEPT'); sys.exit(0)\n"
        "if b'REJECT' in data:\n"
        "    print('REJECT'); sys.exit(1)\n"
        "print('DECLINED'); sys.exit(2)\n",
        encoding="utf-8",
    )
    path.chmod(0o755)
    return path


def test_service_health_check_cache_and_token(tmp_path, monkeypatch):
    checker = _fake_checker(tmp_path / "checker")
    broker = service.Broker(checker=str(checker), state=tmp_path / "state")
    assert broker.health()["ready"] is True

    class Handler(service.Handler):
        pass

    Handler.broker = broker
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}"
        monkeypatch.setenv("PEERFORGE_ROCQ4ALL_URL", url)
        monkeypatch.setenv("PEERFORGE_ROCQ4ALL_TOKEN_FILE", str(broker.token_file))
        state = client.status()
        assert state["available"] is True and state["ready"] is True
        first = client.check_text("ACCEPT")
        assert first["verdict"] == "ACCEPT" and first["cached"] is False
        second = client.check_text("ACCEPT")
        assert second["verdict"] == "ACCEPT" and second["cached"] is True
        rejected = client.check_text("REJECT")
        assert rejected["verdict"] == "REJECT" and rejected["accepted"] is False
        monkeypatch.delenv("PEERFORGE_ROCQ4ALL_TOKEN", raising=False)
        with monkeypatch.context() as missing_ctx:
            missing_ctx.setattr(client, "token_candidates",
                                lambda env=None, home=None: (tmp_path / "missing-token",))
            with pytest.raises(client.Rocq4AllUnavailable):
                client.check_text("ACCEPT")
        wrong = tmp_path / "wrong-token"
        wrong.write_text("wrong\n", encoding="utf-8")
        monkeypatch.setenv("PEERFORGE_ROCQ4ALL_TOKEN_FILE", str(wrong))
        rejected_status = client.status()
        assert rejected_status["ready"] is False
        assert "rejected" in rejected_status["reason"]
    finally:
        server.shutdown()
        server.server_close()


def test_token_file_override_and_mode(tmp_path, monkeypatch):
    token_file = tmp_path / "run" / "token"
    monkeypatch.setenv("PEERFORGE_ROCQ4ALL_TOKEN_FILE", str(token_file))
    monkeypatch.setenv("PEERFORGE_ROCQ4ALL_TOKEN_MODE", "0644")
    token, path = service.load_or_create_token(tmp_path / "state")
    assert path == token_file and token
    assert stat.S_IMODE(token_file.stat().st_mode) == 0o644
    assert stat.S_IMODE(token_file.parent.stat().st_mode) & 0o111


def test_request_body_limit_covers_base64_expansion():
    max_input = 32 * 1024 * 1024
    limit = service.request_body_limit(max_input)
    assert limit >= ((max_input + 2) // 3) * 4 + 1024
    assert service.request_body_limit(1024) >= 1024 * 1024


def test_service_is_ac_mode_environment_agnostic(tmp_path, monkeypatch):
    for key, value in {
        "ADVERGE_RUN_MODE": "swarm_solo",
        "ADVERGE_MODE": "swarm_phased",
        "ADVERGE_UTILITY_MODE": "swarm_verifier",
        "ADVERGE_UTILITY_MODES": "swarm_rsi,swarm_batch",
        "PEERFORGE_MODE": "swarm_sequential",
    }.items():
        monkeypatch.setenv(key, value)
    checker = _fake_checker(tmp_path / "checker")
    broker = service.Broker(checker=str(checker), state=tmp_path / "state")
    assert broker.health()["ready"] is True
    result = broker.check(b"ACCEPT", dialect="lean", flags=["--explain"])
    assert result["verdict"] == "ACCEPT" and result["accepted"] is True
    assert result["input_sha256"]


def test_client_is_fail_closed_when_service_is_absent(monkeypatch):
    monkeypatch.setenv("PEERFORGE_ROCQ4ALL_URL", "http://127.0.0.1:1")
    record = client.status(timeout=0.2)
    assert record["available"] is False and record["ready"] is False
    with pytest.raises(client.Rocq4AllUnavailable):
        client.require_ready(timeout=0.2)
