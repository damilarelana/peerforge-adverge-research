"""The synthesis pass (PART 373): grounded prose, or a named fallback.

The report was extractive by construction. These tests pin the contract that
makes a model-written answer safe to publish: only the selected claims, only
real citation ids, only numbers present in the cited claim, and an explicit
retraction note. Every refusal is a named reason, never a silent rewrite.
"""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path

import pytest

from adverge.retrieval import report, synthesize

RECORDS = [
    {
        "id": "r1", "verdict": "ok", "title": "Trial A", "url": "https://a.test",
        "evidence_level": 2, "retracted": False, "retrieved_by": "pubmed",
        "text": ("Metformin reduced HbA1c by 1.2 percentage points in adults "
                 "with type 2 diabetes compared with placebo over six months. "
                 "The effect was consistent across age groups."),
    },
    {
        "id": "r2", "verdict": "ok", "title": "Trial B", "url": "https://b.test",
        "evidence_level": 2, "retracted": False, "retrieved_by": "pubmed",
        "text": ("No effect was observed on body weight over six months in the "
                 "same cohort, and the withdrawal rate did not differ from "
                 "placebo."),
    },
]


def _state(records=None):
    rows = records if records is not None else RECORDS
    return {"task_id": "t-synth", "question": "Does metformin reduce HbA1c?",
            "records": rows, "ranked_ids": [row["id"] for row in rows],
            "phase": "completed"}


def _provider_state(tmp_path: Path) -> None:
    (tmp_path / "provider_records.json").write_text(json.dumps({"providers": [{
        "id": "deepseek", "provider": "deepseek", "display_name": "deepseek",
        "base_url": "https://api.deepseek.com/v1",
        "api_protocol": "openai-chat", "api_key_env": "DEEPSEEK_API_KEY",
        "key_required": True, "model": "deepseek-flash", "models": [
            {"id": "deepseek-flash", "name": "flash"}], "curated": [],
        "free": []}]}))
    (tmp_path / "harness_mappings.json").write_text(json.dumps({"mappings": {
        "opencode": {"enabled": True, "provider_id": "deepseek",
                     "model_id": "deepseek-flash"}}}))
    (tmp_path / "credentials.json").write_text(json.dumps({
        "credentials": {"deepseek": {"value": "test-key-not-real", "env": "DEEPSEEK_API_KEY", "updated_at": 0}}}))


@pytest.fixture()
def provider_state(tmp_path, monkeypatch):
    _provider_state(tmp_path)
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    return tmp_path


def _claims():
    rows, _ = report.select_claims([dict(row) for row in RECORDS])
    return rows


def _answer(claims, text=None, citations=None):
    first = claims[0]
    return {"sections": [{"heading": "Glycaemic control", "paragraphs": [{
        "text": text or (
            "Metformin lowered HbA1c by 1.2 percentage points versus placebo "
            "in adults with type 2 diabetes over six months."),
        "citations": citations or [first["claim_id"]]}]}],
        "uncertainties": ["Long-term outcomes were not reported."]}


def test_prompt_uses_the_configured_paragraph_and_block_limits():
    prompt = synthesize.build_prompt(
        "Does metformin reduce HbA1c?",
        [{"id": "c0001", "text": "Metformin reduced HbA1c by 1.2 points.",
          "source": "Trial A", "scope": "full_text", "contradicted": False}])
    assert "%d-%d characters" % (synthesize.MIN_PARAGRAPH,
                                 synthesize.MAX_PARAGRAPH) in prompt
    assert "up to %d blocks" % synthesize.MAX_BLOCKS_PER_SECTION in prompt
    assert "%d-%d characters" % (synthesize.MAX_BLOCKS_PER_SECTION,
                                 synthesize.MIN_PARAGRAPH) not in prompt
    assert "up to %d blocks" % synthesize.MAX_PARAGRAPH not in prompt


def test_a_reasoning_trace_never_reaches_the_published_answer():
    """A model's visible thought block is not answer text.

    The paragraph still has to be grounded and cited; only the trace wrapper is
    removed before validation. Fenced and labelled forms are removed too.
    """
    claims = synthesize._claims([dict(row) for row in RECORDS])
    first = claims[0]["id"]
    body = (
        "Metformin lowered HbA1c by 1.2 percentage points versus placebo in "
        "adults with type 2 diabetes over six months.")

    def payload_for(text):
        return {"sections": [{"heading": "Answer", "paragraphs": [{
            "text": text, "citations": [first]}]}], "uncertainties": []}

    payload = payload_for(
        "<thinking>First compare the arms, then check the citation.</thinking> "
        + body)
    sections, stats = synthesize.validate(payload, claims)
    assert stats["accepted"] == 1
    text = sections["sections"][0]["paragraphs"][0]["text"]
    assert "thinking" not in text.lower()
    assert "First compare" not in text
    assert body in text
    fenced = payload_for("```thinking\ninternal plan\n``` " + body)
    sections, stats = synthesize.validate(fenced, claims)
    assert stats["accepted"] == 1
    assert "internal plan" not in sections["sections"][0]["paragraphs"][0]["text"]


