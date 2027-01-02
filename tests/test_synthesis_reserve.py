"""PART 393: the reserved synthesis slot and the budget-halt partial answer."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from adverge.retrieval import loop, synthesize
from adverge.retrieval.contract import SourceRecord
from adverge.retrieval.session import RequestAccountant


def test_a_reserved_slot_is_treated_as_spent_by_retrieval():
    accountant = RequestAccountant(max_requests=2, max_fetches=10, max_usd=1.0)
    reserve = accountant.reserve(1, 0.0)
    assert reserve == {"requests": 1, "usd": 0.0}
    assert accountant.before_request() is True
    # requests == 1 and one more is reserved, so the second retrieval call is
    # refused; the reserved call still fits.
    assert accountant.before_request() is False
    accountant.consume_reserve(reserve)
    assert accountant.requests == 2
    assert accountant.snapshot()["reserved_requests"] == 0
    assert accountant.before_request() is False


def test_a_released_slot_returns_capacity_without_charging():
    accountant = RequestAccountant(max_requests=1, max_fetches=1, max_usd=1.0)
    reserve = accountant.reserve(1, 0.0)
    assert accountant.before_request() is False
    accountant.release_reserve(reserve)
    assert accountant.requests == 0
    assert accountant.before_request() is True
    assert accountant.usd == 0.0


def test_a_reserve_is_clamped_to_the_remaining_budget():
    accountant = RequestAccountant(max_requests=1, max_fetches=1, max_usd=0.01)
    assert accountant.reserve(5, 10.0) == {"requests": 1, "usd": 0.01}
    assert accountant.snapshot()["reserved_usd"] == 0.01
    assert accountant.before_request(cost_usd=0.0) is False


def _config(**synthesis):
    block = {"enabled": True, "max_tokens": 2000,
             "pricing": {"cost_per_mtok_in": None, "cost_per_mtok_out": None},
             "partial_on_halt": {"enabled": True, "budget": False}}
    block.update(synthesis)
    return {"retrieval": {"synthesis": block}}


def test_the_reserve_is_the_whole_call_plan_and_arithmetic_dollars(tmp_path):
    # Solo synthesis (1) + the strict judge (1) + its lenient second opinion (1).
    session = SimpleNamespace(
        accountant=RequestAccountant(5, 5, 10.0), state={}, task_dir=tmp_path)
    reserve = loop._reserve_synthesis(session, _config())
    assert reserve == {"requests": 3, "usd": 0.0}
    priced = _config(pricing={"cost_per_mtok_in": 1.0, "cost_per_mtok_out": 2.0})
    other = SimpleNamespace(
        accountant=RequestAccountant(5, 5, 10.0), state={}, task_dir=tmp_path)
    reserve = loop._reserve_synthesis(other, priced)
    assert reserve["requests"] == 3
    assert reserve["usd"] == pytest.approx(3 * (6000 * 1.0 + 2000 * 2.0) / 1e6)


def test_no_reserve_when_the_operator_opts_into_a_budget_overspend(tmp_path):
    session = SimpleNamespace(accountant=RequestAccountant(5, 5, 1.0), state={},
                              task_dir=tmp_path)
    assert loop._reserve_synthesis(
        session, _config(partial_on_halt={"enabled": True, "budget": True})
    ) == {"requests": 0, "usd": 0.0}
    assert loop._reserve_synthesis(
        session, _config(enabled=False)) == {"requests": 0, "usd": 0.0}


class _Session:
    def __init__(self, accountant, task_dir):
        self.accountant = accountant
        self.state = {}
        self.task_dir = task_dir

    def save(self):
        pass


def _record():
    return SourceRecord(id="doi:10.1000/x", title="A trial", url="",
                        retrieved_by="openalex", verdict="ok",
                        authority=1, rerank=1.0)


def _patch_synthesis(monkeypatch, **block):
    calls = []

    def fake(question, records, config, task_dir=None, **kwargs):
        calls.append(list(records))
        return {"status": "ok", "method": "synthesis", "sections": [],
                "usage": {"input_tokens": 10, "output_tokens": 5},
                "calls_made": 1, **block}

    monkeypatch.setattr(synthesize, "run", fake)
    return calls


def test_a_budget_halt_spends_the_reserved_slot_and_answers(tmp_path, monkeypatch):
    calls = _patch_synthesis(monkeypatch)
    accountant = RequestAccountant(2, 2, 1.0)
    reserve = accountant.reserve(1, 0.0)
    session = _Session(accountant, tmp_path)
    loop._partial_synthesis(session, "q", _config(), [_record()], {}, {},
                            "budget", reserve=reserve)
    assert calls, "the reserved synthesis call ran"
    block = session.state["synthesis"]
    assert block["partial"] is True and block["halted_reason"] == "budget"
    assert block["reserved"] is True
    assert accountant.requests == 1 and accountant.snapshot()["reserved_requests"] == 0


def test_a_budget_halt_without_a_reserve_still_refuses_by_default(
        tmp_path, monkeypatch):
    calls = _patch_synthesis(monkeypatch)
    accountant = RequestAccountant(2, 2, 1.0)
    session = _Session(accountant, tmp_path)
    loop._partial_synthesis(session, "q", _config(), [_record()], {}, {}, "budget")
    assert calls == []
    assert "synthesis" not in session.state


def test_a_reserve_is_released_when_no_records_exist(tmp_path, monkeypatch):
    calls = _patch_synthesis(monkeypatch)
    accountant = RequestAccountant(2, 2, 1.0)
    reserve = accountant.reserve(1, 0.0)
    session = _Session(accountant, tmp_path)
    loop._partial_synthesis(session, "q", _config(), [], {}, {}, "budget",
                            reserve=reserve)
    assert calls == []
    assert accountant.snapshot()["reserved_requests"] == 0
    assert accountant.requests == 0


def test_the_reserve_is_worst_case_and_an_overage_is_charged(tmp_path):
    cfg = _config(max_input_tokens=1000,
                  pricing={"cost_per_mtok_in": 1.0,
                           "cost_per_mtok_out": 2.0,
                           "max_cost_usd_per_call": None})
    accountant = RequestAccountant(10, 10, 10.0)
    session = _Session(accountant, tmp_path)
    reserve = loop._reserve_synthesis(session, cfg)
    assert reserve["requests"] == 3
    assert reserve["usd"] == pytest.approx(3 * (1000 * 1.0 + 2000 * 2.0) / 1e6)
    block = {"status": "ok", "usage": {"input_tokens": 1500,
                                       "output_tokens": 2500}}
    loop._settle_reserve(session, reserve, block, cfg)
    assert block["reserve"]["overage_usd"] == pytest.approx(
        (1500 * 1.0 + 2500 * 2.0) / 1e6 - reserve["usd"] / 3)
    assert accountant.usd == pytest.approx(
        (1500 * 1.0 + 2500 * 2.0) / 1e6)


def test_a_strict_reserve_refuses_rather_than_partially_fitting(tmp_path):
    accountant = RequestAccountant(max_requests=1, max_fetches=1, max_usd=0.01)
    assert accountant.reserve(2, 0.0, strict=True) == {"requests": 0, "usd": 0.0}
    assert accountant.reserve(1, 0.02, strict=True) == {"requests": 0, "usd": 0.0}
    assert accountant.snapshot()["reserved_requests"] == 0
    full = _Session(RequestAccountant(0, 1, 1.0), tmp_path)
    assert loop._reserve_synthesis(full, _config()) == {
        "requests": 0, "usd": 0.0}
    assert full.state["synthesis_suppressed"] == "budget"


def test_the_run_refuses_when_it_cannot_afford_one_answer():
    assert loop._answer_budget_insufficient(
        _config(), {"requests": 0, "usd": 0.0}) is True
    assert loop._answer_budget_insufficient(
        _config(), {"requests": 1, "usd": 0.0}) is False
    assert loop._answer_budget_insufficient(
        _config(require_answer_budget=False),
        {"requests": 0, "usd": 0.0}) is False
    assert loop._answer_budget_insufficient(
        _config(partial_on_halt={"enabled": True, "budget": True}),
        {"requests": 0, "usd": 0.0}) is False
    assert loop._answer_budget_insufficient(
        _config(enabled=False), {"requests": 0, "usd": 0.0}) is False
