"""PART 391: the model-based entailment check and its measurement."""
from __future__ import annotations

import json

from adverge.inference import chat
from adverge.retrieval import entailment

CLAIMS = [
    {"id": "c1", "text": "Metformin reduced HbA1c by 1.2 percentage points."},
    {"id": "c2", "text": "No effect was observed on body weight."},
]
PAYLOAD = {"sections": [{"heading": "Answer", "paragraphs": [
    {"text": "Metformin reduced HbA1c by 1.2 percentage points.", "citations": ["c1"]},
    {"text": "Body weight fell significantly.", "citations": ["c2"]},
]}], "uncertainties": []}


def _record():
    return {"id": "deepseek", "api_protocol": "openai-chat",
            "base_url": "https://example.test/v1", "model": "m",
            "key_required": False}


def test_the_prompt_contains_only_the_cited_claims(monkeypatch):
    seen = {}

    def fake(record, prompt, **kwargs):
        seen["prompt"] = prompt
        return {"text": json.dumps({"verdicts": [
            {"index": 0, "entailed": True}, {"index": 1, "entailed": False}]})}

    block = entailment.check(
        PAYLOAD, CLAIMS,
        {"retrieval": {"synthesis": {"entailment": {
            "enabled": True, "second_opinion": False}}}},
        client=fake, record=_record(), model="m", api_key="")
    assert block["status"] == "ok"
    assert "Metformin reduced HbA1c" in seen["prompt"]
    assert "No effect was observed" in seen["prompt"]


def test_false_verdicts_drop_only_their_paragraph():
    def fake(record, prompt, **kwargs):
        return {"text": json.dumps({"verdicts": [
            {"index": 0, "entailed": True, "confidence": 0.9,
             "support": "Metformin reduced HbA1c by 1.2 percentage points.",
             "reason": "ok"},
            {"index": 1, "entailed": False, "reason": "wrong direction"}]})}

    block = entailment.check(
        PAYLOAD, CLAIMS,
        {"retrieval": {"synthesis": {"entailment": {
            "enabled": True, "second_opinion": False}}}},
        client=fake, record=_record(), model="m", api_key="")
    filtered = entailment.apply_verdicts(PAYLOAD, block)
    paragraphs = [para for section in filtered["sections"]
                  for para in section["paragraphs"]]
    assert len(paragraphs) == 1
    assert "Metformin" in paragraphs[0]["text"]
    assert block["not_entailed"] == 1
    assert block["entailed"] == 1


def test_an_unknown_verdict_keeps_the_paragraph():
    def fake(record, prompt, **kwargs):
        return {"text": json.dumps({"verdicts": [{"index": 0, "entailed": "maybe"}]})}

    block = entailment.check(
        PAYLOAD, CLAIMS, {"retrieval": {"synthesis": {"entailment": {"enabled": True}}}},
        client=fake, record=_record(), model="m", api_key="")
    filtered = entailment.apply_verdicts(PAYLOAD, block)
    assert block["unknown"] == 2
    assert filtered["sections"] == []
    assert len([p for s in filtered["evidence_sections"]
                for p in s["paragraphs"]]) == 2


def test_a_checker_outage_is_unavailable_and_keeps_everything():
    def fake(record, prompt, **kwargs):
        raise chat.ChatError("network", "reset")

    block = entailment.check(
        PAYLOAD, CLAIMS, {"retrieval": {"synthesis": {"entailment": {"enabled": True}}}},
        client=fake, record=_record(), model="m", api_key="")
    assert block["status"] == "unavailable"
    assert block["reason"] == "model_network"
    filtered = entailment.apply_verdicts(PAYLOAD, block)
    assert len([p for s in filtered["sections"] for p in s["paragraphs"]]) == 2
    assert len([p for s in filtered["evidence_sections"]
                for p in s["paragraphs"]]) == 2


def test_the_check_can_be_disabled():
    called = []
    block = entailment.check(
        PAYLOAD, CLAIMS,
        {"retrieval": {"synthesis": {"entailment": {"enabled": False}}}},
        client=lambda *a, **k: called.append(1), record=_record())
    assert block["status"] == "skipped"
    assert block["reason"] == "disabled"
    assert called == []