def test_a_grounded_answer_is_accepted(provider_state):
    claims = _claims()
    calls = []

    def fake(record, prompt, **kwargs):
        calls.append(prompt)
        return {"text": json.dumps(_answer(claims)), "model": "fake",
                "usage": {"input_tokens": 10, "output_tokens": 20}}

    result = synthesize.run("Does metformin reduce HbA1c?", RECORDS,
                            {"retrieval": {"synthesis": {"enabled": True}}},
                            client=fake)
    assert result["status"] == "ok"
    assert result["sections"][0]["paragraphs"][0]["citations"] == [claims[0]["claim_id"]]
    assert result["validation"]["dropped"] == 0
    assert claims[0]["claim_id"] in calls[0]


def test_a_hallucinated_number_drops_the_paragraph(provider_state):
    claims = _claims()

    def fake(record, prompt, **kwargs):
        return {"text": json.dumps(_answer(
            claims, text=("Metformin lowered HbA1c by 4.9 percentage points "
                          "versus placebo in adults with type 2 diabetes over "
                          "six months."))), "model": "fake"}

    result = synthesize.run("Does metformin reduce HbA1c?", RECORDS,
                            {"retrieval": {"synthesis": {
                                "enabled": True,
                                "entailment": {"second_opinion": False}}}},
                            client=fake)
    assert result["status"] == "fallback"
    assert result["reason"] == "no_grounded_paragraph"
    assert result["validation"]["reasons"]["unverified_number"] == 1


def test_an_unknown_citation_is_dropped(provider_state):
    claims = _claims()

    def fake(record, prompt, **kwargs):
        return {"text": json.dumps(_answer(claims, citations=["c9999"])),
                "model": "fake"}

    result = synthesize.run("Does metformin reduce HbA1c?", RECORDS,
                            {"retrieval": {"synthesis": {
                                "enabled": True,
                                "entailment": {"second_opinion": False}}}},
                            client=fake)
    assert result["status"] == "fallback"
    assert result["validation"]["reasons"]["unknown_citation"] == 1


def test_a_retracted_source_must_be_named(provider_state):
    retracted = [dict(RECORDS[0], retracted=True)] + RECORDS[1:]
    claims, _ = report.select_claims([dict(row) for row in retracted])
    assert claims[0]["verification_status"] == "contradicted"

    def fake(record, prompt, **kwargs):
        return {"text": json.dumps(_answer(claims)), "model": "fake"}

    result = synthesize.run("Does metformin reduce HbA1c?", retracted,
                            {"retrieval": {"synthesis": {"enabled": True}}},
                            client=fake)
    assert result["status"] == "fallback"
    assert result["validation"]["reasons"]["retracted_without_note"] == 1


def test_a_model_failure_is_a_named_fallback(provider_state):
    def failing(record, prompt, **kwargs):
        raise synthesize.chat.ChatError("network", "connection reset")

    result = synthesize.run("Does metformin reduce HbA1c?", RECORDS,
                            {"retrieval": {"synthesis": {"enabled": True}}},
                            client=failing)
    assert result["status"] == "fallback"
    assert result["reason"] == "model_network"
    assert result["attempts"][0]["error"] == "network"


