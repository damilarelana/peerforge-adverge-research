#!/usr/bin/env python3
"""Semantic Scholar citation graph (GAP-CITE-03).

This module is a read-only client for the Semantic Scholar Academic Graph and
Recommendations APIs, and it is the module the claim map's literature side
(GAP-CITE-05 / GAP-CITE-11) is populated from. It follows the same three rules
the DOI resolver follows, because they are the rules a research surface needs:

1. **Never fabricate a record.** Every field returned is a field a provider sent
   back. A missing title is `""`, not a generated one; a missing citation count
   is `None`, not `0`; a context is an excerpt the API sent, never a sentence
   this module composed. A paper the API does not know is `unavailable` with a
   reason, not an empty success.
2. **Unavailable is a record, not an exception.** A missing network, an HTTP
   refusal, a malformed body, a rate limit or an unknown identifier each returns
   the same bounded shape with `status` and a machine-readable `reason`. The
   caller never wraps a call in try/except to keep a page alive. Network and
   configuration failures are *not* cached.
3. **A cache is a courtesy, not a source.** A complete answer (paper, citations
   and recommendations) is cached for a bounded time beside the shelf. The cache
   is bounded in entries, ignores a corrupt file and is never written for a
   failure.

The API key is optional. Without `SEMANTIC_SCHOLAR_API_KEY` the public,
rate-limited endpoint is used; with it the key is sent as `x-api-key`. The key
value is read at call time and is never stored, logged or returned.

Nothing here imports a web framework, a model or the retrieval loop. It is
standard-library only, like `adverge/references/doi.py`.
"""
from __future__ import annotations

import json
import http.client
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

GRAPH_BASE = "https://api.semanticscholar.org/graph/v1"
RECOMMENDATIONS_BASE = "https://api.semanticscholar.org/recommendations/v1"
API_KEY_ENV = "SEMANTIC_SCHOLAR_API_KEY"
CACHE_NAME = "s2_cache.json"
CACHE_TTL_SECONDS = 7 * 24 * 3600
CACHE_MAX_ENTRIES = 1000
TIMEOUT_SECONDS = 10.0
MAX_BYTES = 1024 * 1024
MAX_TITLE = 300
MAX_VENUE = 200
MAX_CONTEXT_CHARS = 400
MAX_CONTEXTS_PER_CITING = 3
MAX_CITING = 50
MAX_RECOMMENDATIONS = 20
MAX_AUTHORS = 10
USER_AGENT = "PeerForgeAdverge/1.0 (+citation-graph)"

PAPER_FIELDS = ("paperId,title,abstract,year,venue,citationCount,"
                "influentialCitationCount,externalIds,url,authors,"
                "publicationTypes,isOpenAccess")
CITING_FIELDS = ("paperId,title,year,venue,citationCount,influentialCitationCount,"
                 "externalIds,url,authors,publicationTypes,isOpenAccess")
CITATION_FIELDS = "contexts,intents,isInfluential,paperId"
RECOMMENDATION_FIELDS = ("paperId,title,year,venue,citationCount,"
                         "influentialCitationCount,externalIds,url,authors,"
                         "publicationTypes,isOpenAccess")

#: Terminal outcomes. `ok` means the paper was found and the graph was read; any
#: other outcome is `unavailable` with a reason that names what to fix.
OK = "ok"
UNAVAILABLE = "unavailable"

#: Reasons that mean "try again once the operator fixes something", so a record
#: carrying one is never cached as if it were an answer about the paper.
RETRYABLE_REASONS = frozenset({
    "network_error", "rate_limited", "provider_unavailable", "http_error",
    "invalid_json", "response_too_large", "api_key_rejected",
})

_PAPER_ID = re.compile(r"^[0-9a-f]{40}$")
_DOI = re.compile(r"^10\.\d{4,9}/\S+$")


class S2Error(ValueError):
    """An identifier that cannot be addressed. Never a network fact."""


