"""PART 391: an answer from the records collected before a halt."""
from __future__ import annotations

from pathlib import Path

from adverge.retrieval import loop, synthesize
from adverge.retrieval.contract import SourceRecord


class _Session:
    def __init__(self, task_dir: Path):
        self.task_dir = task_dir
        self.state = {}
        self.saved = 0

    def save(self):
        self.saved += 1


def _records():
    return [SourceRecord(id="doi:10.1/a", title="Trial A", retrieved_by="pubmed",
                         verdict="ok",
                         text="Metformin reduced HbA1c by 1.2 percentage points."),
            SourceRecord(id="doi:10.1/b", title="Trial B", retrieved_by="pubmed",
                         verdict="ok",
                         text="No effect was observed on body weight.")]


def _config(**extra):
    return {"retrieval": {"synthesis": {"enabled": True, **extra}}}


def test_a_timeout_writes_a_partial_answer(monkeypatch, tmp_path: Path):
    calls = {}

    def fake_run(question, records, config, *, task_dir=None, client=None, **kwargs):
        calls["records"] = len(records)
        calls["task_dir"] = task_dir
        return {"status": "ok", "method": "synthesis", "sections": [],
                "validation": {"accepted": 1, "dropped": 0, "reasons": {}},
                "claims": 2, "usage": {"input_tokens": 1, "output_tokens": 1},
                "duration_ms": 3, "calls_made": 1}

    monkeypatch.setattr(synthesize, "run", fake_run)
    session = _Session(tmp_path)
    loop._partial_synthesis(session, "q", _config(), _records(),
                            {"authority": 0.4}, {"pubmed": 0.5}, "timeout")
    block = session.state["synthesis"]
    assert block["status"] == "ok"
    assert block["partial"] is True
    assert block["halted_reason"] == "timeout"
    assert block["records_considered"] == 2
    assert calls["records"] == 2
    assert calls["task_dir"] == tmp_path
    assert session.saved == 1


def test_a_budget_halt_does_not_spend_after_the_refusal(monkeypatch, tmp_path: Path):
    called = []
    monkeypatch.setattr(synthesize, "run", lambda *a, **k: called.append(1))
    session = _Session(tmp_path)
    loop._partial_synthesis(session, "q", _config(), _records(),
                            {"authority": 0.4}, {"pubmed": 0.5}, "budget")
    assert called == []
    assert "synthesis" not in session.state


def test_a_budget_halt_can_be_opted_in(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(synthesize, "run", lambda *a, **k: {
        "status": "ok", "sections": [], "claims": 1,
        "validation": {"accepted": 1, "dropped": 0, "reasons": {}}})
    session = _Session(tmp_path)
    loop._partial_synthesis(session, "q",
                            _config(partial_on_halt={"enabled": True, "budget": True}),
                            _records(), {"authority": 0.4}, {"pubmed": 0.5},
                            "budget")
    assert session.state["synthesis"]["partial"] is True
    assert session.state["synthesis"]["halted_reason"] == "budget"


def test_a_disabled_policy_writes_nothing(monkeypatch, tmp_path: Path):
    called = []
    monkeypatch.setattr(synthesize, "run", lambda *a, **k: called.append(1))
    session = _Session(tmp_path)
    loop._partial_synthesis(session, "q",
                            _config(partial_on_halt={"enabled": False}),
                            _records(), {"authority": 0.4}, {"pubmed": 0.5},
                            "timeout")
    assert called == []
    assert "synthesis" not in session.state