def test_a_missing_key_is_not_a_call(provider_state, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    (provider_state / "credentials.json").write_text('{"credentials": {}}')
    called = []
    result = synthesize.run("Does metformin reduce HbA1c?", RECORDS,
                            {"retrieval": {"synthesis": {"enabled": True}}},
                            client=lambda *a, **k: called.append(1))
    assert result["status"] == "fallback"
    assert result["reason"] == "no_provider_key"
    assert called == []


def test_disable_is_explicit():
    result = synthesize.run("q", RECORDS,
                            {"retrieval": {"synthesis": {"enabled": False}}})
    assert result["status"] == "skipped"
    assert result["reason"] == "disabled"


def test_the_report_publishes_the_answer_and_keeps_the_evidence(provider_state):
    claims = _claims()

    def fake(record, prompt, **kwargs):
        return {"text": json.dumps(_answer(claims)), "model": "fake",
                "usage": {"input_tokens": 10, "output_tokens": 20}}

    state = _state()
    state["synthesis"] = synthesize.run(
        state["question"], RECORDS,
        {"retrieval": {"synthesis": {"enabled": True}}}, client=fake)
    built = report.build_report(state)
    assert built["method"] == "synthesis"
    assert built["synthesis"]["paragraphs"] == 1
    assert "## Answer" in built["markdown"]
    assert "## What the sources say" in built["markdown"]
    assert "[1]" in built["markdown"]
    assert built["counts"]["synthesis_paragraphs"] == 1


def test_the_report_says_why_it_fell_back():
    state = _state()
    state["synthesis"] = {"status": "fallback", "reason": "no_provider_key"}
    built = report.build_report(state)
    assert built["method"] == "extractive"
    assert "no_provider_key" in built["method_note"]
    assert "## Answer" not in built["markdown"]


class _Response:
    def __init__(self, payload):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, _limit=-1):
        return json.dumps(self._payload).encode("utf-8")


class _FlakyOpener:
    def __init__(self):
        self.calls = 0

    def open(self, *_args, **_kwargs):
        self.calls += 1
        if self.calls == 1:
            raise http.client.RemoteDisconnected("remote end closed connection")
        return _Response({"choices": [{"message": {"content": "ok"}}],
                          "usage": {"prompt_tokens": 1, "completion_tokens": 1}})


def test_a_dropped_connection_is_retried_by_the_chat_client():
    opener = _FlakyOpener()
    record = {"api_protocol": "openai-chat",
              "base_url": "https://example.test/v1", "model": "m"}
    out = synthesize.chat.complete(record, "hello", api_key="k",
                                   opener=opener, sleep=lambda _s: None)
    assert out["text"] == "ok"
    assert out["attempts"] == 2
    assert opener.calls == 2