def test_the_measurement_metrics_are_the_positive_class():
    from scripts.eval_synthesis_entailment import metrics

    out = metrics([(True, True), (True, False), (False, True), (False, False),
                   (True, None)])
    assert out == {"tp": 1, "fp": 1, "tn": 1, "fn": 1, "unknown": 1,
                   "precision": 0.5, "recall": 0.5, "f1": 0.5,
                   "accuracy": 0.5, "evaluated": 4, "verdict_rate": 0.8,
                   "published": 2, "published_fraction": 0.4,
                   "withheld": 1}


def test_a_low_confidence_verdict_is_an_abstention_and_keeps_the_paragraph():
    def fake(record, prompt, **kwargs):
        return {"text": json.dumps({"verdicts": [
            {"index": 0, "entailed": False, "confidence": 0.2, "reason": "unsure"},
            {"index": 1, "entailed": True, "confidence": 0.9,
             "support": "No effect was observed on body weight.", "reason": "ok"}]})}

    block = entailment.check(
        PAYLOAD, CLAIMS,
        {"retrieval": {"synthesis": {"entailment": {
            "enabled": True, "abstain_below": 0.5}}}},
        client=fake, record=_record(), model="m", api_key="")
    filtered = entailment.apply_verdicts(PAYLOAD, block)
    assert block["abstained"] == 1
    assert block["not_entailed"] == 0
    assert block["entailed"] == 1
    assert len([p for s in filtered["sections"] for p in s["paragraphs"]]) == 1
    assert len([p for s in filtered["evidence_sections"]
                for p in s["paragraphs"]]) == 2
    abstained = [v for v in block["verdicts"] if v.get("abstained")]
    assert abstained and abstained[0]["entailed"] is None


def test_a_percent_confidence_is_normalised_and_a_missing_one_is_kept():
    def fake(record, prompt, **kwargs):
        return {"text": json.dumps({"verdicts": [
            {"index": 0, "entailed": False, "confidence": 85},
            {"index": 1, "entailed": True,
             "support": "No effect was observed on body weight.",
             "reason": "no confidence"}]})}

    block = entailment.check(
        PAYLOAD, CLAIMS,
        {"retrieval": {"synthesis": {"entailment": {
            "enabled": True, "abstain_below": 0.5}}}},
        client=fake, record=_record(), model="m", api_key="")
    assert block["abstained"] == 0
    assert block["not_entailed"] == 1
    assert block["entailed"] == 1
    assert block["verdicts"][0]["confidence"] == 0.85


def test_the_fixture_has_a_calibration_and_an_external_holdout_split():
    from collections import Counter

    from scripts.eval_synthesis_entailment import load_examples

    rows = load_examples()
    assert len(rows) == 68
    split = Counter(row["split"] for row in rows)
    assert split == {"calibration": 20, "holdout": 48}
    for row in rows:
        assert isinstance(row["label"], bool)
        assert row["claims"]
    for row in rows:
        if row["split"] == "holdout":
            assert str(row["provenance"]).startswith("pmid:"), row["id"]
    holdout = [row for row in rows if row["split"] == "holdout"]
    assert sum(row["label"] for row in holdout) == 12
    assert len(holdout) - sum(row["label"] for row in holdout) == 36


def test_the_eval_harness_scores_a_perfect_checker_and_sweeps_a_band():
    from scripts.eval_synthesis_entailment import (
        SWEEP, evaluate_examples, evaluate_probes, load_examples)

    examples = load_examples()
    assert len(examples) == 68
    result = evaluate_examples(examples, lambda row: bool(row["label"]))
    assert result["precision"] == 1.0
    assert result["recall"] == 1.0
    assert result["accuracy"] == 1.0
    assert result["unknown"] == 0
    probes = evaluate_probes(
        examples,
        lambda row: {"prediction": bool(row["label"]), "confidence": 0.9,
                     "status": "ok"})
    assert set(probes["sweep"]) == {"%.2f" % value for value in SWEEP}
    assert all(row["f1"] == 1.0 for row in probes["sweep"].values())