def normalize_paper_id(value: Any) -> str:
    """A Semantic Scholar address from the forms a caller may hold.

    Accepts `DOI:10.…`, `PMID:123`, `ARXIV:2401.00001`, the bare DOI,
    `https://doi.org/…`, a 40-character `paperId`, or a bare integer (read as a
    PMID). The prefix is normalised to upper case because that is what the API
    documents; the identifier body keeps the caller's spelling.
    """
    raw = str(value or "").strip()
    if not raw:
        raise S2Error("a paper identifier is required")
    for prefix in ("https://doi.org/", "http://doi.org/",
                   "https://dx.doi.org/", "http://dx.doi.org/"):
        if raw.lower().startswith(prefix):
            raw = raw[len(prefix):]
            break
    lowered = raw.lower()
    if lowered.startswith("doi:"):
        raw = raw[4:]
        lowered = raw.lower()
    elif lowered.startswith("pmid:"):
        body = raw[5:].strip()
        if not body.isdigit():
            raise S2Error("not a PMID: %r" % (str(value or "")[:80],))
        return "PMID:" + body
    elif lowered.startswith("arxiv:"):
        body = raw[6:].strip()
        if not body or len(body) > 60:
            raise S2Error("not an arXiv id: %r" % (str(value or "")[:80],))
        return "ARXIV:" + body
    if _PAPER_ID.match(raw):
        return raw
    if _DOI.match(raw) and len(raw) <= 300:
        return "DOI:" + raw
    if raw.isdigit() and len(raw) <= 12:
        return "PMID:" + raw
    raise S2Error("not a DOI, PMID, arXiv id or paperId: %r"
                  % (str(value or "")[:80],))


def api_key_from_config(config: Optional[Dict[str, Any]] = None) -> str:
    """The optional key: configuration first, environment second.

    An absent key is not an error; the public endpoint still answers, more
    slowly. The value is returned to be sent in one header and is not logged.
    """
    block = ((config or {}).get("references") or {})
    value = str(block.get("semantic_scholar_api_key") or "").strip()
    if value:
        return value
    return str(os.environ.get(API_KEY_ENV) or "").strip()


def _text(value: Any, limit: int) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _http_url(value: Any) -> str:
    """A URL only when the provider already sent a well-formed http(s) one."""
    text = str(value or "").strip()
    if not text:
        return ""
    parsed = urllib.parse.urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return text[:600]


def _count(value: Any) -> Optional[int]:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _names(values: Any) -> List[str]:
    out: List[str] = []
    for value in values or []:
        if isinstance(value, dict):
            name = _text(value.get("name"), 120)
        else:
            name = _text(value, 120)
        if name and name not in out:
            out.append(name)
    return out[:MAX_AUTHORS]


def _external_ids(value: Any) -> Dict[str, str]:
    if not isinstance(value, dict):
        return {}
    out: Dict[str, str] = {}
    for key, item in value.items():
        name = str(key or "").strip()
        if not name or item is None:
            continue
        text = _text(item, 200)
        if text:
            out[name] = text
    return out


def _paper_row(value: Any) -> Dict[str, Any]:
    """One bounded paper projection. Provider fields only; no invention."""
    row = value if isinstance(value, dict) else {}
    return {
        "paper_id": _text(row.get("paperId"), 60),
        "title": _text(row.get("title"), MAX_TITLE),
        "year": row.get("year") if isinstance(row.get("year"), int) else None,
        "venue": _text(row.get("venue"), MAX_VENUE),
        "citation_count": _count(row.get("citationCount")),
        "influential_citation_count": _count(row.get("influentialCitationCount")),
        "url": _http_url(row.get("url")),
        "authors": _names(row.get("authors")),
        "external_ids": _external_ids(row.get("externalIds")),
        "is_open_access": bool(row.get("isOpenAccess")) if "isOpenAccess" in row else None,
        "publication_types": [str(t)[:40] for t in (row.get("publicationTypes") or [])][:6],
    }


def _contexts(value: Any) -> List[str]:
    """The citation-context excerpts the API sent, bounded and verbatim."""
    if not isinstance(value, (list, tuple)):
        return []
    out: List[str] = []
    for item in value:
        text = _text(item, MAX_CONTEXT_CHARS)
        if text and text not in out:
            out.append(text)
        if len(out) >= MAX_CONTEXTS_PER_CITING:
            break
    return out


def _citing_row(value: Any) -> Optional[Dict[str, Any]]:
    """One citing paper: the paper projection plus the provider's contexts.

    The API wraps the paper in `citingPaper` and puts `contexts`, `intents` and
    `isInfluential` beside it. A row with no identifier or no title is dropped:
    a citation without a paper is not a context a reader can follow.
    """
    entry = value if isinstance(value, dict) else {}
    paper = entry.get("citingPaper")
    if not isinstance(paper, dict):
        return None
    row = _paper_row(paper)
    if not row["paper_id"] and not row["title"]:
        return None
    row["contexts"] = _contexts(entry.get("contexts"))
    row["intents"] = [str(i)[:40] for i in (entry.get("intents") or [])][:6]
    row["is_influential"] = bool(entry.get("isInfluential"))
    return row


