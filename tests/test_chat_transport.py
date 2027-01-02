"""The completion transport compresses only where the wire protocol accepts it.

The Messages protocol endpoint accepts a gzip request body; a gateway that
speaks the same wire may not. These tests pin the exact-host allowlist and the
16 KB floor, so a large prompt does not become a 400 on another provider.
"""
from __future__ import annotations

import gzip
import io
import json
import urllib.error

from adverge.inference import chat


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
    def __init__(self, payload):
        self.requests = []
        self._payload = payload

    def open(self, request, timeout=None):
        self.requests.append(request)
        return _Response(self._payload)


WIRE = {"content": [{"type": "text", "text": "ok"}],
        "usage": {"input_tokens": 3, "output_tokens": 1}}


def _headers(request):
    return {key.lower(): value for key, value in request.headers.items()}


def test_a_large_protocol_body_is_gzipped():
    opener = _Opener(WIRE)
    record = {"api_protocol": "anthropic-messages", "model": "m",
              "base_url": "https://api.anthropic.com"}  # protocol: wire host
    out = chat.complete(record, "x" * 20000, api_key="k", opener=opener,
                        sleep=lambda _s: None)
    assert out["text"] == "ok"
    sent = opener.requests[-1]
    assert _headers(sent)["content-encoding"] == "gzip"
    assert gzip.decompress(sent.data).startswith(b"{")


def test_a_small_protocol_body_is_sent_as_is():
    opener = _Opener(WIRE)
    record = {"api_protocol": "anthropic-messages", "model": "m",
              "base_url": "https://api.anthropic.com"}  # protocol: wire host
    chat.complete(record, "hi", api_key="k", opener=opener,
                  sleep=lambda _s: None)
    sent = opener.requests[-1]
    assert "content-encoding" not in _headers(sent)
    assert json.loads(sent.data.decode("utf-8"))["model"] == "m"


def test_a_large_body_to_another_endpoint_is_not_compressed():
    opener = _Opener({"choices": [{"message": {"content": "ok"}}],
                      "usage": {"prompt_tokens": 1, "completion_tokens": 1}})
    record = {"api_protocol": "openai-chat", "model": "m",
              "base_url": "https://example.test/v1"}
    chat.complete(record, "x" * 20000, api_key="k", opener=opener,
                  sleep=lambda _s: None)
    sent = opener.requests[-1]
    assert "content-encoding" not in _headers(sent)
    assert sent.data.startswith(b"{")


class _SequenceOpener:
    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.requests = []

    def open(self, request, timeout=None):
        self.requests.append(request)
        return _Response(self.payloads.pop(0))


def test_a_local_endpoint_leaves_the_json_hint_to_the_prompt():
    opener = _Opener({"choices": [{"message": {"content": "{}"},
                                   "finish_reason": "stop"}],
                      "usage": {}})
    record = {"api_protocol": "openai-chat", "model": "m",
              "base_url": "http://127.0.0.1:8080/v1"}
    chat.complete(record, "hi", api_key="", json_object=True, opener=opener,
                  sleep=lambda _s: None)
    body = json.loads(opener.requests[-1].data.decode("utf-8"))
    assert "response_format" not in body


def test_structured_output_502_retries_without_the_response_format_hint():
    class _Opener:
        def __init__(self):
            self.requests = []

        def open(self, request, timeout=None):
            self.requests.append(request)
            if len(self.requests) == 1:
                raise urllib.error.HTTPError(
                    "https://example.test/v1/chat/completions", 502,
                    "Bad Gateway", {}, io.BytesIO(
                        b'{"error":{"code":"structured_output_failed"}}'))
            return _Response({"choices": [{"message": {"content": "ok"},
                                           "finish_reason": "stop"}],
                               "usage": {"prompt_tokens": 1,
                                         "completion_tokens": 1}})

    opener = _Opener()
    record = {"api_protocol": "openai-chat", "model": "m",
              "base_url": "https://example.test/v1"}
    out = chat.complete(record, "hi", api_key="k", json_object=True,
                        opener=opener, sleep=lambda _s: None)
    assert out["text"] == "ok"
    bodies = [json.loads(request.data.decode("utf-8"))
              for request in opener.requests]
    assert "response_format" in bodies[0]
    assert "response_format" not in bodies[1]


def test_an_empty_length_completion_retries_with_a_larger_budget():
    opener = _SequenceOpener([
        {"choices": [{"message": {"content": ""}, "finish_reason": "length"}],
         "usage": {}},
        {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
         "usage": {"prompt_tokens": 1, "completion_tokens": 1}},
    ])
    record = {"api_protocol": "openai-chat", "model": "m",
              "base_url": "https://example.test/v1"}
    out = chat.complete(record, "hi", api_key="k", max_tokens=3000,
                        opener=opener, sleep=lambda _s: None)
    assert out["text"] == "ok"
    assert out["attempts"] == 2
    bodies = [json.loads(request.data.decode("utf-8"))
              for request in opener.requests]
    assert [body["max_tokens"] for body in bodies] == [3000, 6000]
