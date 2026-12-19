#!/usr/bin/env python3
"""The optional Semantic Scholar search adapter (GAP-CITE-03).

Semantic Scholar is wired into the `academic` source type as an **optional**
adapter, not a required one: `adverge/retrieval/source_types.py` maps
`academic -> (openalex, crossref, semantic_scholar)`, the registry loads it only
when its precision block is enabled, and a run whose configuration does not
enable it behaves exactly as it did before this adapter existed. The academic
type still answers from OpenAlex and Crossref, so the selection is never
unavailable merely because Semantic Scholar is not configured.

The adapter searches the public Academic Graph `/paper/search` endpoint. A
`SEMANTIC_SCHOLAR_API_KEY` in the environment is sent as `x-api-key` when
present (the public endpoint answers without one, more slowly); the key is read
at call time and never stored. The citation-graph and recommendations reads live
in `adverge/references/s2_client.py`, which is also what the claim map's
literature side is populated from.

Every record is mapped from fields the API sent: a missing abstract is `""`, a
missing citation count is `None` (never `0`), a missing author name is dropped
and a record with no DOI/PMID/arXiv id and no paperId is skipped rather than
invented. The shared `HttpAdapter` already bounds the body, the redirects, the
pages, the retries and the typed verdicts; this module adds no second transport.
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Dict, List, Optional

from .adapters import HttpAdapter, detect_injection
from .contract import SourceRecord

API_KEY_ENV = "SEMANTIC_SCHOLAR_API_KEY"
SEARCH_FIELDS = ("paperId,title,abstract,year,venue,citationCount,"
                 "influentialCitationCount,externalIds,url,authors,"
                 "publicationTypes,isOpenAccess")
MAX_TITLE = 300
MAX_ABSTRACT = 20000
MAX_AUTHORS = 20


def _text(value, limit: int) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _http_url(value) -> str:
    text = str(value or "").strip()
    if not text or not re.match(r"^https?://[^\s]+$", text):
        return ""
    return text[:600]


def _count(value) -> Optional[int]:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _names(values) -> List[str]:
    out: List[str] = []
    for value in values or []:
        if isinstance(value, dict):
            name = _text(value.get("name"), 120)
        else:
            name = _text(value, 120)
        if name and name not in out:
            out.append(name)
    return out[:MAX_AUTHORS]


def _external_ids(value) -> Dict[str, str]:
    if not isinstance(value, dict):
        return {}
    out: Dict[str, str] = {}
    for key, item in value.items():
        name = str(key or "").strip().lower()
        text = _text(item, 200)
        if name and text:
            out[name] = text
    return out


class SemanticScholarAdapter(HttpAdapter):
    """`/paper/search` over the shared HTTP base. Optional by configuration."""

    id = "semantic_scholar"
    base = "https://api.semanticscholar.org/graph/v1"
    rps = 1.0
    cursor_param = "offset"
    default_results = 10
    hard_results_cap = 100

    def _auth_headers(self) -> Dict[str, str]:
        """The optional key is the provider's own header, read at call time."""
        key = str(os.environ.get(API_KEY_ENV) or "").strip()
        return {"x-api-key": key} if key else {}

    def path(self, params: Dict) -> str:
        return "/paper/search"

    def _params(self, query: str) -> Dict[str, str]:
        params = {"query": query,
                  "limit": str(min(100, self.max_results)),
                  "fields": SEARCH_FIELDS}
        if self.block.get("year"):
            params["year"] = str(self.block["year"])
        if self.block.get("fields_of_study"):
            params["fieldsOfStudy"] = ",".join(
                str(f) for f in self.block["fields_of_study"])
        return params

    def _next_cursor(self, body: bytes) -> str:
        data = json.loads(body.decode() or "{}")
        return str(data.get("next") or "")

    def parse(self, body: bytes) -> List[SourceRecord]:
        data = json.loads(body.decode() or "{}")
        rows = data.get("data")
        if not isinstance(rows, list):
            raise ValueError("semantic scholar body has no data list")
        out: List[SourceRecord] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            title = _text(row.get("title"), MAX_TITLE)
            abstract = _text(row.get("abstract"), MAX_ABSTRACT)
            if not title and not abstract:
                # A hit with no title and no abstract is not a source a report
                # can quote; skipping it is honest, inventing one is not.
                continue
            identifiers = _external_ids(row.get("externalIds"))
            doi = identifiers.get("doi", "")
            pmid = identifiers.get("pubmed", "")
            arxiv = identifiers.get("arxiv", "")
            if doi:
                record_id = "doi:" + doi
            elif pmid:
                record_id = "pmid:" + pmid
            elif arxiv:
                record_id = "arxiv:" + arxiv
            elif row.get("paperId"):
                record_id = "s2:" + _text(row.get("paperId"), 60)
            else:
                continue
            url = _http_url(row.get("url"))
            out.append(SourceRecord(
                id=record_id,
                title=title,
                url=url,
                retrieved_by=self.id,
                retrieved_at=time.time(),
                verdict="ok",
                verdict_reason="",
                authority=None,
                rerank=None,
                citation_count=_count(row.get("citationCount")),
                authors=_names(row.get("authors")),
                evidence_level=0,
                # A preprint indexed under arXiv is marked as one; the API's
                # `isOpenAccess` says access, not peer review, so peer_reviewed
                # stays unknown rather than being inferred from it.
                preprint=bool(arxiv and not doi),
                peer_reviewed=None,
                text=abstract,
                sections={"abstract": abstract} if abstract else {},
                identifiers=identifiers,
                kind="paper",
                source_url=url,
                injection_suspected=detect_injection(abstract),
            ))
        return out
