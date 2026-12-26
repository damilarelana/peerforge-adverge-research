"""The completion path honours the local-llm arbiter for the two tuned engines."""
from __future__ import annotations

import io
import json
import urllib.error

import pytest

from adverge.inference import chat
from scripts import local_engine


class _Response:
    def __init__(self, payload):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, _limit=-1):
        return json.dumps(self._payload).encode("utf-8")


class _Opener:
    def __init__(self, *results):
        self._results = list(results)
        self.calls = 0

    def open(self, request, timeout=None):
        self.calls += 1
        result = self._results.pop(0) if len(self._results) > 1 else self._results[0]
        if isinstance(result, BaseException):
            raise result
        return _Response(result)


OK = {"choices": [{"message": {"content": "ready"}, "finish_reason": "stop"}],
      "usage": {"prompt_tokens": 1, "completion_tokens": 1}}
MAGNITUDE = {"api_protocol": "openai-chat", "model": local_engine.MAGNITUDE_MODEL,
             "base_url": "http://127.0.0.1:10100/inference/v1"}


def test_a_magnitude_completion_runs_arbiter_ensure_first(monkeypatch):
    seen = []
    monkeypatch.setattr(local_engine, "ensure_ready", lambda engine: seen.append(engine))
    opener = _Opener(OK)
    out = chat._complete(MAGNITUDE, "hi", api_key="k", opener=opener,
                         sleep=lambda _s: None)
    assert out["text"] == "ready"
    assert seen == ["magnitude"]
    assert opener.calls == 1


def test_arbiter_failure_is_a_local_engine_error(monkeypatch):
    def boom(_engine):
        raise local_engine.LocalEngineError("strata", "engine failed")

    monkeypatch.setattr(local_engine, "ensure_ready", boom)
    record = {"api_protocol": "openai-chat", "model": "qwen4-35b-a3b-compact",
              "base_url": "http://127.0.0.1:8080/v1"}
    with pytest.raises(chat.ChatError) as caught:
        chat._complete(record, "hi", api_key="k", opener=_Opener(OK),
                       sleep=lambda _s: None)
    assert caught.value.code == "local_engine"
    assert "HARNESS-STRATA.md" in str(caught.value)


def test_a_503_triggers_recovery_and_retry(monkeypatch):
    recovered = []
    delays = []
    monkeypatch.setattr(local_engine, "ensure_ready", lambda engine, **kw: None)

    def recovery(engine, status, body):
        recovered.append((engine, status))
        return 0.0

    monkeypatch.setattr(local_engine, "recovery_delay", recovery)
    failure = urllib.error.HTTPError(
        "http://127.0.0.1:10100/inference/v1/chat/completions", 503,
        "Service Unavailable", {}, io.BytesIO(b'{"error":"not serving yet"}'))
    opener = _Opener(failure, OK)
    out = chat._complete(MAGNITUDE, "hi", api_key="k", opener=opener,
                         sleep=delays.append)
    assert out["text"] == "ready"
    assert recovered == [("magnitude", 503)]
    assert delays == [0.0]
    assert opener.calls == 2
