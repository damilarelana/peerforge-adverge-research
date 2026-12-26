"""The direct-model floor: labelled, cached, and never merged into the claims."""
from __future__ import annotations

import json
import sys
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

from adverge.retrieval import direct_answer


def _claims(texts):
    return [{"text": text, "source_title": "source"} for text in texts]


def test_a_run_with_no_claims_always_needs_the_floor():
    decision = direct_answer.needed("summary of the Garou versus Saitama fight", [])
    assert decision["needed"] is True
    assert decision["reason"] == "no_claims"


def test_claims_that_share_the_question_vocabulary_do_not_need_the_floor():
    decision = direct_answer.needed(
        "summary of the Garou versus Saitama fight",
        _claims(["Garou fought Saitama on a moon.", "Saitama defeated Garou."]))
    assert decision["needed"] is False
    assert decision["overlap"]["score"] >= direct_answer.MIN_OVERLAP


def test_unrelated_claims_need_the_floor_and_the_overlap_is_reported():
    decision = direct_answer.needed(
        "summary of the Garou versus Saitama fight",
        _claims(["Gangliosides interact with CD3 on cell membranes."]))
    assert decision["needed"] is True
    assert decision["reason"] == "claims_do_not_share_the_question"
    assert "garou" in decision["overlap"]["terms"]


def test_build_writes_an_ungrounded_record_once(tmp_path, monkeypatch):
    calls = []

    def fake_route(config):
        return ({"id": "rec", "key_required": False}, "rec", "model-x")

    def fake_complete(*args, **kwargs):
        calls.append(kwargs)
        return {"text": "Garou is a character in One-Punch Man.", "model": "model-x"}

    monkeypatch.setattr(direct_answer, "_route", fake_route)
    monkeypatch.setattr(direct_answer, "_write", lambda path, payload: None)
    payload = direct_answer.build(tmp_path, "who is Garou", {}, client=fake_complete)
    assert payload["grounded"] is False
    assert payload["basis"] == "direct_model"
    assert "One-Punch Man" in payload["text"]
    assert calls and calls[0]["json_object"] is False


def test_build_returns_none_without_a_route(monkeypatch):
    monkeypatch.setattr(direct_answer, "_route", lambda config: (None, "", ""))
    assert direct_answer.build(None, "q", {}) is None


def test_maybe_uses_the_cached_answer_and_does_not_call_again(tmp_path, monkeypatch):
    (tmp_path / direct_answer.ARTIFACT).write_text(json.dumps({
        "status": "ok", "text": "cached answer", "grounded": False,
        "model": "m", "provider_id": "p"}), encoding="utf-8")
    called = []
    monkeypatch.setattr(direct_answer, "build",
                        lambda *a, **k: called.append(1))
    decision = direct_answer.maybe(
        tmp_path, "summary of the Garou versus Saitama fight",
        {"claim_source_map": []}, {})
    assert decision["needed"] is True
    assert decision["answer"]["text"] == "cached answer"
    assert not called


def test_the_floor_is_not_shown_when_the_claims_cover_the_question(monkeypatch):
    called = []
    monkeypatch.setattr(direct_answer, "build", lambda *a, **k: called.append(1))
    decision = direct_answer.maybe(
        Path("/tmp/does-not-exist"), "who is Garou",
        {"claim_source_map": _claims(["Garou is a One-Punch Man character."])}, {})
    assert decision["needed"] is False
    assert decision["answer"] is None
    assert not called