def _two_stage(answer, verdict):
    calls = []

    def fake(record, prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            return {"text": json.dumps(answer), "model": "fake",
                    "usage": {"input_tokens": 10, "output_tokens": 20}}
        return {"text": json.dumps(verdict), "model": "fake",
                "usage": {"input_tokens": 5, "output_tokens": 5}}

    return fake, calls


def test_a_paragraph_the_checker_rejects_is_dropped(provider_state):
    claims = _claims()
    fake, calls = _two_stage(
        _answer(claims),
        {"verdicts": [{"index": 0, "entailed": False,
                       "reason": "the claim states 1.2, the paragraph 2.1"}]})
    result = synthesize.run("Does metformin reduce HbA1c?", RECORDS,
                            {"retrieval": {"synthesis": {
                                "enabled": True,
                                "entailment": {"second_opinion": False}}}},
                            client=fake)
    assert result["status"] == "fallback"
    assert result["reason"] == "no_entailed_paragraph"
    assert result["entailment"]["status"] == "ok"
    assert result["entailment"]["not_entailed"] == 1
    assert result["validation"]["entailment"]["not_entailed"] == 1
    assert len(calls) == 2


def test_a_checker_outage_keeps_the_grounded_answer(provider_state):
    claims = _claims()
    calls = []

    def fake(record, prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            return {"text": json.dumps(_answer(claims)), "model": "fake"}
        raise synthesize.chat.ChatError("network", "connection reset")

    result = synthesize.run("Does metformin reduce HbA1c?", RECORDS,
                            {"retrieval": {"synthesis": {"enabled": True}}},
                            client=fake)
    assert result["status"] == "ok"
    assert result["entailment"]["status"] == "unavailable"
    assert result["entailment"]["reason"] == "model_network"
    assert result["validation"]["accepted"] == 1


def test_the_checker_can_be_disabled_without_losing_the_pass(provider_state):
    claims = _claims()
    calls = []

    def fake(record, prompt, **kwargs):
        calls.append(prompt)
        return {"text": json.dumps(_answer(claims)), "model": "fake"}

    result = synthesize.run(
        "Does metformin reduce HbA1c?", RECORDS,
        {"retrieval": {"synthesis": {"enabled": True,
                                     "entailment": {"enabled": False}}}},
        client=fake)
    assert result["status"] == "ok"
    assert result["entailment"]["status"] == "skipped"
    assert result["entailment"]["reason"] == "disabled"
    assert len(calls) == 1


def test_the_report_counts_the_entailment_drop(provider_state):
    claims = _claims()
    fake, _ = _two_stage(
        _answer(claims),
        {"verdicts": [{"index": 0, "entailed": True,
                        "support": claims[0]["text"][:200],
                        "reason": "ok"}]})
    state = _state()
    state["synthesis"] = synthesize.run(
        "Does metformin reduce HbA1c?", RECORDS,
        {"retrieval": {"synthesis": {"enabled": True}}}, client=fake)
    built = report.build_report(state)
    assert built["method"] == "synthesis"
    assert built["synthesis"]["entailment"]["entailed"] == 1
    assert built["counts"]["synthesis_entailment_dropped"] == 0
    assert "second model checked" in built["method_note"]


def test_the_cost_block_is_null_without_a_declared_rate(provider_state):
    claims = _claims()

    def fake(record, prompt, **kwargs):
        return {"text": json.dumps(_answer(claims)), "model": "fake",
                "usage": {"input_tokens": 10, "output_tokens": 20}}

    result = synthesize.run(
        "Does metformin reduce HbA1c?", RECORDS,
        {"retrieval": {"synthesis": {
            "enabled": True, "entailment": {"enabled": False}}}}, client=fake)
    assert result["cost"]["cost_usd"] is None
    assert result["cost"]["cost_state"] == "unaccounted"


def test_the_cost_block_prices_a_declared_rate(provider_state):
    claims = _claims()

    def fake(record, prompt, **kwargs):
        return {"text": json.dumps(_answer(claims)), "model": "fake",
                "usage": {"input_tokens": 1_000_000, "output_tokens": 500_000}}

    result = synthesize.run(
        "Does metformin reduce HbA1c?", RECORDS,
        {"retrieval": {"synthesis": {
            "enabled": True, "entailment": {"enabled": False},
            "pricing": {"cost_per_mtok_in": 0.1,
                        "cost_per_mtok_out": 0.4}}}}, client=fake)
    assert result["cost"]["cost_usd"] == 0.3
    assert result["cost"]["cost_state"] == "accounted"


# ── rich blocks: charts and diagrams obey the prose's grounding rule ──────

def _rich_payload(claims, block):
    return {"sections": [{
        "heading": "Glycaemic control",
        "paragraphs": [{
            "text": ("Metformin lowered HbA1c by 1.2 percentage points versus "
                     "placebo in adults with type 2 diabetes over six months."),
            "citations": [claims[0]["id"]]}],
        "blocks": [block],
    }], "uncertainties": []}


def test_a_grounded_chart_block_is_kept():
    claims = synthesize._claims([dict(row) for row in RECORDS])
    block = {"type": "chart",
             "spec": {"type": "bar", "labels": ["HbA1c"],
                      "series": [{"name": "points", "values": [1.2]}]},
             "citations": [claims[0]["id"]]}
    sections, stats = synthesize.validate(_rich_payload(claims, block), claims)
    kept = sections["sections"][0]["blocks"]
    assert kept[0]["type"] == "chart"
    assert kept[0]["citations"] == [claims[0]["id"]]
    assert stats["blocks_accepted"] == 1


def test_a_block_without_a_citation_is_dropped():
    claims = synthesize._claims([dict(row) for row in RECORDS])
    block = {"type": "mermaid", "text": "flowchart LR\nA-->B", "citations": []}
    sections, stats = synthesize.validate(_rich_payload(claims, block), claims)
    assert "blocks" not in sections["sections"][0]
    assert stats["reasons"].get("uncited_block") == 1


def test_a_block_number_absent_from_the_cited_claim_is_dropped():
    claims = synthesize._claims([dict(row) for row in RECORDS])
    block = {"type": "stats",
             "items": [{"label": "Effect", "value": "9.9 points"}],
             "citations": [claims[0]["id"]]}
    sections, stats = synthesize.validate(_rich_payload(claims, block), claims)
    assert "blocks" not in sections["sections"][0]
    assert stats["reasons"].get("unverified_block_number") == 1


def test_a_grounded_flowchart_is_kept():
    claims = synthesize._claims([dict(row) for row in RECORDS])
    block = {"type": "mermaid", "text": "flowchart LR\nA[Claim] --> B[Answer]",
             "citations": [claims[0]["id"]]}
    sections, _ = synthesize.validate(_rich_payload(claims, block), claims)
    assert sections["sections"][0]["blocks"][0]["type"] == "mermaid"


def test_the_export_round_trips_a_block_as_its_fence():
    synthesis = {"status": "ok", "sections": [{
        "heading": "Answer",
        "paragraphs": [{"text": "A grounded answer.", "source_numbers": [1]}],
        "blocks": [{"type": "chart", "spec": {"type": "bar"},
                    "citations": ["c1"]}],
    }], "uncertainties": []}
    markdown = "\n".join(report._synthesis_markdown(synthesis))
    assert "```chart" in markdown
    assert '"type": "bar"' in markdown or '"type":"bar"' in markdown