def test_entailed_without_a_support_span_abstains_even_at_full_confidence():
    def fake(record, prompt, **kwargs):
        return {"text": json.dumps({"verdicts": [
            {"index": 0, "entailed": True, "confidence": 1.0},
            {"index": 1, "entailed": True, "confidence": 1.0,
             "support": "this span is not in either claim"}]})}

    block = entailment.check(
        PAYLOAD, CLAIMS,
        {"retrieval": {"synthesis": {"entailment": {"enabled": True}}}},
        client=fake, record=_record(), model="m", api_key="")
    assert block["abstained"] == 2
    assert block["no_support_span"] == 2
    assert block["entailed"] == 0
    filtered = entailment.apply_verdicts(PAYLOAD, block)
    assert filtered["sections"] == []
    assert len([p for s in filtered["evidence_sections"]
                for p in s["paragraphs"]]) == 2


def test_an_entailed_verdict_with_an_invented_number_is_not_entailed():
    payload = {"sections": [{"heading": "Answer", "paragraphs": [
        {"text": "Metformin reduced HbA1c by 9.9 percentage points.",
         "citations": ["c1"]}]}], "uncertainties": []}

    def fake(record, prompt, **kwargs):
        return {"text": json.dumps({"verdicts": [
            {"index": 0, "entailed": True, "confidence": 1.0,
             "support": "Metformin reduced HbA1c by 1.2 percentage points."}]})}

    block = entailment.check(
        payload, CLAIMS,
        {"retrieval": {"synthesis": {"entailment": {
            "enabled": True, "second_opinion": False}}}},
        client=fake, record=_record(), model="m", api_key="")
    assert block["not_entailed"] == 1
    assert block["unverified_number"] == 1
    filtered = entailment.apply_verdicts(payload, block)
    assert filtered["sections"] == []


def test_the_support_requirement_can_be_disabled_by_the_operator():
    def fake(record, prompt, **kwargs):
        return {"text": json.dumps({"verdicts": [
            {"index": 0, "entailed": True, "confidence": 1.0}]})}

    block = entailment.check(
        PAYLOAD, CLAIMS,
        {"retrieval": {"synthesis": {"entailment": {
            "enabled": True, "require_support": False}}}},
        client=fake, record=_record(), model="m", api_key="")
    assert block["entailed"] == 1
    assert block["abstained"] == 0


def test_the_external_multinli_fixture_is_human_gold_and_stratified():
    from scripts import eval_synthesis_entailment as ev

    rows = ev.load_examples(ev.EXTERNAL, split="external")
    assert len(rows) == 300
    assert sum(row["label"] for row in rows) == 100
    assert len(rows) - sum(row["label"] for row in rows) == 200
    assert all(str(row["provenance"]).startswith("multinli:") for row in rows)
    assert {row["note"] for row in rows} == {
        "multinli majority label: entailment",
        "multinli majority label: neutral",
        "multinli majority label: contradiction"}
    result = ev.evaluate_examples(rows, lambda row: bool(row["label"]))
    assert result["precision"] == 1.0
    assert result["recall"] == 1.0
    assert set(result["bootstrap"]) == {"accuracy", "precision", "recall"}
    low, high = result["bootstrap"]["accuracy"]
    assert 0.0 <= low <= high <= 1.0


def test_batched_evaluation_maps_each_verdict_back_to_its_row():
    from scripts import eval_synthesis_entailment as ev

    rows = ev.load_examples(ev.EXTERNAL, limit=6)

    def fake(record, prompt, **kwargs):
        count = prompt.count("Paragraph ")
        return {"text": json.dumps({"verdicts": [
            {"index": index, "entailed": False, "confidence": 0.9,
             "reason": "batched"} for index in range(count)]})}

    result = ev.evaluate_batched(rows, batch_size=3, client=fake,
                                 record=_record(), model="m", api_key="")
    assert len(result["rows"]) == 6
    assert all(row["prediction"] is False for row in result["rows"])
    assert result["evaluated"] == 6
    assert set(result["signals"]) == {"abstained", "no_support_span",
                                     "unverified_number", "support_irrelevant",
                                     "lenient_kept", "span_model_kept",
                                     "span_model_status"}


