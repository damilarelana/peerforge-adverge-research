"""GAP-CITE-03 / GAP-CITE-05 / GAP-CITE-11 — the Semantic Scholar citation graph.

The client is exercised through a fake opener, so every outcome is a fixture and
no test can reach the internet:

    ok            paper + citing contexts + recommendations
    unknown_paper the paper endpoint answers 404
    rate_limited  the paper endpoint answers 429
    network_error the transport raises before any answer
    partial       the paper resolves, the citations read fails

The rules asserted here are the ones a bad implementation breaks: a record is a
provider field or empty (never invented), `unavailable` always names a reason, a
failed citations read is not an empty graph, and a complete answer is cached
while a failure is not. The claim-map half is measured through `build_report`,
so "never claim checked" is a fact about the report artifact.
"""
from __future__ import annotations

import json
import sys
import urllib.error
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
sys.path.insert(0, str(ROOT / "development" / "code" / "gui" / "backend"))

from adverge.references import s2_client  # noqa: E402
from adverge.retrieval import contract, report as report_mod  # noqa: E402
from adverge.retrieval import registry as retrieval_registry  # noqa: E402
from adverge.retrieval import source_types  # noqa: E402
from adverge.retrieval.s2_adapter import SemanticScholarAdapter  # noqa: E402

DOI = "10.1056/NEJMoa2032183"
PAPER_ID = "DOI:" + DOI
PAPER = {
    "paperId": "abc123",
    "title": "Semaglutide and Cardiovascular Outcomes in Obesity",
    "abstract": "Semaglutide reduced major adverse cardiovascular events.",
    "year": 2023,
    "venue": "New England Journal of Medicine",
    "citationCount": 812,
    "influentialCitationCount": 41,
    "url": "https://www.semanticscholar.org/paper/abc123",
    "authors": [{"name": "John Wilding"}, {"name": "Rachel Batterham"}],
    "externalIds": {"DOI": DOI, "PubMed": "37952131"},
    "isOpenAccess": False,
}
CITATIONS = {"data": [
    {"contexts": ["The trial confirms the cardiovascular benefit in adults."],
     "intents": ["result"], "isInfluential": True,
     "citingPaper": {"paperId": "c1", "title": "A confirmatory analysis",
                     "year": 2024, "citationCount": 4,
                     "url": "https://www.semanticscholar.org/paper/c1",
                     "externalIds": {"DOI": "10.1000/c1"}}},
    {"contexts": ["However, the effect was non-significant in older adults.",
                  "The population was limited to adults with obesity."],
     "intents": ["background"], "isInfluential": False,
     "citingPaper": {"paperId": "c2", "title": "An age-stratified reanalysis",
                     "year": 2025, "citationCount": 1,
                     "url": "https://www.semanticscholar.org/paper/c2",
                     "externalIds": {}}},
]}
RECOMMENDATIONS = {"recommendedPapers": [
    {"paperId": "r1", "title": "A related trial", "year": 2022,
     "citationCount": 30, "influentialCitationCount": 2,
     "url": "https://www.semanticscholar.org/paper/r1",
     "externalIds": {"DOI": "10.1000/r1"}, "authors": [{"name": "A Author"}]},
]}
CITING_CONTEXTS = [
    {"paper_id": "c1", "title": "A confirmatory analysis",
     "contexts": ["The trial confirms the cardiovascular benefit in adults."],
     "intents": ["result"], "is_influential": True},
    {"paper_id": "c2", "title": "An age-stratified reanalysis",
     "contexts": ["However, the effect was non-significant in older adults.",
                  "The population was limited to adults with obesity."],
     "intents": ["background"], "is_influential": False},
]


class FakeResponse:
    def __init__(self, payload, status=200):
        self._raw = json.dumps(payload).encode("utf-8")
        self.status = status
        self.headers = {}

    def read(self, amount=-1):
        return self._raw if amount is None or amount < 0 else self._raw[:amount]

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


class FakeOpener:
    """A stand-in for `urllib.request.build_opener()`, matched by URL part."""

    def __init__(self, routes):
        self.routes = list(routes)
        self.calls = []

    def open(self, request, timeout=None):
        del timeout
        url = getattr(request, "full_url", str(request))
        self.calls.append(url)
        for match, answer in self.routes:
            if match in url:
                if isinstance(answer, Exception):
                    raise answer
                if callable(answer):
                    return FakeResponse(answer())
                return FakeResponse(answer)
        raise AssertionError("unexpected request: %s" % url)


