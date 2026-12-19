"""A local NLI cross-encoder for the ambiguous span band (optional).

The default span rule is lexical. `span_relevance.mode: cross_encoder` sends
only the ambiguous rows through a small local NLI model instead of the chat
provider: it costs no network call per row and it can recognise a paraphrase.

The dependency is optional and is imported lazily. When `transformers` or the
model weights are absent, `decisions` returns `cross_encoder_unavailable:<Why>`
and the caller keeps the deterministic lexical refusal. Nothing in the standard
run imports this module.
"""
from __future__ import annotations

import os
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

MODEL = os.environ.get("PEERFORGE_CROSS_ENCODER",
                       "typeform/distilbert-base-uncased-mnli")
MAX_CHARS = 2000
_CACHE: Dict[str, Any] = {}


def _model():
    """The tokenizer and model, loaded once."""
    if "model" not in _CACHE:
        from transformers import (AutoModelForSequenceClassification,
                                  AutoTokenizer)
        tokenizer = AutoTokenizer.from_pretrained(MODEL)
        model = AutoModelForSequenceClassification.from_pretrained(MODEL)
        model.eval()
        _CACHE["tokenizer"] = tokenizer
        _CACHE["model"] = model
        _CACHE["entail"] = [
            index for index, label in model.config.id2label.items()
            if "ENTAIL" in str(label).upper()]
    return _CACHE["tokenizer"], _CACHE["model"], _CACHE["entail"]


def score_pair(paragraph: str, support: str) -> float:
    """Probability that the support entails the paragraph."""
    import torch

    tokenizer, model, entail = _model()
    inputs = tokenizer(str(paragraph)[:MAX_CHARS], str(support)[:MAX_CHARS],
                       return_tensors="pt", truncation=True)
    with torch.no_grad():
        logits = model(**inputs).logits[0]
    probabilities = torch.softmax(logits, dim=-1)
    if not entail:
        raise ValueError("the model has no entailment label")
    return float(sum(float(probabilities[index]) for index in entail))


def decisions(rows: Sequence[Tuple[int, Mapping[str, Any]]],
              min_score: float = 0.5) -> Tuple[Dict[int, bool], str]:
    """Index -> relevant for the band rows, or a named unavailability."""
    if not rows:
        return {}, "not_needed"
    try:
        result = {}
        for index, row in rows:
            result[index] = score_pair(str(row.get("text") or ""),
                                       str(row.get("support") or "")) >= min_score
        return result, "ok"
    except ImportError as exc:
        return {}, "cross_encoder_unavailable:import:%s" % type(exc).__name__
    except Exception as exc:  # noqa: BLE001 - a missing model must not fail a run
        return {}, "cross_encoder_unavailable:%s" % type(exc).__name__
