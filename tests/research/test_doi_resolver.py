"""GAP-CITE-08 — the DOI -> open-access resolver, with no network.

The resolver is exercised through a fake opener, so every outcome is a fixture
and none of these tests can reach the internet:

    found            Crossref metadata + Unpaywall `best_oa_location`
    no_oa            Crossref metadata, Unpaywall says there is no legal copy
    unknown_doi      Crossref 404
    network_error    the transport raises before any answer

The three rules the module promises are asserted here because they are the ones
a bad implementation breaks: a URL is only ever one a provider sent, a cache
serves the second call without a request, and `unavailable` always says why.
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

from adverge.references import doi as doi_mod  # noqa: E402

DOI = "10.1056/NEJMoa2032183"
CROSSREF_URL = doi_mod.CROSSREF_BASE + DOI
UNPAYWALL_URL = doi_mod.UNPAYWALL_BASE + DOI

CROSSREF = {"message": {
    "DOI": DOI,
    "title": ["Semaglutide and Cardiovascular Outcomes in Obesity"],
    "author": [
        {"given": "John", "family": "Wilding"},
        {"given": "Rachel", "family": "Batterham"},
    ],
    "issued": {"date-parts": [[2023, 11, 1]]},
    "container-title": ["New England Journal of Medicine"],
    "publisher": "Massachusetts Medical Society",
    "type": "journal-article",
    "URL": "https://www.nejm.org/doi/10.1056/NEJMoa2032183",
}}
UNPAYWALL_FOUND = {
    "doi": DOI,
    "is_oa": True,
    "best_oa_location": {
        "url": "https://europepmc.org/articles/PMC10667124",
        "url_for_pdf": "https://europepmc.org/articles/PMC10667124?pdf=render",
        "url_for_landing_page": "https://europepmc.org/articles/PMC10667124",
        "host_type": "repository",
        "version": "publishedVersion",
        "license": "cc-by",
    },
}
UNPAYWALL_NONE = {"doi": DOI, "is_oa": False, "best_oa_location": None}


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
    """A stand-in for `urllib.request.build_opener()`, matched by URL prefix."""

    def __init__(self, crossref=None, unpaywall=None):
        self.routes = {"api.crossref.org": crossref, "api.unpaywall.org": unpaywall}
        self.calls = []

    def open(self, request, timeout=None):
        del timeout
        url = getattr(request, "full_url", str(request))
        self.calls.append(url)
        for prefix, answer in self.routes.items():
            if prefix in url:
                if answer is None:
                    raise AssertionError("unexpected request: %s" % url)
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


# ── found ───────────────────────────────────────────────────────────────────


def test_found_returns_crossref_metadata_and_the_unpaywall_oa_url():
    opener = FakeOpener(CROSSREF, UNPAYWALL_FOUND)
    resolver = doi_mod.DoiResolver(email="operator@example.org", opener=opener)
    result = resolver.resolve(DOI)
    assert result["status"] == doi_mod.FOUND
    assert result["reason"] == ""
    assert result["doi"] == DOI
    assert result["title"] == "Semaglutide and Cardiovascular Outcomes in Obesity"
    assert result["authors"] == ["John Wilding", "Rachel Batterham"]
    assert result["year"] == 2023
    assert result["container"] == "New England Journal of Medicine"
    assert result["kind"] == "journal-article"
    assert result["url"] == "https://www.nejm.org/doi/10.1056/NEJMoa2032183"
    assert result["oa_url"] == "https://europepmc.org/articles/PMC10667124"
    assert result["oa_host"] == "repository" and result["license"] == "cc-by"
    assert result["sources"] == ["crossref", "unpaywall"]
    assert result["cached"] is False
    assert len(opener.calls) == 2
    assert "email=operator%40example.org" in opener.calls[1]


def test_a_second_call_is_served_from_the_cache_and_survives_a_reopen(tmp_path):
    cache = tmp_path / "doi_cache.json"
    opener = FakeOpener(CROSSREF, UNPAYWALL_FOUND)
    first = doi_mod.DoiResolver(cache_path=cache, email="a@b.c", opener=opener)
    assert first.resolve(DOI)["cached"] is False
    assert len(opener.calls) == 2

    second = doi_mod.DoiResolver(cache_path=cache, email="a@b.c",
                                 opener=FakeOpener(None, None))
    again = second.resolve(DOI)
    assert again["cached"] is True
    assert again["oa_url"] == "https://europepmc.org/articles/PMC10667124"
    assert again["title"] == first.resolve(DOI)["title"]


def test_a_corrupt_cache_file_is_ignored_not_fatal(tmp_path):
    cache = tmp_path / "doi_cache.json"
    cache.write_text("{not json", encoding="utf-8")
    opener = FakeOpener(CROSSREF, UNPAYWALL_FOUND)
    result = doi_mod.DoiResolver(cache_path=cache, email="a@b.c",
                                 opener=opener).resolve(DOI)
    assert result["status"] == doi_mod.FOUND
    assert json.loads(cache.read_text(encoding="utf-8"))


# ── no OA ───────────────────────────────────────────────────────────────────


def test_no_oa_reports_metadata_and_no_invented_link():
    opener = FakeOpener(CROSSREF, UNPAYWALL_NONE)
    result = doi_mod.DoiResolver(email="a@b.c", opener=opener).resolve(DOI)
    assert result["status"] == doi_mod.NO_OA
    assert result["reason"] == "no_open_access_location"
    assert result["oa_url"] == ""
    assert result["title"].startswith("Semaglutide")


def test_an_oa_location_without_a_url_is_not_a_link():
    payload = {"best_oa_location": {"url": "not-a-url", "url_for_pdf": "",
                                    "url_for_landing_page": None}}
    opener = FakeOpener(CROSSREF, payload)
    result = doi_mod.DoiResolver(email="a@b.c", opener=opener).resolve(DOI)
    assert result["status"] == doi_mod.NO_OA
    assert result["oa_url"] == ""


# ── unknown DOI ─────────────────────────────────────────────────────────────


def test_unknown_doi_is_unavailable_with_a_reason():
    opener = FakeOpener(_http_error(404), None)
    result = doi_mod.DoiResolver(email="a@b.c", opener=opener).resolve(DOI)
    assert result["status"] == doi_mod.UNAVAILABLE
    assert result["reason"] == "unknown_doi"
    assert result["oa_url"] == "" and result["title"] == ""
    assert len(opener.calls) == 1


def test_a_doi_unpaywall_does_not_index_keeps_the_metadata():
    opener = FakeOpener(CROSSREF, _http_error(404))
    result = doi_mod.DoiResolver(email="a@b.c", opener=opener).resolve(DOI)
    assert result["status"] == doi_mod.UNAVAILABLE
    assert result["reason"] == "unpaywall_not_indexed"
    assert result["title"].startswith("Semaglutide")
    assert result["oa_url"] == ""


# ── network error ───────────────────────────────────────────────────────────


def test_network_error_is_unavailable_and_is_not_cached(tmp_path):
    cache = tmp_path / "doi_cache.json"
    opener = FakeOpener(_network_error(), None)
    resolver = doi_mod.DoiResolver(cache_path=cache, email="a@b.c", opener=opener)
    result = resolver.resolve(DOI)
    assert result["status"] == doi_mod.UNAVAILABLE
    assert result["reason"] == "network_error"
    assert not cache.exists(), "a transport failure is not an answer about the DOI"
    assert resolver.resolve(DOI)["cached"] is False
    assert len(opener.calls) == 2


def test_no_email_makes_the_oa_half_explicitly_unavailable():
    opener = FakeOpener(CROSSREF, None)
    result = doi_mod.DoiResolver(email="", opener=opener).resolve(DOI)
    assert result["status"] == doi_mod.UNAVAILABLE
    assert result["reason"] == "unpaywall_email_unset"
    assert result["title"].startswith("Semaglutide"), "metadata is still returned"
    assert result["oa_url"] == ""
    assert len(opener.calls) == 1, "no request is sent without the required email"


def test_the_email_comes_from_config_then_the_environment(monkeypatch):
    assert doi_mod.email_from_config({"references": {"unpaywall_email": "c@d.e"}}) == "c@d.e"
    monkeypatch.setenv("UNPAYWALL_EMAIL", "env@example.org")
    assert doi_mod.email_from_config({}) == "env@example.org"
    monkeypatch.delenv("UNPAYWALL_EMAIL")
    monkeypatch.delenv("PEERFORGE_UNPAYWALL_EMAIL", raising=False)
    assert doi_mod.email_from_config({}) == ""


# ── identifier handling ─────────────────────────────────────────────────────


@pytest.mark.parametrize("value", [
    DOI,
    "doi:" + DOI,
    "https://doi.org/" + DOI,
    "http://dx.doi.org/" + DOI,
    "  " + DOI + "  ",
])
def test_doi_forms_normalise_to_the_same_identifier(value):
    assert doi_mod.normalize_doi(value) == DOI


@pytest.mark.parametrize("value", ["", "not a doi", "10.1/x", 42])
def test_a_non_doi_is_refused_before_any_request(value):
    with pytest.raises(doi_mod.DoiError):
        doi_mod.normalize_doi(value)


# ── the route ───────────────────────────────────────────────────────────────


def test_the_route_returns_the_resolver_record(monkeypatch):
    import references_routes

    sentinel = {"doi": DOI, "status": "found", "oa_url": "https://example.org/oa"}
    seen = {}

    def fake_resolve(doi, config=None, refresh=False, opener=None):
        seen.update(doi=doi, refresh=refresh)
        return dict(sentinel)

    monkeypatch.setattr(doi_mod, "resolve_doi", fake_resolve)
    code, body = references_routes.h_references_doi({"doi": "doi:" + DOI})
    assert code == 200
    assert body["payload"] == sentinel
    assert seen["doi"] == DOI and seen["refresh"] is False
    code, body = references_routes.h_references_doi({"doi": DOI, "refresh": True})
    assert seen["refresh"] is True


def test_the_route_names_the_field_it_refuses(monkeypatch):
    import references_routes

    def must_not_run(*_args, **_kwargs):
        raise AssertionError("an invalid DOI must not reach the resolver")

    monkeypatch.setattr(doi_mod, "resolve_doi", must_not_run)
    code, body = references_routes.h_references_doi({})
    assert code == 400 and body["fields"] == ["doi"]
    code, body = references_routes.h_references_doi({"doi": "10.1/nope"})
    assert code == 400 and body["fields"] == ["doi"]


def test_the_route_is_mounted_beside_the_other_reference_routes():
    import main
    import references_routes

    assert references_routes.ROUTES_EXTENSION["references/doi"]["path"] == \
        "/api/v3/references/doi"
    assert ("POST", "/api/v3/references/doi") in main._BY_PATH