def _http_error(code=404):
    return urllib.error.HTTPError("https://example.invalid", code,
                                  "Not Found", {}, None)


def _network_error():
    return urllib.error.URLError(OSError("connection refused"))


def _full_opener(paper=None, citations=None, recommendations=None):
    return FakeOpener([
        ("/citations?", citations if citations is not None else CITATIONS),
        ("/forpaper/", recommendations if recommendations is not None else RECOMMENDATIONS),
        ("/paper/", paper if paper is not None else PAPER),
    ])


# ── the client ──────────────────────────────────────────────────────────────


def test_graph_returns_provider_fields_and_bounded_citing_contexts():
    opener = _full_opener()
    client = s2_client.SemanticScholarClient(opener=opener)
    graph = client.citation_graph(PAPER_ID)
    assert graph["status"] == s2_client.OK
    assert graph["reason"] == ""
    assert graph["paper"]["title"].startswith("Semaglutide")
    assert graph["paper"]["citation_count"] == 812
    assert graph["paper"]["influential_citation_count"] == 41
    assert graph["paper"]["authors"] == ["John Wilding", "Rachel Batterham"]
    assert graph["paper"]["external_ids"]["DOI"] == DOI
    assert graph["citing_status"] == s2_client.OK
    assert [row["paper_id"] for row in graph["citing_contexts"]] == ["c1", "c2"]
    assert graph["citing_contexts"][1]["contexts"][0].startswith("However")
    assert graph["recommendation_status"] == s2_client.OK
    assert graph["recommendations"][0]["paper_id"] == "r1"
    assert graph["sources"] == ["semantic_scholar"]
    assert graph["cached"] is False
    assert len(opener.calls) == 3


def test_a_second_call_is_served_from_the_cache_and_survives_a_reopen(tmp_path):
    cache = tmp_path / "s2_cache.json"
    first = s2_client.SemanticScholarClient(cache_path=cache,
                                            opener=_full_opener())
    assert first.citation_graph(PAPER_ID)["cached"] is False
    assert json.loads(cache.read_text(encoding="utf-8"))

    def must_not_request(*_args, **_kwargs):
        raise AssertionError("a complete cached graph must not request again")

    second = s2_client.SemanticScholarClient(
        cache_path=cache, opener=FakeOpener([("", must_not_request)]))
    again = second.citation_graph(PAPER_ID)
    assert again["cached"] is True
    assert again["paper"]["title"].startswith("Semaglutide")
    assert again["citing_contexts"][0]["paper_id"] == "c1"


def test_a_corrupt_cache_file_is_ignored_not_fatal(tmp_path):
    cache = tmp_path / "s2_cache.json"
    cache.write_text("{not json", encoding="utf-8")
    graph = s2_client.SemanticScholarClient(
        cache_path=cache, opener=_full_opener()).citation_graph(PAPER_ID)
    assert graph["status"] == s2_client.OK
    assert json.loads(cache.read_text(encoding="utf-8"))


def test_unknown_paper_is_unavailable_with_a_reason_and_not_cached(tmp_path):
    cache = tmp_path / "s2_cache.json"
    opener = FakeOpener([("/paper/", _http_error(404))])
    graph = s2_client.SemanticScholarClient(
        cache_path=cache, opener=opener).citation_graph(PAPER_ID)
    assert graph["status"] == s2_client.UNAVAILABLE
    assert graph["reason"] == "unknown_paper"
    assert graph["paper"] is None
    assert graph["citing_contexts"] == []
    assert not cache.exists(), "a refusal is not an answer about the paper"


def test_rate_limit_has_its_own_reason():
    opener = FakeOpener([("/paper/", _http_error(429))])
    graph = s2_client.SemanticScholarClient(opener=opener).citation_graph(PAPER_ID)
    assert graph["status"] == s2_client.UNAVAILABLE
    assert graph["reason"] == "rate_limited"


def test_network_error_is_unavailable_and_is_not_cached(tmp_path):
    cache = tmp_path / "s2_cache.json"
    opener = FakeOpener([("/paper/", _network_error())])
    client = s2_client.SemanticScholarClient(cache_path=cache, opener=opener)
    graph = client.citation_graph(PAPER_ID)
    assert graph["status"] == s2_client.UNAVAILABLE
    assert graph["reason"] == "network_error"
    assert not cache.exists()
    assert client.citation_graph(PAPER_ID)["cached"] is False
    assert len(opener.calls) == 2


