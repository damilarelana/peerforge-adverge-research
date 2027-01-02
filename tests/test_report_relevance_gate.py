"""The question-relevance gate on extracted claims.

`_score_sentence` scores how result-flavoured a sentence is, never whether it
answers the question. Before the gate, a run about a damped travelling wave
quoted a collared-flycatcher migration study because that sentence happened to
read like a result. These tests pin the gate, its stem agreement, and the
fallback that keeps a lexical rule from emptying a run that has material.
"""
from __future__ import annotations

from adverge.retrieval import report

WAVE = (
    "Measurements showed that a damped travelling wave loses amplitude over "
    "distance, and the absorption coefficient was 0.42 per metre in the sample."
)
BIRD = (
    "In both seasons, collared flycatchers evidently exhibited sprint migration "
    "by increasing their overall speed over the last leg of migration after the "
    "Sahara crossing."
)


def _record(ident: str, title: str, text: str) -> dict:
    return {"id": ident, "title": title, "verdict": "ok", "url": "https://example.test/" + ident,
            "text": text, "sections": {"abstract": text}}


def test_ranking_prefers_a_question_match_over_authority_and_citations() -> None:
    from adverge.retrieval.contract import SourceRecord
    from adverge.retrieval.loop import rank

    off_topic = SourceRecord(
        id="doi:10.1000/off", title="Financial markets and investment advice",
        text="An unrelated study of annuity framing and portfolio choice.",
        retrieved_by="openalex", authority=4, references=["doi:x"] * 40)
    relevant = SourceRecord(
        id="doi:10.1000/relevant",
        title="Spaced repetition improves long-term retention over massed practice",
        text="Spaced repetition improved retention in a randomized trial.",
        retrieved_by="openalex", authority=3, references=[])
    ordered = rank([off_topic, relevant],
                   {"relevance": 0.35, "evidence_level": 0.25,
                    "recency": 0.15, "authority": 0.15, "citations": 0.10},
                   {"openalex": 1.0},
                   question=("Does spaced repetition improve long-term retention "
                             "compared with massed practice?"))
    assert ordered[0].id == relevant.id
    # Without a question the historical neutral-rerank behaviour is unchanged.
    plain = rank([off_topic, relevant],
                 {"relevance": 0.35, "evidence_level": 0.25,
                  "recency": 0.15, "authority": 0.15, "citations": 0.10},
                 {"openalex": 1.0})
    assert plain[0].id == off_topic.id


def test_question_function_words_do_not_admit_an_off_topic_source() -> None:
    records = [
        _record("wave", "Attenuation of damped waves", WAVE),
        _record("bird", "Sprint migration in collared flycatchers", BIRD),
    ]
    diag: dict = {}
    findings, _ = report.select_claims(
        records, "Does a damped wave lose amplitude compared with a bird?", diag)
    assert {f["source_id"] for f in findings} == {"wave"}
    assert diag["relevance_gate"] == "lexical"


def test_an_off_topic_source_is_dropped() -> None:
    records = [
        _record("wave", "Attenuation of damped waves", WAVE),
        _record("bird", "Sprint migration in collared flycatchers", BIRD),
    ]
    diag: dict = {}
    findings, sources = report.select_claims(
        records, "Explain why a damped travelling wave loses amplitude over distance.", diag)
    ids = {f["source_id"] for f in findings}
    assert ids == {"wave"}
    assert [s["id"] for s in sources] == ["wave"]
    assert diag == {"relevance_gate": "lexical", "off_topic_dropped": 1}


def test_stem_agreement_admits_a_rephrased_sentence() -> None:
    rephrased = (
        "The damping of a travelling wave is the mechanism by which energy is "
        "removed from the oscillating medium as it propagates."
    )
    records = [_record("wave", "Wave propagation", rephrased)]
    diag: dict = {}
    findings, _ = report.select_claims(
        records, "Explain why a damped travelling wave loses amplitude.", diag)
    assert len(findings) == 1
    assert diag["off_topic_dropped"] == 0


def test_no_question_keeps_the_previous_behaviour() -> None:
    records = [
        _record("wave", "Attenuation of damped waves", WAVE),
        _record("bird", "Sprint migration in collared flycatchers", BIRD),
    ]
    diag: dict = {}
    findings, _ = report.select_claims(records, "", diag)
    assert {f["source_id"] for f in findings} == {"wave", "bird"}
    assert diag == {"relevance_gate": "off", "off_topic_dropped": 0}


def test_the_gate_never_publishes_off_topic_material_as_evidence() -> None:
    # A question whose vocabulary shares nothing with the retrieved material
    # returns no claims. Publishing the closest sentences is the aggregation
    # defect; the report says no on-topic evidence survived instead.
    records = [_record("wave", "Attenuation of damped waves", WAVE)]
    diag: dict = {}
    findings, _ = report.select_claims(
        records, "Quelle est la capitale de la France moderne ?", diag)
    assert findings == []
    assert diag == {"relevance_gate": "no_on_topic_evidence",
                    "off_topic_dropped": 1}


def test_a_single_shared_adjective_does_not_admit_an_off_topic_paper() -> None:
    # The reported defect: "Cosmic Garou versus Kaido" matched a cosmic-ray
    # paper through "cosmic" and a MATLAB paper through an author surname.
    anime = _record(
        "fandom", "Garou vs Kaido | Fandom",
        "Garou from One-Punch Man fights Kaido from One Piece in this anime "
        "matchup comparison.")
    cosmic = _record(
        "arxiv", "Theoretical views on cosmic rays",
        "Theoretical views on particle acceleration in astrophysical sources "
        "and propagation of cosmic rays depend on the quality of the data.")
    matlab = _record(
        "matlab", "Calibrated projection confidence intervals",
        "We present the calibrated-projection MATLAB package proposed by "
        "Kaido, Molinari and Stoye (2017) for nonlinear optimization.")
    diag: dict = {}
    findings, sources = report.select_claims(
        [cosmic, matlab, anime], "Cosmic Garou versus Kaido", diag)
    assert {row["source_id"] for row in findings} == {"fandom"}
    assert [row["id"] for row in sources] == ["fandom"]
    assert diag["relevance_gate"] == "lexical"
    assert diag["off_topic_dropped"] == 2


def test_a_report_with_no_on_topic_claims_says_so() -> None:
    state = {"question": "Cosmic Garou versus Kaido",
             "records": [
                 dict(_record("arxiv", "Cosmic rays", WAVE), verdict="ok"),
             ],
             "synthesis": {"status": "fallback", "reason": "no_route"}}
    built = report.build_report(state)
    assert built["claim_source_map"] == []
    assert built["counts"]["relevance_gate"] == "no_on_topic_evidence"
    assert "No on-topic claim survived" in built["method_note"]
    assert "No on-topic claim survived" in built["markdown"]
    assert "no_on_topic_evidence" in built["convergence"]["warnings"]
    assert "synthesis_fallback:no_route" in built["convergence"]["warnings"]


def test_build_report_records_the_gate() -> None:
    state = {"question": "Explain why a damped travelling wave loses amplitude.",
             "records": [
                 dict(_record("wave", "Attenuation of damped waves", WAVE),
                      verdict="ok", evidence_level=5),
                 dict(_record("bird", "Sprint migration in collared flycatchers", BIRD),
                      verdict="ok", evidence_level=5),
             ]}
    built = report.build_report(state)
    assert built["counts"]["relevance_gate"] == "lexical"
    assert built["counts"]["off_topic_dropped"] == 1
    assert [row["source_id"] for row in built["sources"]] == ["wave"]
