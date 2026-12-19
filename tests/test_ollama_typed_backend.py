"""Q17: typed decisions through the shared Ollama engine, no new engine."""
from __future__ import annotations

import sys
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.decision.backends import OllamaTypedBackend
from adverge.decision.contract import Question


class FakeTransport:
    def __init__(self, tags=None, body=None):
        self.tags = tags or {"models": [{"name": "qwen3-vl:2b-instruct"}]}
        self.body = body or {"logprobs": [{"token": "A", "logprob": -0.1,
                                            "top_logprobs": [
                                                {"token": "A", "logprob": -0.1},
                                                {"token": "B", "logprob": -1.2}]}]}
        self.calls = []

    def get_json(self, url, timeout):
        self.calls.append(("GET", url))
        return self.tags

    def post_json(self, url, payload, timeout):
        self.calls.append(("POST", url, payload))
        return self.body


def test_available_only_when_model_is_pulled():
    assert OllamaTypedBackend(transport=FakeTransport()).available()["ok"] is True
    missing = FakeTransport(tags={"models": [{"name": "other:latest"}]})
    assert OllamaTypedBackend(transport=missing).available()["reason"] == "model_not_pulled"


def test_logprobs_map_to_choice_and_no_second_engine_is_used():
    transport = FakeTransport()
    backend = OllamaTypedBackend(transport=transport)
    rows = backend.ask("plain text", [Question("choice", "Next?",
                                               ("accept", "regenerate"))])
    assert rows[0].answer == "accept"
    assert rows[0].confidence > 0.5
    assert transport.calls[0][0] == "GET"
    assert transport.calls[1][1].endswith("/api/generate")


def test_yesno_uses_yes_no_tokens():
    body = {"logprobs": [{"token": "yes", "logprob": -0.02,
                          "top_logprobs": [{"token": "yes", "logprob": -0.02},
                                           {"token": "no", "logprob": -3.9}]}]}
    rows = OllamaTypedBackend(transport=FakeTransport(body=body)).ask(
        "text", [Question("yesno", "Is it present?")])
    assert rows[0].answer == "yes" and rows[0].confidence > 0.9


def test_missing_logprobs_is_typed_failure():
    try:
        OllamaTypedBackend(transport=FakeTransport(body={"logprobs": []})).ask(
            "text", [Question("yesno", "Q?")])
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "no_logprobs" in str(exc)