def test_a_failed_citations_read_is_not_an_empty_graph(tmp_path):
    """An empty citing list would read as "nobody cites this"; it is not claimed."""
    cache = tmp_path / "s2_cache.json"
    opener = _full_opener(citations=_http_error(500))
    graph = s2_client.SemanticScholarClient(
        cache_path=cache, opener=opener).citation_graph(PAPER_ID)
    assert graph["status"] == s2_client.OK, "the paper itself was found"
    assert graph["citing_status"] == s2_client.UNAVAILABLE
    assert graph["citing_reason"]
    assert graph["citing_contexts"] == []
    assert not cache.exists(), "a partial graph is retryable, not an answer"


def test_no_provider_field_is_invented():
    bare = {"paperId": "a" * 40, "externalIds": {}}
    opener = _full_opener(paper=bare,
                          citations={"data": []},
                          recommendations={"recommendedPapers": []})
    graph = s2_client.SemanticScholarClient(opener=opener).citation_graph(
        "a" * 40)
    assert graph["paper"]["title"] == ""
    assert graph["paper"]["citation_count"] is None
    assert graph["paper"]["url"] == ""
    assert graph["paper"]["authors"] == []
    assert graph["citing_contexts"] == []
    assert graph["recommendations"] == []


# ── identifier handling ─────────────────────────────────────────────────────


@pytest.mark.parametrize("value", [
    PAPER_ID,
    "doi:" + DOI,
    "https://doi.org/" + DOI,
    "http://dx.doi.org/" + DOI,
    "  " + DOI + "  ",
])
def test_paper_id_forms_normalise_to_the_same_address(value):
    assert s2_client.normalize_paper_id(value) == PAPER_ID


def test_pmid_arxiv_and_raw_paper_ids_are_addressable():
    assert s2_client.normalize_paper_id("PMID:37952131") == "PMID:37952131"
    assert s2_client.normalize_paper_id("37952131") == "PMID:37952131"
    assert s2_client.normalize_paper_id("ARXIV:2401.00001") == "ARXIV:2401.00001"
    assert s2_client.normalize_paper_id("a" * 40) == "a" * 40


@pytest.mark.parametrize("value", ["", "not an id", "10.1/x", "a" * 39, None])
def test_a_bad_identifier_is_refused_before_any_request(value):
    opener = FakeOpener([("", AssertionError("no request may be sent"))])
    client = s2_client.SemanticScholarClient(opener=opener)
    with pytest.raises(s2_client.S2Error):
        client.citation_graph(value)
    assert opener.calls == []


def test_the_api_key_is_optional_and_is_sent_only_when_present(monkeypatch):
    monkeypatch.delenv(s2_client.API_KEY_ENV, raising=False)
    assert s2_client.api_key_from_config({}) == ""
    monkeypatch.setenv(s2_client.API_KEY_ENV, "k-123")
    assert s2_client.api_key_from_config({}) == "k-123"
    assert s2_client.api_key_from_config(
        {"references": {"semantic_scholar_api_key": "cfg-9"}}) == "cfg-9"


# ── the academic source type and the optional search adapter ───────────────


def _retrieval_config(precision):
    return {"retrieval": {"enabled": True, "profile": "medical",
                          "profiles": {"medical": {"weights": {}}},
                          "precision": precision}}


def test_the_adapter_is_registered_and_optional_by_configuration(monkeypatch):
    monkeypatch.delenv(s2_client.API_KEY_ENV, raising=False)
    assert "semantic_scholar" in retrieval_registry.ADAPTER_PATHS
    assert "semantic_scholar" in source_types.adapters_for(["academic"])
    # academic still resolves to the two required adapters plus the optional one
    assert source_types.adapters_for(["academic"]) == [
        "arxiv", "crossref", "huggingface_papers", "openalex",
        "semantic_scholar"]

    disabled = retrieval_registry.RetrievalRegistry(_retrieval_config({}))
    assert disabled.get("semantic_scholar") is None
    assert {"adapter": "semantic_scholar", "reason": "disabled"} in \
        disabled.disabled()

    # Keyless: the public endpoint still answers, so no key is required to load.
    enabled = retrieval_registry.RetrievalRegistry(_retrieval_config(
        {"semantic_scholar": {"enabled": True, "max_results": 5}}))
    adapter = enabled.get("semantic_scholar")
    assert isinstance(adapter, SemanticScholarAdapter)
    assert "semantic_scholar" in enabled.active()