@dataclass
class CitationGraph:
    """One bounded citation-graph answer. Every non-`status` field is data."""

    paper_id: str
    status: str = UNAVAILABLE
    reason: str = ""
    paper: Optional[Dict[str, Any]] = None
    citing_status: str = UNAVAILABLE
    citing_reason: str = ""
    citing_contexts: List[Dict[str, Any]] = field(default_factory=list)
    recommendation_status: str = UNAVAILABLE
    recommendation_reason: str = ""
    recommendations: List[Dict[str, Any]] = field(default_factory=list)
    provider: str = "semantic_scholar"
    sources: List[str] = field(default_factory=list)
    cached: bool = False
    fetched_at: float = 0.0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": 1,
            "paper_id": self.paper_id,
            "status": self.status,
            "reason": self.reason,
            "paper": self.paper,
            "citing_status": self.citing_status,
            "citing_reason": self.citing_reason,
            "citing_contexts": list(self.citing_contexts),
            "recommendation_status": self.recommendation_status,
            "recommendation_reason": self.recommendation_reason,
            "recommendations": list(self.recommendations),
            "provider": self.provider,
            "sources": list(self.sources),
            "cached": self.cached,
            "fetched_at": self.fetched_at,
        }


class _HttpFailure(RuntimeError):
    def __init__(self, reason: str, status: int = 0):
        super().__init__(reason)
        self.reason = reason
        self.status = int(status or 0)