def test_a_lenient_second_opinion_keeps_a_strict_negative():
    def fake(record, prompt, **kwargs):
        if "lenient" in str(kwargs.get("system", "")).lower():
            return {"text": json.dumps({"verdicts": [
                {"index": 0, "supported": True}]})}
        return {"text": json.dumps({"verdicts": [
            {"index": 0, "entailed": False, "confidence": 0.99,
             "reason": "strict negative"}]})}

    block = entailment.check(
        PAYLOAD, CLAIMS,
        {"retrieval": {"synthesis": {"entailment": {"enabled": True}}}},
        client=fake, record=_record(), model="m", api_key="")
    assert block["not_entailed"] == 0
    assert block["lenient_kept"] == 1
    assert block["abstained"] >= 1
    filtered = entailment.apply_verdicts(PAYLOAD, block)
    assert filtered["sections"] == []
    assert len([p for s in filtered["evidence_sections"]
                for p in s["paragraphs"]]) == 2


def test_a_lenient_agreement_still_drops_the_paragraph():
    def fake(record, prompt, **kwargs):
        if "lenient" in str(kwargs.get("system", "")).lower():
            return {"text": json.dumps({"verdicts": [
                {"index": 0, "supported": False}]})}
        return {"text": json.dumps({"verdicts": [
            {"index": 0, "entailed": False, "confidence": 0.99,
             "reason": "strict negative"}]})}

    block = entailment.check(
        PAYLOAD, CLAIMS,
        {"retrieval": {"synthesis": {"entailment": {"enabled": True}}}},
        client=fake, record=_record(), model="m", api_key="")
    assert block["not_entailed"] == 1
    assert block["lenient_kept"] == 0


def test_a_copied_but_irrelevant_support_span_abstains():
    claim = ("Metformin reduced HbA1c by 1.2 points. "
             "The trial enrolled 500 adults in Boston.")
    payload = {"sections": [{"heading": "Answer", "paragraphs": [
        {"text": "Metformin reduced HbA1c by 1.2 points.",
         "citations": ["c1"]}]}], "uncertainties": []}

    def fake(record, prompt, **kwargs):
        return {"text": json.dumps({"verdicts": [
            {"index": 0, "entailed": True, "confidence": 1.0,
             "support": "The trial enrolled 500 adults in Boston."}]})}

    block = entailment.check(
        payload, [{"id": "c1", "text": claim}],
        {"retrieval": {"synthesis": {"entailment": {
            "enabled": True, "second_opinion": False}}}},
        client=fake, record=_record(), model="m", api_key="")
    assert block["support_irrelevant"] == 1
    assert block["abstained"] == 1
    assert block["entailed"] == 0


# --- PART 397: the ambiguous span-relevance band ---------------------------

SPAN_CLAIM = ("Metformin reduced HbA1c by 1.2 percentage points in adults "
              "with type 2 diabetes.")
SPAN_PARAGRAPH = ("Metformin produced a meaningful drop in glycated "
                  "haemoglobin among participants.")
SPAN_PAYLOAD = {"sections": [{"heading": "Answer", "paragraphs": [
    {"text": SPAN_PARAGRAPH, "citations": ["c1"]}]}], "uncertainties": []}


def _span_block(**overrides):
    block = {"enabled": True, "second_opinion": False,
             "span_relevance": {"mode": "hybrid", "lexical_floor": 0.1}}
    block.update(overrides)
    return {"retrieval": {"synthesis": {"entailment": block}}}


def _entailed_answer(**kwargs):
    return {"text": json.dumps({"verdicts": [{
        "index": 0, "entailed": True, "confidence": 0.95,
        "support": SPAN_CLAIM, "reason": "states the same result"}]})}


def test_the_ambiguous_band_has_the_overlap_the_test_assumes():
    overlap = entailment._span_overlap(SPAN_PARAGRAPH, SPAN_CLAIM)
    assert 0.10 <= overlap < entailment.SPAN_OVERLAP_MIN, overlap