def test_the_academic_type_never_requires_the_optional_adapter(monkeypatch):
    """Without Semantic Scholar, `academic` still resolves to its required pair."""
    monkeypatch.delenv(s2_client.API_KEY_ENV, raising=False)
    config = _retrieval_config({
        "openalex": {"enabled": True, "max_results": 5},
        "crossref": {"enabled": True, "max_results": 5},
        "semantic_scholar": {"enabled": False},
    })
    registry = retrieval_registry.RetrievalRegistry(config)
    allowed = set(source_types.adapters_for(["academic"]))
    assert set(registry.active()) & allowed == {"openalex", "crossref"}
    # Enabling it adds it without removing either required adapter.
    config = _retrieval_config({
        "openalex": {"enabled": True, "max_results": 5},
        "crossref": {"enabled": True, "max_results": 5},
        "semantic_scholar": {"enabled": True, "max_results": 5},
    })
    registry = retrieval_registry.RetrievalRegistry(config)
    assert set(registry.active()) & allowed == {
        "openalex", "crossref", "semantic_scholar"}


def test_the_adapter_maps_only_provider_fields(monkeypatch):
    monkeypatch.delenv(s2_client.API_KEY_ENV, raising=False)
    adapter = SemanticScholarAdapter({"enabled": True, "max_results": 5},
                                     "medical", {})
    body = json.dumps({"data": [
        {"paperId": "p1", "title": "A trial", "abstract": "It reduced events.",
         "citationCount": 42, "url": "https://www.semanticscholar.org/paper/p1",
         "authors": [{"name": "A Author"}],
         "externalIds": {"DOI": DOI, "PubMed": "123"}},
        {"paperId": "p2", "title": "", "abstract": ""},
        {"paperId": "p3", "title": "An arXiv preprint", "abstract": "",
         "externalIds": {"ArXiv": "2401.00001"}, "citationCount": 0},
    ]}).encode("utf-8")
    records = adapter.parse(body)
    assert [record.id for record in records] == [
        "doi:" + DOI, "arxiv:2401.00001"]
    first = records[0]
    assert first.citation_count == 42
    assert first.authors == ["A Author"]
    assert first.text == "It reduced events."
    assert first.sections == {"abstract": "It reduced events."}
    assert first.retrieved_by == "semantic_scholar"
    assert first.kind == "paper"
    assert first.identifiers["pubmed"] == "123"
    # a reported zero stays zero; a titleless hit is skipped, never invented
    assert records[1].citation_count == 0
    assert records[1].preprint is True
    assert records[1].title == "An arXiv preprint"


def test_the_adapter_sends_the_optional_key_in_the_provider_header(monkeypatch):
    adapter = SemanticScholarAdapter({"enabled": True, "max_results": 5},
                                     "medical", {})
    monkeypatch.delenv(s2_client.API_KEY_ENV, raising=False)
    assert adapter._auth_headers() == {}
    monkeypatch.setenv(s2_client.API_KEY_ENV, "secret")
    assert adapter._auth_headers() == {"x-api-key": "secret"}
    assert adapter.path({"query": "q"}) == "/paper/search"
    params = adapter._params("semaglutide")
    assert params["query"] == "semaglutide"
    assert params["limit"] == "5"
    assert "externalIds" in params["fields"]


# ── the claim map's literature side ────────────────────────────────────────


def _state(doi: str = DOI) -> dict:
    return {
        "task_id": "t-cite", "question": "Does semaglutide reduce MACE?",
        "phase": "completed", "category": "cardiology",
        "records": [{
            "id": "doi:" + doi, "title": "A trial", "verdict": "ok",
            "url": "https://doi.org/" + doi, "evidence_level": 2,
            "retrieved_by": "semantic_scholar",
            "text": ("Semaglutide reduced major adverse cardiovascular events "
                     "by 20% in adults with obesity. The trial included 100 "
                     "adults."),
        }],
        "ranked_ids": ["doi:" + doi],
    }