class SemanticScholarClient:
    """Academic Graph + Recommendations, cached, fail-closed.

    `opener` is any object with `.open(request, timeout=...) -> response`; the
    default is a stdlib opener. Tests pass a fake so every outcome is a fixture
    and no test can reach the internet.
    """

    def __init__(self, cache_path: Optional[Path | str] = None, api_key: str = "",
                 timeout: float = TIMEOUT_SECONDS, opener: Any = None,
                 cache_ttl: float = CACHE_TTL_SECONDS,
                 user_agent: str = USER_AGENT):
        self.cache_path = Path(cache_path) if cache_path else None
        self.api_key = str(api_key or "").strip()
        self.timeout = max(1.0, float(timeout))
        self.opener = opener if opener is not None else urllib.request.build_opener()
        self.cache_ttl = max(0.0, float(cache_ttl))
        self.user_agent = user_agent

    # ── transport ───────────────────────────────────────────────────────
    def _get_json(self, url: str) -> Dict[str, Any]:
        headers = {"Accept": "application/json", "User-Agent": self.user_agent}
        if self.api_key:
            headers["x-api-key"] = self.api_key
        request = urllib.request.Request(url, headers=headers)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                status = int(getattr(response, "status", 200) or 200)
                raw = response.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as exc:
            code = int(getattr(exc, "code", 0) or 0)
            if code in (401, 403):
                raise _HttpFailure("api_key_rejected", code) from exc
            if code == 404:
                raise _HttpFailure("unknown_paper", code) from exc
            if code == 429:
                raise _HttpFailure("rate_limited", code) from exc
            raise _HttpFailure("http_error:%d" % code, code) from exc
        except (urllib.error.URLError, http.client.HTTPException) as exc:
            raise _HttpFailure("network_error") from exc
        except (TimeoutError, OSError) as exc:
            raise _HttpFailure("network_error") from exc
        if status >= 400:
            raise _HttpFailure("http_error:%d" % status, status)
        if len(raw) > MAX_BYTES:
            raise _HttpFailure("response_too_large")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise _HttpFailure("invalid_json") from exc
        if not isinstance(data, dict):
            raise _HttpFailure("invalid_json")
        return data

    def _paper(self, paper_id: str) -> Dict[str, Any]:
        url = "%s/paper/%s?fields=%s" % (
            GRAPH_BASE, urllib.parse.quote(paper_id, safe=":"),
            urllib.parse.quote(PAPER_FIELDS, safe=","))
        return self._get_json(url)

    def _citations(self, paper_id: str, limit: int) -> List[Dict[str, Any]]:
        url = "%s/paper/%s/citations?fields=%s&limit=%d" % (
            GRAPH_BASE, urllib.parse.quote(paper_id, safe=":"),
            urllib.parse.quote(CITATION_FIELDS, safe=","), limit)
        data = self._get_json(url)
        rows = data.get("data")
        if not isinstance(rows, list):
            raise _HttpFailure("invalid_json")
        out: List[Dict[str, Any]] = []
        for entry in rows[:limit]:
            row = _citing_row(entry)
            if row is not None:
                out.append(row)
        return out

    def _recommend(self, paper_id: str, limit: int) -> List[Dict[str, Any]]:
        url = "%s/papers/forpaper/%s?fields=%s&limit=%d" % (
            RECOMMENDATIONS_BASE, urllib.parse.quote(paper_id, safe=":"),
            urllib.parse.quote(RECOMMENDATION_FIELDS, safe=","), limit)
        data = self._get_json(url)
        rows = data.get("recommendedPapers")
        if not isinstance(rows, list):
            raise _HttpFailure("invalid_json")
        return [_paper_row(row) for row in rows[:limit] if isinstance(row, dict)]

    # ── cache ───────────────────────────────────────────────────────────
    def _read_cache(self) -> Dict[str, Any]:
        if self.cache_path is None:
            return {}
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _cache_key(self, paper_id: str, max_citing: int,
                   max_recommendations: int) -> str:
        return "%s|c%d|r%d" % (paper_id, max_citing, max_recommendations)

    def _cached(self, key: str) -> Optional[Dict[str, Any]]:
        entry = self._read_cache().get(key)
        if not isinstance(entry, dict):
            return None
        try:
            at = float(entry.get("at") or 0)
        except (TypeError, ValueError):
            return None
        if self.cache_ttl and time.time() - at > self.cache_ttl:
            return None
        record = entry.get("record")
        return record if isinstance(record, dict) else None

    def _write_cache(self, key: str, record: Dict[str, Any]) -> None:
        if self.cache_path is None:
            return
        # Only a complete answer is an answer. A partial graph or a transport
        # failure is retryable, so it is not frozen for a week.
        if not (record.get("status") == OK
                and record.get("citing_status") == OK
                and record.get("recommendation_status") == OK):
            return
        data = self._read_cache()
        data[key] = {"at": time.time(), "record": record}
        if len(data) > CACHE_MAX_ENTRIES:
            ordered = sorted(data.items(), key=lambda item: float(
                (item[1] or {}).get("at") or 0), reverse=True)[:CACHE_MAX_ENTRIES]
            data = dict(ordered)
        path = self.cache_path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".tmp.%d" % os.getpid())
            tmp.write_text(json.dumps(data, indent=1, sort_keys=True),
                           encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            pass  # a cache that cannot be written is not a failed read

    # ── public ──────────────────────────────────────────────────────────
    def citation_graph(self, value: Any, max_citing: int = MAX_CITING,
                       max_recommendations: int = MAX_RECOMMENDATIONS,
                       refresh: bool = False) -> Dict[str, Any]:
        """Read one paper's graph. Never raises for a network outcome."""
        paper_id = normalize_paper_id(value)
        citing = max(1, min(int(max_citing), MAX_CITING))
        recommendations = max(1, min(int(max_recommendations), MAX_RECOMMENDATIONS))
        key = self._cache_key(paper_id, citing, recommendations)
        if not refresh:
            cached = self._cached(key)
            if cached is not None:
                return dict(cached, cached=True)
        record = self._read_uncached(paper_id, citing, recommendations)
        record["cached"] = False
        self._write_cache(key, record)
        return record

    def _read_uncached(self, paper_id: str, max_citing: int,
                       max_recommendations: int) -> Dict[str, Any]:
        graph = CitationGraph(paper_id=paper_id, fetched_at=time.time())
        try:
            raw = self._paper(paper_id)
        except _HttpFailure as exc:
            graph.reason = exc.reason
            return graph.as_dict()
        graph.status = OK
        graph.reason = ""
        graph.paper = _paper_row(raw)
        graph.sources.append("semantic_scholar")
        try:
            graph.citing_contexts = self._citations(paper_id, max_citing)
            graph.citing_status = OK
            graph.citing_reason = ""
        except _HttpFailure as exc:
            graph.citing_reason = exc.reason
            graph.citing_contexts = []
        try:
            graph.recommendations = self._recommend(paper_id, max_recommendations)
            graph.recommendation_status = OK
            graph.recommendation_reason = ""
        except _HttpFailure as exc:
            graph.recommendation_reason = exc.reason
            graph.recommendations = []
        return graph.as_dict()


def cache_path_for(config: Optional[Dict[str, Any]]) -> Path:
    """`<references.dir>/s2_cache.json` for the configured shelf."""
    block = ((config or {}).get("references") or {})
    root = Path(str(block.get("dir") or "references"))
    return root / CACHE_NAME


def citation_graph(value: Any, config: Optional[Dict[str, Any]] = None,
                   max_citing: int = MAX_CITING,
                   max_recommendations: int = MAX_RECOMMENDATIONS,
                   refresh: bool = False, opener: Any = None) -> Dict[str, Any]:
    """Read a graph with the repository's configuration. The route's entry point."""
    client = SemanticScholarClient(
        cache_path=cache_path_for(config), api_key=api_key_from_config(config),
        opener=opener)
    return client.citation_graph(value, max_citing=max_citing,
                                 max_recommendations=max_recommendations,
                                 refresh=refresh)


# ── the artifact a report's claim map is enriched from (GAP-CITE-05/11) ─────

GRAPH_NAME = "citation_graph.json"
GRAPH_SCHEMA_VERSION = 1
MAX_GRAPH_PAPERS = 5


def source_identifier(record: Any) -> str:
    """The identifier a record can be looked up by, or `""`.

    A `SourceRecord`, or the dict the session stores, is accepted. The record's
    `id` is preferred, then its identifier map, then its reference list: only
    an address the client's own normaliser accepts is used, so a record with no
    citable identifier is skipped rather than guessed at.
    """
    if isinstance(record, dict):
        candidates = [record.get("id")] + list(
            (record.get("identifiers") or {}).values())
    else:
        candidates = [getattr(record, "id", "")] + list(
            (getattr(record, "identifiers", None) or {}).values())
    for candidate in candidates:
        try:
            return normalize_paper_id(candidate)
        except (S2Error, TypeError):
            continue
    return ""


def citation_graph_for_records(records: Any, config: Optional[Dict[str, Any]] = None,
                               max_papers: int = MAX_GRAPH_PAPERS,
                               opener: Any = None) -> Dict[str, Any]:
    """A bounded graph document for the identifiers a run actually cited.

    One entry per source, keyed by the record's own `id` so the report can look
    it up without re-normalising. A record with no citable identifier is listed
    in `skipped` with its reason; a provider failure is stored as an
    `unavailable` entry for that source, never raised. Bounded to five sources
    and to the client's own citation/recommendation ceilings.
    """
    limit = max(1, min(int(max_papers), MAX_GRAPH_PAPERS))
    client = SemanticScholarClient(
        cache_path=cache_path_for(config), api_key=api_key_from_config(config),
        opener=opener)
    papers: Dict[str, Any] = {}
    skipped: List[Dict[str, str]] = []
    seen: set = set()
    for record in records or []:
        if len(papers) >= limit:
            break
        source_id = (record.get("id") if isinstance(record, dict)
                     else getattr(record, "id", "")) or ""
        source_id = str(source_id)
        if not source_id or source_id in seen:
            continue
        seen.add(source_id)
        address = source_identifier(record)
        if not address:
            skipped.append({"source_id": source_id,
                            "reason": "no_citable_identifier"})
            continue
        try:
            papers[source_id] = client.citation_graph(address)
        except S2Error:
            skipped.append({"source_id": source_id, "reason": "invalid_identifier"})
        except Exception as exc:  # noqa: BLE001 - one source never fails the pass
            papers[source_id] = {
                "schema_version": 1, "status": UNAVAILABLE,
                "reason": "client_error:%s" % type(exc).__name__,
                "paper": None, "citing_status": UNAVAILABLE,
                "citing_reason": "", "citing_contexts": [],
                "recommendation_status": UNAVAILABLE,
                "recommendation_reason": "", "recommendations": [],
                "provider": "semantic_scholar", "sources": [],
                "cached": False, "fetched_at": time.time()}
    return {"schema_version": GRAPH_SCHEMA_VERSION,
            "generated_at": time.time(),
            "provider": "semantic_scholar",
            "max_papers": limit,
            "papers": papers,
            "skipped": skipped}


def write_citation_graph(task_dir: Path | str, document: Dict[str, Any]) -> Path:
    """Write the graph document beside a task, atomically.

    This is the one write in this module and it writes a cache artifact, not a
    shelf item or a report. The report writer reads it back by name.
    """
    path = Path(task_dir) / GRAPH_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp.%d" % os.getpid())
    tmp.write_text(json.dumps(document, indent=2, sort_keys=True),
                   encoding="utf-8")
    os.replace(tmp, path)
    return path
