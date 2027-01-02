"""A dropped HTTP connection is retried, not treated as a failed run."""
from __future__ import annotations

import http.client

import pytest

from adverge.retrieval import adapters


class _Opener:
    def open(self, *_args, **_kwargs):
        raise http.client.RemoteDisconnected("remote end closed connection")


def test_remote_disconnect_is_a_retryable_network_verdict(monkeypatch):
    adapter = adapters.HttpAdapter({}, "general", {})
    monkeypatch.setattr(adapters.urllib.request, "build_opener",
                        lambda *_args, **_kwargs: _Opener())
    monkeypatch.setattr(adapters.time, "sleep", lambda _seconds: None)
    with pytest.raises(adapters.HttpVerdict) as caught:
        adapter._get("https://example.test/records")
    assert caught.value.verdict == "error"
    assert caught.value.reason == "network_or_timeout"