def _graph(paper_id: str = PAPER_ID, status: str = "ok") -> dict:
    return {
        "schema_version": 1, "generated_at": 1700000000.0,
        "provider": "semantic_scholar",
        "papers": {
            "doi:" + DOI: {
                "schema_version": 1, "paper_id": paper_id,
                "status": status,
                "reason": "" if status == "ok" else "network_error",
                "paper": {"paper_id": paper_id,
                          "external_ids": {"DOI": DOI}},
                "citing_status": "ok", "citing_reason": "",
                "citing_contexts": CITING_CONTEXTS,
                "recommendation_status": "ok", "recommendation_reason": "",
                "recommendations": [], "provider": "semantic_scholar",
                "sources": ["semantic_scholar"], "cached": False,
                "fetched_at": 1700000000.0,
            },
        },
        "skipped": [],
    }


def test_claim_rows_are_unavailable_without_a_graph_and_never_claim_checked():
    plain = report_mod.build_report(_state())
    claim = plain["claim_source_map"][0]
    assert claim["citing_contexts"] == []
    assert claim["literature_verification"]["state"] == "unavailable"
    assert claim["literature_verification"]["reason"] == "citation_graph_absent"


def test_an_unmatched_or_failed_paper_is_unavailable_with_a_reason():
    unmatched = _graph()
    unmatched["papers"] = {}
    claim = report_mod.build_report(_state(), citation_graph=unmatched)[
        "claim_source_map"][0]
    assert claim["literature_verification"]["state"] == "unavailable"
    assert claim["literature_verification"]["reason"] == "source_not_in_citation_graph"

    failed = _graph(status="unavailable")
    claim = report_mod.build_report(_state(), citation_graph=failed)[
        "claim_source_map"][0]
    assert claim["literature_verification"]["state"] == "unavailable"
    assert claim["literature_verification"]["reason"] == "network_error"


def test_a_present_graph_marks_checked_and_carries_bounded_citing_contexts():
    enriched = report_mod.build_report(_state(), citation_graph=_graph())
    claim = enriched["claim_source_map"][0]
    assert claim["literature_verification"]["state"] == "checked"
    assert claim["literature_verification"]["provider"] == "semantic_scholar"
    assert claim["literature_verification"]["citing_papers"] == 2
    assert claim["literature_verification"]["citing_contexts"] == 3
    assert claim["literature_verification"]["contrasting_contexts"] == 1
    assert claim["literature_verification"]["supporting_contexts"] == 2
    assert [row["citing_paper_id"] for row in claim["citing_contexts"]] == [
        "c1", "c2", "c2"]
    assert all(len(row["context"]) <= 400 for row in claim["citing_contexts"])


def test_the_report_contract_is_additive_not_rewritten():
    plain = report_mod.build_report(_state())
    enriched = report_mod.build_report(_state(), citation_graph=_graph())
    base_keys = set(plain["claim_source_map"][0])
    for key in ("claim_id", "text", "text_span", "source_id", "verification_status",
                "citation_context", "span_basis"):
        assert key in base_keys, key
    assert set(enriched["claim_source_map"][0]) == base_keys | {
        "citing_contexts", "literature_verification"}
    assert plain["counts"] == enriched["counts"]
    assert plain["gaps"] == enriched["gaps"]
    assert plain["research_gaps"] == enriched["research_gaps"]


def test_the_report_writer_reads_the_graph_artifact_beside_the_task(tmp_path):
    task_dir = tmp_path / "t"
    task_dir.mkdir()
    (task_dir / "research_session.json").write_text(
        json.dumps(_state()), encoding="utf-8")
    report_mod.write_report(task_dir, _state())
    claim = report_mod.load_claims(task_dir)[0]
    assert claim["literature_verification"]["state"] == "unavailable"

    s2_client.write_citation_graph(task_dir, _graph())
    rebuilt = report_mod.enrich_report(task_dir)
    assert rebuilt is not None
    claim = report_mod.load_claims(task_dir)[0]
    assert claim["literature_verification"]["state"] == "checked"
    assert (task_dir / s2_client.GRAPH_NAME).is_file()