def test_a_relevant_span_is_kept_after_the_model_judges_it():
    calls = []

    def fake(record, prompt, **kwargs):
        calls.append(prompt)
        if "Support span:" in prompt:
            return {"text": json.dumps({"verdicts": [
                {"index": 0, "relevant": True, "reason": "paraphrase"}]})}
        return _entailed_answer()

    block = entailment.check(
        SPAN_PAYLOAD, [{"id": "c1", "text": SPAN_CLAIM}], _span_block(),
        client=fake, record=_record(), model="m", api_key="")
    assert block["status"] == "ok"
    assert block["entailed"] == 1
    assert block["span_model_kept"] == 1
    assert block["span_model_checked"] == 1
    assert block["span_model_status"] == "ok"
    assert len(calls) == 2


def test_an_irrelevant_span_is_still_withheld():
    def fake(record, prompt, **kwargs):
        if "Support span:" in prompt:
            return {"text": json.dumps({"verdicts": [
                {"index": 0, "relevant": False, "reason": "different claim"}]})}
        return _entailed_answer()

    block = entailment.check(
        SPAN_PAYLOAD, [{"id": "c1", "text": SPAN_CLAIM}], _span_block(),
        client=fake, record=_record(), model="m", api_key="")
    assert block["entailed"] == 0
    assert block["abstained"] == 1
    assert block["support_irrelevant"] == 1
    assert block["span_model_rejected"] == 1


def test_a_span_judge_outage_keeps_the_lexical_refusal():
    def fake(record, prompt, **kwargs):
        if "Support span:" in prompt:
            raise RuntimeError("judge down")
        return _entailed_answer()

    block = entailment.check(
        SPAN_PAYLOAD, [{"id": "c1", "text": SPAN_CLAIM}], _span_block(),
        client=fake, record=_record(), model="m", api_key="")
    assert block["entailed"] == 0
    assert block["support_irrelevant"] == 1
    assert block["span_model_status"] == "model_error:RuntimeError"


def test_lexical_mode_does_not_call_the_model_twice():
    calls = []

    def fake(record, prompt, **kwargs):
        calls.append(prompt)
        return _entailed_answer()

    block = entailment.check(
        SPAN_PAYLOAD, [{"id": "c1", "text": SPAN_CLAIM}],
        _span_block(span_relevance={"mode": "lexical"}),
        client=fake, record=_record(), model="m", api_key="")
    assert len(calls) == 1
    assert block["abstained"] == 1
    assert block["span_model_checked"] == 0


def test_an_unknown_span_mode_falls_back_to_lexical_and_says_so():
    block = entailment.check(
        SPAN_PAYLOAD, [{"id": "c1", "text": SPAN_CLAIM}],
        _span_block(span_relevance={"mode": "semantic-ish"}),
        client=lambda *a, **k: _entailed_answer(), record=_record(),
        model="m", api_key="")
    assert block["span_relevance_mode"] == "lexical"
    assert block["span_model_status"] == "invalid_mode:semantic-ish"


def test_the_cross_encoder_mode_uses_the_local_scores(monkeypatch):
    from adverge.retrieval import cross_encoder

    monkeypatch.setattr(cross_encoder, "score_pair",
                        lambda paragraph, support: 0.9)
    block = entailment.check(
        SPAN_PAYLOAD, [{"id": "c1", "text": SPAN_CLAIM}],
        _span_block(span_relevance={"mode": "cross_encoder"}),
        client=lambda *a, **k: _entailed_answer(), record=_record(),
        model="m", api_key="")
    assert block["span_relevance_mode"] == "cross_encoder"
    assert block["span_model_status"] == "ok"
    assert block["span_model_kept"] == 1
    assert block["entailed"] == 1


def test_a_missing_cross_encoder_keeps_the_lexical_refusal(monkeypatch):
    from adverge.retrieval import cross_encoder

    def missing(rows, min_score=0.5):
        return {}, "cross_encoder_unavailable:ImportError"

    monkeypatch.setattr(cross_encoder, "decisions", missing)
    block = entailment.check(
        SPAN_PAYLOAD, [{"id": "c1", "text": SPAN_CLAIM}],
        _span_block(span_relevance={"mode": "cross_encoder"}),
        client=lambda *a, **k: _entailed_answer(), record=_record(),
        model="m", api_key="")
    assert block["entailed"] == 0
    assert block["support_irrelevant"] == 1
    assert block["span_model_status"].startswith("cross_encoder_unavailable")
