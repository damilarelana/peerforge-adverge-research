"""Regression coverage for the 2026-12-31 prompt-understanding/audit pass.

The reported failure: "Cosmic Garou versus Kaido" was routed with academic
indexes, synthesis received unfiltered claims, and the report fell back to an
aggregation of cosmic-ray/MATLAB papers. These tests pin the three breaks:
source policy, on-topic claim pruning before the panel, and one-key DeepSeek
Search/Fetch resolution.
"""
from __future__ import annotations

from adverge.retrieval import ac, query_understanding, report, synthesize
from adverge.retrieval import tool_router
from adverge.routing import provider_store
from adverge.security import secrets_store

CONFIG = {"retrieval": {"query_understanding": {"enabled": True}}}


def _fake_culture(question, block, config=None):
    return {"answer": {
        "domain": "culture",
        "source_types": ["web", "academic"],
        "coverage": "focused",
        "ambiguous": False,
        "confidence": 0.95,
        "senses": [],
        "entities": ["Cosmic Garou", "Kaido"],
        "reason": "a named-character matchup from One-Punch Man and One Piece",
    }, "decision": {"model": "workflow-model", "provider": "deepseek",
                    "harness": "workflow", "attempts": []}}


def test_a_culture_matchup_withholds_academic_indexes(monkeypatch):
    monkeypatch.setattr(query_understanding, "_ask_local", _fake_culture)
    route = query_understanding.understand(
        "Cosmic Garou versus Kaido", config=CONFIG)
    assert route["domain"] == "culture"
    assert route["entities"][:2] == ["Cosmic Garou", "Kaido"]
    assert route["source_types"] == ["web"]
    assert route["prompt_brief"]["source_types"] == ["web"]
    assert "wikipedia" in route["adapter_route"]
    for academic in ("openalex", "crossref", "arxiv",
                     "huggingface_papers", "semantic_scholar"):
        assert academic not in route["adapter_route"], academic
    assert route["academic_withheld"]
    assert any("academic indexes withheld" in note for note in route["applied"])
    assert "biomedical" not in route["source_types"]


def test_culture_with_a_scholarly_word_keeps_academic_indexes(monkeypatch):
    monkeypatch.setattr(query_understanding, "_ask_local", _fake_culture)
    route = query_understanding.understand(
        "Compare the research literature on Cosmic Garou versus Kaido",
        config=CONFIG)
    assert "openalex" in route["adapter_route"]


def test_the_convergence_prompt_prunes_instead_of_aggregating():
    prompt = synthesize.build_reconciliation_prompt(
        "Cosmic Garou versus Kaido",
        [{"id": "c1", "text": "Garou fought Kaido in a crossover."}],
        [[{"heading": "A", "paragraphs": [{"text": "Garou wins."}]}],
         [{"heading": "A", "paragraphs": [{"text": "Kaido wins."}]}]],
    )
    lower = prompt.lower()
    assert "prune" in lower
    assert "do not merge unrelated content" in lower
    assert "uncertainties" in lower
    assert "keep well-supported material" not in lower


def test_the_panel_passes_the_question_to_claim_selector(monkeypatch):
    routes = [
        {"role": "draft-1", "record": {"id": "r1"}, "provider_id": "p1",
         "model": "m1", "temperature": 0.1},
        {"role": "draft-2", "record": {"id": "r2"}, "provider_id": "p2",
         "model": "m2", "temperature": 0.3},
        {"role": "chair", "record": {"id": "r3"}, "provider_id": "p3",
         "model": "m3", "temperature": 0.1},
    ]
    monkeypatch.setattr(ac, "resolve_panel", lambda config, mode: (routes, "model"))
    seen = []

    def claims(records, question=""):
        seen.append(question)
        return [{"id": "c0001", "text": "Garou fought Kaido."}]

    def build(question, rows):
        return "prompt for " + question + " with " + str(len(rows))

    def fake_run(question, records, config, **kwargs):
        return {"status": "ok",
                "sections": [{"heading": "Answer",
                              "paragraphs": [{"text": "Garou fought Kaido."}]}],
                "entailment": {"entailed": 1},
                "validation": {"accepted": 1},
                "usage": {}, "provider_id": kwargs["route"][1],
                "model": kwargs["route"][2], "reason": ""}

    monkeypatch.setattr(synthesize, "_claims", claims)
    monkeypatch.setattr(synthesize, "build_prompt", build)
    monkeypatch.setattr(synthesize, "run", fake_run)
    out = ac.run_panel("Cosmic Garou versus Kaido", [{"id": "x"}],
                       {"retrieval": {"synthesis": {}}},
                       mode="swarm_convergence")
    assert seen == ["Cosmic Garou versus Kaido"]
    assert out["convergence"]["policy"] == "two-independent-drafts-then-chair-prune"
    assert out["convergence"]["claims_considered"] == 1