def test_citation_graph_for_records_is_bounded_and_skips_uncitable_records(
        tmp_path):
    records = [contract.SourceRecord(
        id="doi:" + DOI, retrieved_by="semantic_scholar", verdict="ok",
        title="A trial", text="x")]
    records.append(contract.SourceRecord(
        id="library:abc", retrieved_by="library", verdict="ok",
        title="A shelf item", text="y"))
    opener = _full_opener()
    document = s2_client.citation_graph_for_records(
        records, config={"references": {"dir": str(tmp_path / "shelf")}},
        opener=opener)
    assert list(document["papers"]) == ["doi:" + DOI]
    assert document["skipped"] == [{"source_id": "library:abc",
                                    "reason": "no_citable_identifier"}]
    assert document["papers"]["doi:" + DOI]["status"] == "ok"
    assert len(opener.calls) == 3


# ── the route ──────────────────────────────────────────────────────────────


def test_the_route_returns_the_graph_record(monkeypatch):
    import references_routes

    sentinel = {"paper_id": PAPER_ID, "status": "ok", "citing_contexts": []}
    seen = {}

    def fake_graph(value, config=None, max_citing=0, max_recommendations=0,
                   refresh=False, opener=None):
        seen.update(value=value, max_citing=max_citing, refresh=refresh)
        return dict(sentinel)

    monkeypatch.setattr(s2_client, "citation_graph", fake_graph)
    code, body = references_routes.h_references_citation_graph(
        {"id": "doi:" + DOI, "max_citing": 7})
    assert code == 200
    assert body["payload"] == sentinel
    assert seen["value"] == PAPER_ID
    assert seen["max_citing"] == 7
    assert seen["refresh"] is False


def test_the_route_names_the_field_it_refuses(monkeypatch):
    import references_routes

    def must_not_run(*_args, **_kwargs):
        raise AssertionError("an invalid identifier must not reach the client")

    monkeypatch.setattr(s2_client, "citation_graph", must_not_run)
    code, body = references_routes.h_references_citation_graph({"id": "not an id"})
    assert code == 400
    assert body["fields"] == ["id"]
    code, body = references_routes.h_references_citation_graph({})
    assert code == 400 and body["fields"] == ["id"]


def test_the_route_is_mounted_get_and_post():
    import main
    import references_routes

    extension = references_routes.ROUTES_EXTENSION
    assert extension["references/citation-graph"]["path"] == \
        "/api/v3/references/citation-graph"
    assert extension["references/citation-graph/get"]["method"] == "GET"
    assert ("POST", "/api/v3/references/citation-graph") in main._BY_PATH
    assert ("GET", "/api/v3/references/citation-graph") in main._BY_PATH


def test_the_route_attaches_the_graph_to_a_task_and_rebuilds_the_report(
        tmp_path, monkeypatch):
    import references_routes

    monkeypatch.chdir(tmp_path)
    task_dir = tmp_path / "tasks" / "t-attach"
    task_dir.mkdir(parents=True)
    state = _state()
    state["task_id"] = "t-attach"
    (task_dir / "research_session.json").write_text(
        json.dumps(state), encoding="utf-8")

    def fake_graph(value, config=None, max_citing=0, max_recommendations=0,
                   refresh=False, opener=None):
        del value, config, max_citing, max_recommendations, refresh, opener
        return dict(_graph()["papers"]["doi:" + DOI])

    monkeypatch.setattr(s2_client, "citation_graph", fake_graph)
    code, body = references_routes.h_references_citation_graph(
        {"id": "doi:" + DOI, "task_id": "t-attach"})
    assert code == 200
    assert body["payload"]["attached"]["task_id"] == "t-attach"
    assert body["payload"]["attached"]["report_rebuilt"] is True
    assert (task_dir / s2_client.GRAPH_NAME).is_file()
    rebuilt = json.loads((task_dir / "report.json").read_text(encoding="utf-8"))
    claim = rebuilt["claim_source_map"][0]
    assert claim["literature_verification"]["state"] == "checked"


def test_the_route_refuses_an_unknown_task(tmp_path, monkeypatch):
    import references_routes

    monkeypatch.chdir(tmp_path)
    (tmp_path / "tasks").mkdir()
    monkeypatch.setattr(s2_client, "citation_graph",
                        lambda *a, **k: {"status": "unavailable", "reason": "x"})
    code, body = references_routes.h_references_citation_graph(
        {"id": "doi:" + DOI, "task_id": "nope"})
    assert code == 404
    assert body["error"] == "unknown_task"
