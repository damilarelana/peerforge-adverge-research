"""The ranked decision-model chain: local only, schema-strict, evidence-keeping."""
from __future__ import annotations

import json
import sys
import urllib.error
from pathlib import Path


def _repo_root(fallback_depth: int):
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "pytest.ini").is_file():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.retrieval import decision_models as dm  # noqa: E402

ANSWER = {
    "domain": "culture",
    "source_types": ["web"],
    "coverage": "focused",
    "ambiguous": False,
    "confidence": 0.9,
    "senses": [],
    "reason": "One-Punch Man",
}


class Response:
    def __init__(self, payload: bytes):
        self._payload = payload

    def read(self, _limit: int = 0):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _http_error(code: int, body: str = "") -> urllib.error.HTTPError:
    import io
    return urllib.error.HTTPError("http://x", code, body, {}, io.BytesIO(body.encode()))


class Opener:
    """Routes a URL to a scripted reply; records the requests it saw."""

    def __init__(self, replies):
        self.replies = replies
        self.calls = []

    def open(self, request, timeout=0):
        url = request.full_url
        self.calls.append(url)
        for needle, reply in self.replies.items():
            if needle in url:
                if isinstance(reply, Exception):
                    raise reply
                return Response(reply if isinstance(reply, bytes)
                               else json.dumps(reply).encode())
        raise AssertionError("unexpected URL: " + url)


def test_the_chain_is_local_and_has_no_cloud_decision_model():
    ids = [row["id"] for row in dm.DEFAULT_MODELS]
    assert ids == ["decider-2B", "minicpm5-2b:q4"]
    text = (ROOT / "adverge/retrieval/decision_models.py").read_text(encoding="utf-8")
    for removed in ("pplx-decider", "gemma-4", "openrouter", "FREE_FALLBACK",
                    "free_models"):
        assert removed not in text, removed


def test_parse_accepts_the_schema_and_reads_a_single_source_string():
    assert dm.parse_answer(json.dumps(ANSWER))["domain"] == "culture"
    loose = dict(ANSWER, source_types="web")
    assert dm.parse_answer(json.dumps(loose))["source_types"] == ["web"]


def test_parse_accepts_an_empty_source_list_as_no_preference():
    answer = dm.parse_answer(json.dumps(dict(ANSWER, source_types=[])))
    assert answer is not None
    assert answer["source_types"] == []


def test_parse_rejects_a_partial_or_wrong_vocabulary_answer():
    assert dm.parse_answer('{"domain": "anime"}') is None
    assert dm.parse_answer('{"domain": "culture", "source_types": ["web"]}') is None
    assert dm.parse_answer("not json") is None


def test_the_first_valid_local_model_wins():
    opener = Opener({"127.0.0.1:11434/api/chat": {
        "message": {"content": json.dumps(ANSWER)}}})
    block = {
        "endpoint": "http://127.0.0.1:11434",
        "models": [
            {"id": "first", "provider": "ollama", "endpoint": "chat", "rank": 1},
            {"id": "second", "provider": "ollama", "endpoint": "generate", "rank": 2},
        ],
    }
    result = dm.classify("q", block, opener=opener)
    assert result["model"] == "first"
    assert len(opener.calls) == 1


def test_an_invalid_answer_cascades_with_the_schema_reason():
    opener = Opener({
        "127.0.0.1:11434/api/chat": {"message": {"content": '{"domain": "anime"}'}},
        "127.0.0.1:11434/api/generate": {"response": json.dumps(ANSWER)},
    })
    block = {
        "endpoint": "http://127.0.0.1:11434",
        "models": [
            {"id": "first", "provider": "ollama", "endpoint": "chat", "rank": 1},
            {"id": "second", "provider": "ollama", "endpoint": "generate", "rank": 2},
        ],
    }
    result = dm.classify("q", block, opener=opener)
    assert result["model"] == "second"
    assert result["attempts"][0]["status"] == "invalid"


def test_a_chat_only_model_is_recorded_as_unsupported_not_retried():
    opener = Opener({
        "127.0.0.1:11434/api/generate": _http_error(
            400, '{"error":"\\"d1-2B\\" does not support generate"}'),
        "127.0.0.1:11434/api/chat": {"message": {"content": json.dumps(ANSWER)}},
    })
    block = {
        "endpoint": "http://127.0.0.1:11434",
        "models": [
            {"id": "d1-2B", "provider": "ollama", "endpoint": "generate", "rank": 1},
            {"id": "decider", "provider": "ollama", "endpoint": "chat", "rank": 2},
        ],
    }
    result = dm.classify("q", block, opener=opener)
    statuses = [(row["model"], row["status"]) for row in result["attempts"]]
    assert statuses[0] == ("d1-2B", "unsupported")
    assert result["model"] == "decider"


def test_every_model_failing_returns_no_answer_and_the_full_attempt_log():
    opener = Opener({"127.0.0.1:11434": _http_error(500, "{}")})
    block = {
        "endpoint": "http://127.0.0.1:11434",
        "models": [{"id": "a", "provider": "ollama", "endpoint": "generate", "rank": 1},
                   {"id": "b", "provider": "ollama", "endpoint": "chat", "rank": 2}],
    }
    result = dm.classify("q", block, opener=opener)
    assert result["answer"] is None
    assert len(result["attempts"]) == 2
    assert all(row["status"] != "ok" for row in result["attempts"])


