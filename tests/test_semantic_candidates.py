"""Row 15: embedding candidates are advisory, cross-host and typed when absent."""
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

from adverge.references import semantic  # noqa: E402


def _fake(text, **_kw):
    if "alpha" in text:
        return {"ok": True, "vector": [1.0, 0.0], "model": "fake"}
    if "beta" in text:
        return {"ok": True, "vector": [0.98, 0.2], "model": "fake"}
    return {"ok": True, "vector": [0.0, 1.0], "model": "fake"}


def test_cross_host_embeddings_become_advisory_candidates():
    result = semantic.candidates([
        {"id": "a", "site": "https://one.example", "text": "alpha"},
        {"id": "b", "site": "https://two.example", "text": "beta"},
    ], embed=_fake, threshold=0.9)
    assert result["ok"] is True
    assert result["candidates"][0]["kind"] == "cross_host_semantic_candidate"
    assert result["candidates"][0]["advisory"] is True
    assert result["authorized_action"] is False


def test_same_host_and_low_similarity_are_not_candidates():
    same = semantic.candidates([
        {"id": "a", "site": "https://one.example", "text": "alpha"},
        {"id": "b", "site": "https://one.example", "text": "beta"},
    ], embed=_fake, threshold=0.9)
    assert same["candidates"] == []
    low = semantic.candidates([
        {"id": "a", "site": "https://one.example", "text": "alpha"},
        {"id": "b", "site": "https://two.example", "text": "gamma"},
    ], embed=_fake, threshold=0.9)
    assert low["candidates"] == []


def test_a_missing_model_is_typed_unavailable():
    def missing(_text, **_kw):
        return {"ok": False, "unavailable": True, "reason": "embedding_unavailable"}
    result = semantic.candidates([
        {"id": "a", "site": "https://one.example", "text": "alpha"},
        {"id": "b", "site": "https://two.example", "text": "beta"},
    ], embed=missing)
    assert result["unavailable"] is True
    assert result["candidates"] == []


def test_the_live_embedding_model_returns_a_vector_or_is_unavailable():
    result = semantic.embed_text("a red circle on a white background")
    if not result.get("ok"):
        assert result.get("unavailable") is True
        return
    assert len(result["vector"]) > 0