def test_deepseek_search_and_fetch_share_the_saved_provider_key(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    provider_store.set_credential("deepseek", "test-key-not-real",
                                  env="DEEPSEEK_API_KEY")
    assert secrets_store.retrieval_secret("DEEPSEEK_API_KEY") == "test-key-not-real"
    config = {"retrieval": {
        "breadth": {
            "deepseek_search": {
                "enabled": True, "api_key_env": "DEEPSEEK_API_KEY",
                "endpoint": "https://api.deepseek.com/v1/tools/search"},
            "deepseek_fetch": {
                "enabled": True, "api_key_env": "DEEPSEEK_API_KEY",
                "endpoint": "https://api.deepseek.com/v1/tools/fetch"},
        },
        "precision": {"semantic_scholar": {"enabled": False}},
    }}
    plan = tool_router.plan(
        {"source_types": ["web"], "coverage": "focused", "domain": "culture"},
        "Cosmic Garou versus Kaido", config)
    rows = {row["id"]: row for row in plan["tools"]}
    assert rows["deepseek_search"]["available"] is True
    assert tool_router.available(config, "deepseek_fetch")["available"] is True
    from adverge.retrieval.registry import RetrievalRegistry

    registry_config = {"retrieval": dict(
        config["retrieval"], enabled=True, profile="general",
        profiles={"general": {}})}
    registry = RetrievalRegistry(registry_config)
    assert registry.get("deepseek_search") is not None
    assert registry.get("deepseek_fetch") is not None


def test_an_off_topic_cosmic_ray_claim_still_needs_the_direct_answer():
    from adverge.retrieval import direct_answer

    decision = direct_answer.needed(
        "Cosmic Garou versus Kaido",
        [{"text": ("Theoretical views on particle acceleration and "
                   "propagation of cosmic rays."),
          "source_title": "Cosmic rays"}])
    assert decision["needed"] is True


def test_defaulted_source_selection_stays_auto_routed_after_roundtrip():
    from adverge.retrieval import request

    defaulted = request.normalize(mode="swarm_convergence")
    assert defaulted["source_types"] == ["web", "academic"]
    assert defaulted["source_types_defaulted"] is True
    assert request.normalize(**defaulted)["source_types_defaulted"] is True
    explicit = request.normalize(source_types=["academic", "web"])
    assert explicit["source_types_defaulted"] is False
    explicit_web = request.normalize(source_types=["web"])
    assert explicit_web["source_types_defaulted"] is False


def test_the_anime_claims_do_not_trigger_the_direct_answer_floor():
    from adverge.retrieval import direct_answer

    decision = direct_answer.needed(
        "Cosmic Garou versus Kaido",
        [{"text": "Garou from One-Punch Man fights Kaido from One Piece.",
          "source_title": "Garou vs Kaido"}])
    assert decision["needed"] is False


def test_the_panel_prompt_contains_only_on_topic_claims():
    records = [
        {"id": "arxiv:1", "title": "Domineering on rectangular boards",
         "verdict": "ok", "retrieved_by": "arxiv",
         "text": ("Using mostly elementary considerations, we find out who "
                  "wins the game of Domineering on all rectangular boards.")},
        {"id": "web:1", "title": "Garou vs Kaido | Fandom",
         "verdict": "ok", "retrieved_by": "deepseek_search",
         "text": ("Garou from One-Punch Man fights Kaido from One Piece in "
                  "this anime matchup comparison.")},
    ]
    claims = synthesize._claims(records, "Cosmic Garou versus Kaido")
    prompt = synthesize.build_prompt("Cosmic Garou versus Kaido", claims)
    assert "Garou from One-Punch Man" in prompt
    assert "Domineering" not in prompt
    assert "Cosmic rays" not in prompt


def test_an_off_topic_paper_never_reaches_the_report_claim_map():
    records = [
        {"id": "arxiv:1", "title": "Domineering on rectangular boards",
         "verdict": "ok", "retrieved_by": "arxiv",
         "text": ("Using mostly elementary considerations, we find out who "
                  "wins the game of Domineering on all rectangular boards of "
                  "width 2, 3, 5, and 7.")},
        {"id": "arxiv:2", "title": "Theoretical views on cosmic rays",
         "verdict": "ok", "retrieved_by": "arxiv",
         "text": ("Theoretical views on particle acceleration in astrophysical "
                  "sources and propagation of cosmic rays depend on the "
                  "quality of the data.")},
        {"id": "web:1", "title": "Garou vs Kaido | Fandom",
         "verdict": "ok", "retrieved_by": "deepseek_search",
         "text": ("Garou from One-Punch Man fights Kaido from One Piece in "
                  "this anime matchup comparison.")},
    ]
    findings, sources = report.select_claims(
        records, "Cosmic Garou versus Kaido")
    assert [row["source_id"] for row in findings] == ["web:1"]
    assert [row["id"] for row in sources] == ["web:1"]