def test_the_binary_decision_model_is_a_medical_probe(monkeypatch):
    calls = []

    def fake_ask(model, instruction, document, timeout):
        calls.append((model, instruction, document))
        return "no  97%", "ok", ""

    monkeypatch.setattr(dm, "_ask_text", fake_ask)
    block = {"models": [{"id": "d1-2B", "provider": "ollama", "kind": "ask",
                         "rank": 1, "timeout_seconds": 4}]}
    result = dm.probe_medical("summary of the Garou versus Saitama fight", block)
    assert result["answer"] == "no"
    assert result["confidence"] == 0.97
    assert calls and "medicine" in calls[0][1]


def test_parse_ask_reads_the_label_and_the_calibration():
    assert dm.parse_ask("no  97%") == {"answer": "no", "confidence": 0.97}
    assert dm.parse_ask("yes 96%") == {"answer": "yes", "confidence": 0.96}
    assert dm.parse_ask("yes") == {"answer": "yes", "confidence": None}
    assert dm.parse_ask("maybe") is None


def test_the_configured_order_is_the_rank_order():
    block = {"models": [
        {"id": "third", "rank": 3}, {"id": "first", "rank": 1},
        {"id": "second", "rank": 2}]}
    assert [row["id"] for row in dm._models(block)] == ["first", "second", "third"]


def test_the_workflow_model_answers_before_the_local_chain(monkeypatch):
    """Prompt understanding runs on the AC mode's own model when one is set."""
    import types
    from adverge.inference import chat
    from adverge.retrieval import synthesize

    seen = {}

    def fake_route(config):
        seen["config"] = config
        return ({"id": "p1", "base_url": "http://127.0.0.1:1"}, "p1",
                "deepseek-v4-flash")

    def fake_complete(record, prompt, **kw):
        seen["prompt"] = prompt
        seen["kwargs"] = kw
        return {"text": '{"domain": "engineering", "source_types": ["web"], '
                        '"coverage": "focused", "confidence": 0.9, '
                        '"ambiguous": false, "senses": [], '
                        '"reason": "a benchmark", "executor": "simulation"}',
                "model": "deepseek-v4-flash"}

    monkeypatch.setattr(synthesize, "route_for", fake_route)
    monkeypatch.setattr(synthesize, "synthesis_key_for", lambda record: "k")
    monkeypatch.setattr(chat, "complete", fake_complete)
    # The local chain must not be reached when the workflow model answered.
    monkeypatch.setattr(dm, "_call_ollama",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("local chain used")))

    result = dm.classify("simulate a damped travelling wave", {}, config={
        "retrieval": {"query_understanding": {"use_workflow_model": True}}})
    assert result["answer"]["method"] == "workflow_model"
    assert result["answer"]["executor"] == "simulation"
    assert result["provider"] == "p1"
    assert result["model"] == "deepseek-v4-flash"
    assert result["attempts"][0]["harness"] == "workflow"
    assert seen["kwargs"]["json_object"] is True


def test_a_failed_workflow_model_falls_back_to_the_local_chain(monkeypatch):
    from adverge.inference import chat
    from adverge.retrieval import synthesize

    monkeypatch.setattr(synthesize, "route_for",
                        lambda config: ({"id": "p1"}, "p1", "m"))
    monkeypatch.setattr(synthesize, "synthesis_key_for", lambda record: "k")

    def boom(record, prompt, **kw):
        raise chat.ChatError("no_key", "no key for this record")

    monkeypatch.setattr(chat, "complete", boom)

    def fake_call(row, prompt, endpoint, opener, timeout):
        return ('{"domain": "general", "source_types": ["web"], "coverage": '
                '"focused", "confidence": 0.7, "ambiguous": false, '
                '"senses": [], "reason": "x"}', "ok", "")

    monkeypatch.setattr(dm, "_call_ollama", fake_call)
    block = {"models": [{"id": "decider-2B", "rank": 1}]}
    result = dm.classify("who is Saitama", block, config={
        "retrieval": {"query_understanding": {"use_workflow_model": True}}})
    assert result["answer"]["method"] == "decision_model"
    assert result["attempts"][0]["status"] == "no_key"
    assert result["attempts"][0]["harness"] == "workflow"


def test_no_config_means_the_local_chain_only(monkeypatch):
    def fake_call(row, prompt, endpoint, opener, timeout):
        return ('{"domain": "general", "source_types": ["web"], "coverage": '
                '"focused", "confidence": 0.7, "ambiguous": false, '
                '"senses": [], "reason": "x"}', "ok", "")

    monkeypatch.setattr(dm, "_call_ollama", fake_call)
    result = dm.classify("who is Saitama", {"models": [{"id": "m", "rank": 1}]})
    assert result["answer"]["method"] == "decision_model"
    assert all(row.get("harness") != "workflow" for row in result["attempts"])


def test_the_executor_defaults_to_research_when_the_model_omits_it():
    text = ('{"domain": "general", "source_types": ["web"], "coverage": '
            '"focused", "confidence": 0.8, "ambiguous": false, "senses": [], '
            '"reason": "x"}')
    assert dm.parse_answer(text)["executor"] == "research"
    text_bad = text.replace('"reason": "x"', '"reason": "x", "executor": "cooking"')
    assert dm.parse_answer(text_bad)["executor"] == "research"
