"""GAP-MEM-02 — the deterministic passage scorer.

The safety property is the first one tested: with no configuration the scorer is
off, `apply()` returns the caller's records in their original order and the loop
stores no session key. The opt-in path is then measured on real records, bounded
options and a real loop, and the fail-closed path is measured by making the
scorer raise.

`consume_evidence` is exercised directly from a session file, so the context
ordering is read from the artifact a mode runner would receive.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(2)
sys.path.insert(0, str(ROOT))

from adverge.retrieval import passage_scorer  # noqa: E402


def _record(record_id: str, text: str, evidence_level: int = 0) -> dict:
    return {"id": record_id, "title": "T " + record_id, "verdict": "ok",
            "url": "https://example.org/" + record_id,
            "evidence_level": evidence_level, "retrieved_by": "pubmed",
            "text": text}


SEMAGLUTIDE = _record(
    "doi:10.1/sema",
    "Semaglutide reduced major adverse cardiovascular events by 26% in "
    "adults with obesity. The trial enrolled 17604 participants.")
UNRELATED = _record(
    "doi:10.1/other",
    "A soil microbiology survey described nitrogen fixation in legumes. "
    "The field site was sampled over two seasons.")


# ── default off is the identity ─────────────────────────────────────────────


def test_the_scorer_is_disabled_by_default():
    assert passage_scorer.enabled({}) is False
    assert passage_scorer.enabled({"retrieval": {}}) is False
    assert passage_scorer.enabled({"retrieval": {"passage_scorer": {}}}) is False
    assert passage_scorer.enabled(
        {"retrieval": {"passage_scorer": {"enabled": False}}}) is False
    assert passage_scorer.enabled(
        {"retrieval": {"passage_scorer": {"enabled": True}}}) is True


def test_a_disabled_apply_returns_the_records_in_their_original_order():
    records = [UNRELATED, SEMAGLUTIDE]
    ordered, report = passage_scorer.apply("semaglutide events", records)
    assert ordered == records
    assert [id(row) for row in ordered] == [id(row) for row in records]
    assert report["enabled"] is False
    assert report["scores"] == []


def test_a_disabled_score_returns_no_scores_and_no_terms():
    result = passage_scorer.score("anything", [SEMAGLUTIDE])
    assert result == {"enabled": False, "scores": [], "reason": "",
                      "records_scored": 0, "terms": []}


# ── the opt-in path ─────────────────────────────────────────────────────────


def test_an_enabled_scorer_finds_the_question_relevant_passage():
    config = {"retrieval": {"passage_scorer": {"enabled": True}}}
    ordered, report = passage_scorer.apply("semaglutide cardiovascular",
                                           [UNRELATED, SEMAGLUTIDE], config)
    assert report["enabled"] is True
    assert report["scores"][0]["source_id"] == "doi:10.1/sema"
    assert report["scores"][0]["score"] > 0
    assert "semaglutide" in report["scores"][0]["passage"].lower()
    assert ordered[0] is SEMAGLUTIDE
    assert report["terms"] == ["semaglutide", "cardiovascular"]


def test_the_scores_are_bounded_in_records_passages_and_characters():
    records = [_record("doi:10.1/r%d" % index,
                       ("Semaglutide reduced events in cohort %d. " % index
                        + "The trial reported a significant result. ") * 50)
               for index in range(100)]
    config = {"retrieval": {"passage_scorer": {"enabled": True,
                                               "max_passages": 5}}}
    result = passage_scorer.score("semaglutide events", records, config)
    assert len(result["scores"]) <= 5
    assert len(result["scores"]) <= passage_scorer.MAX_STORED_PASSAGES
    for row in result["scores"]:
        assert len(row["passage"]) <= passage_scorer.MAX_PASSAGE_CHARS
        assert 0 <= row["span"][0] <= row["span"][1]


@pytest.mark.parametrize("value,expected", [
    (0, 1), (1, 1), (999, passage_scorer.MAX_STORED_PASSAGES),
    ("nonsense", passage_scorer.DEFAULT_MAX_PASSAGES), (None, passage_scorer.DEFAULT_MAX_PASSAGES),
])
def test_malformed_options_fall_back_to_a_bounded_value(value, expected):
    config = {"retrieval": {"passage_scorer": {"enabled": True,
                                               "max_passages": value}}}
    assert passage_scorer.options(config)["max_passages"] == expected


def test_apply_orders_only_the_scored_records_first():
    third = _record("doi:10.1/third", "Another unrelated archaeology note "
                                     "about pottery and settlement layers.")
    config = {"retrieval": {"passage_scorer": {"enabled": True}}}
    ordered, report = passage_scorer.apply(
        "semaglutide cardiovascular", [UNRELATED, SEMAGLUTIDE, third], config)
    assert [row["source_id"] for row in report["scores"]] == ["doi:10.1/sema"]
    assert ordered[0] is SEMAGLUTIDE
    # The unscored records keep their relative order after the scored one.
    assert [row["id"] for row in ordered[1:]] == ["doi:10.1/other",
                                                  "doi:10.1/third"]


def test_the_passage_scorer_never_raises(monkeypatch):
    def broken(*_args, **_kwargs):
        raise RuntimeError("scorer defect")

    monkeypatch.setattr(passage_scorer, "_score", broken)
    records = [UNRELATED, SEMAGLUTIDE]
    config = {"retrieval": {"passage_scorer": {"enabled": True}}}
    ordered, report = passage_scorer.apply("semaglutide", records, config)
    assert ordered == records
    assert report["enabled"] is True
    assert report["scores"] == []
    assert report["reason"] == "scorer_error:RuntimeError"


# ── the loop and the context assembly ──────────────────────────────────────


class _FakeAdapter:
    def __init__(self, name):
        self.name = name
        self.rps = 1000.0

    def search(self, query):
        del query
        from adverge.retrieval.contract import SourceRecord
        return [SourceRecord(
            id="doi:10.1/%s" % self.name, title="T " + self.name,
            url="https://example.org/" + self.name, retrieved_by=self.name,
            verdict="ok", text=("Semaglutide reduced the outcome by 20%% in "
                                "adults. The trial included 100 adults."))]


class _FakeRegistry:
    def __init__(self, active):
        self._active = list(active)
        self.weights = {}
        self._adapters = {name: _FakeAdapter(name) for name in active}

    def active(self):
        return list(self._active)

    def disabled(self):
        return []

    def get(self, adapter_id):
        return self._adapters.get(adapter_id)

    def max_results_for(self, adapter_id):
        return 5

    def price_for(self, adapter_id):
        return 0.0

    def priced(self):
        return True

    def bucket(self, adapter_id):
        class _B:
            def acquire(self):
                return None
        return _B()


def _run_loop(tmp_path, config):
    from adverge.retrieval import loop
    from adverge.retrieval.session import ResearchSession

    session = ResearchSession("t-passage", tmp_path / "t-passage", 50, 10, 1.0)
    # The question is biomedical and the fake registry's only adapter is PubMed;
    # a real medical run records that selection. Without it the dispatcher
    # correctly withholds the medical family and the loop has no path.
    session.state["source_types"] = ["biomedical"]
    base = {"retrieval": {"budget": {"round_wall_clock_seconds": 5,
                                     "session_cap_seconds": 10},
                          "fanout": 1, "fetch_concurrency": 1},
            "magero": {"enabled": False}}
    base["retrieval"].update(config.get("retrieval", {}))
    try:
        summary = loop.run(session, base, "Does semaglutide reduce events?",
                           "general", registry=_FakeRegistry(["pubmed"]))
        state = dict(session.state)
    finally:
        session.close()
    return summary, state


def test_the_loop_stores_nothing_when_the_scorer_is_off(tmp_path):
    summary, state = _run_loop(tmp_path, {})
    assert summary["phase"] == "completed"
    assert "passage_scoring" not in state


def test_the_loop_stores_bounded_scores_when_the_scorer_is_on(tmp_path):
    summary, state = _run_loop(
        tmp_path, {"retrieval": {"passage_scorer": {"enabled": True}}})
    assert summary["phase"] == "completed"
    scoring = state["passage_scoring"]
    assert scoring["enabled"] is True
    assert scoring["scores"]
    assert scoring["scores"][0]["source_id"].startswith("doi:")
    assert scoring["terms"]


def _consume(tmp_path, monkeypatch, session_state):
    from adverge.retrieval import consume

    monkeypatch.chdir(tmp_path)
    task_dir = tmp_path / "tasks" / "t-consume"
    task_dir.mkdir(parents=True)
    (task_dir / "research_session.json").write_text(
        json.dumps(session_state), encoding="utf-8")
    return consume.consume_evidence("t-consume", limit=8)


def _session_with(records, passage_scoring=None):
    state = {"task_id": "t-consume", "records": records}
    if passage_scoring is not None:
        state["passage_scoring"] = passage_scoring
    return state


def test_consume_keeps_the_pre_wave_order_without_a_scoring_key(tmp_path,
                                                                monkeypatch):
    records = [SEMAGLUTIDE, dict(UNRELATED, evidence_level=1)]
    blocks = _consume(tmp_path, monkeypatch, _session_with(records))
    # Evidence level 1 leads in the pre-wave ordering; no block carries a score.
    assert [block["id"] for block in blocks] == ["doi:10.1/other",
                                                 "doi:10.1/sema"]
    assert all("passage_score" not in block for block in blocks)


def test_consume_preserves_the_loops_relevance_rank(tmp_path, monkeypatch):
    records = [
        _record("arxiv:0901.0512v4", "An unrelated physics detector paper."),
        _record("web:ukri", "The UKRI minimum doctoral stipend is GBP 21,805."),
    ]
    state = _session_with(records)
    state["ranked_ids"] = ["web:ukri", "arxiv:0901.0512v4"]
    blocks = _consume(tmp_path, monkeypatch, state)
    assert [block["id"] for block in blocks] == ["web:ukri", "arxiv:0901.0512v4"]


def test_consume_uses_the_scores_when_the_loop_stored_them(tmp_path, monkeypatch):
    records = [SEMAGLUTIDE, dict(UNRELATED, evidence_level=1)]
    scoring = {"enabled": True,
               "terms": ["semaglutide", "events"],
               "scores": [{"source_id": "doi:10.1/sema", "score": 12.0,
                           "passage": "Semaglutide reduced events.",
                           "span": [0, 30]}]}
    blocks = _consume(tmp_path, monkeypatch,
                      _session_with(records, scoring))
    assert [block["id"] for block in blocks] == ["doi:10.1/sema",
                                                 "doi:10.1/other"]
    assert blocks[0]["passage_score"] == 12.0
    assert blocks[0]["passage"].startswith("Semaglutide")
