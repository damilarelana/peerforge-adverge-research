#!/usr/bin/env python3
"""DOI -> open-access resolver for the research workbench (GAP-CITE-08).

A DOI is the one identifier a paper always has; a readable copy is the thing a
researcher usually does not. This module answers both from the two keyless-or-
simple services that publish the mapping:

* **Crossref** (`api.crossref.org/works/<doi>`) for the metadata — title,
  authors, year, container, publisher, type, landing URL.
* **Unpaywall** (`api.unpaywall.org/v2/<doi>?email=...`) for the best legal
  open-access location. Unpaywall requires an email address; without one its
  endpoint cannot be called at all.

Three rules it will not bend:

1. **Never fabricate a URL.** The only links returned are fields the services
   sent back (`URL` from Crossref, `best_oa_location.*` from Unpaywall). There
   is no guessed `https://doi.org/...` for a paper whose location is unknown,
   and no "probably on the publisher site" fallback. An absent link is
   `unavailable`, with the reason.
2. **Unavailable is a record, not an exception.** A missing email, an unknown
   DOI, a 404 from one service, a timeout — each returns the same bounded shape
   with `status` and a machine-readable `reason`. A route can render it; a
   caller never has to wrap this in try/except to keep a page alive.
3. **A cache is a courtesy, not a source.** Answers are cached (found and
   no-OA) for a bounded time beside the shelf; a cache read that cannot be
   parsed is ignored. Network failures and missing configuration are *not*
   cached, so fixing the email or the network makes the next call work.

Nothing here imports a web framework, a model, or the retrieval loop. It is
read-only and standard-library only, like the rest of `adverge/references/`.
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
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

CROSSREF_BASE = "https://api.crossref.org/works/"
UNPAYWALL_BASE = "https://api.unpaywall.org/v2/"
CACHE_NAME = "doi_cache.json"
CACHE_TTL_SECONDS = 7 * 24 * 3600
TIMEOUT_SECONDS = 8.0
MAX_BYTES = 512 * 1024
MAX_AUTHORS = 6
MAX_TEXT = 300
EMAIL_ENV = ("UNPAYWALL_EMAIL", "PEERFORGE_UNPAYWALL_EMAIL")
USER_AGENT = "PeerForgeAdverge/1.0 (+doi-resolver)"

#: Terminal outcomes. `found` carries an OA URL; `no_oa` carries Crossref
#: metadata and says the open-access services know of no legal copy; every
#: other outcome is `unavailable` with a reason that names what to fix.
FOUND = "found"
NO_OA = "no_oa"
UNAVAILABLE = "unavailable"

# Reasons that mean "try again once the operator fixes something", so they are
# never written to the cache as if they were an answer about the DOI.
UNCACHED_REASONS = frozenset({
    "unpaywall_email_unset", "network_error", "http_error",
    "provider_unavailable", "invalid_preferences",
})

_DOI = re.compile(r"^10\.\d{4,9}/\S+$")


class DoiError(ValueError):
    """A DOI that cannot be resolved *as an identifier*. Never a network fact."""


def normalize_doi(value: Any) -> str:
    """`10.1056/NEJMoa2032183` from a DOI or any common way of writing one.

    Accepts the bare DOI, `doi:...`, `https://doi.org/...` and
    `http://dx.doi.org/...`; rejects anything that is not a DOI-shaped string.
    The identifier is lower-cased for lookup (DOIs are case-insensitive) but the
    caller's spelling is preserved in the record's `doi` field.
    """
    raw = str(value or "").strip()
    if not raw:
        raise DoiError("a DOI is required")
    for prefix in ("https://doi.org/", "http://doi.org/",
                   "https://dx.doi.org/", "http://dx.doi.org/"):
        if raw.lower().startswith(prefix):
            raw = raw[len(prefix):]
            break
    if raw.lower().startswith("doi:"):
        raw = raw[4:]
    raw = urllib.parse.unquote(raw).strip().strip("/")
    if len(raw) > 300 or not _DOI.match(raw):
        raise DoiError("not a DOI: %r" % (str(value or "")[:80],))
    return raw


def email_from_config(config: Optional[Dict[str, Any]]) -> str:
    """The Unpaywall contact address: configuration first, environment second.

    The configuration key is `references.unpaywall_email`; the environment
    variables are named in `EMAIL_ENV`. An absent address is not an error in the
    configuration loader's terms — it makes the OA half `unavailable`, with the
    reason, while the Crossref metadata half can still run.
    """
    block = ((config or {}).get("references") or {})
    value = str(block.get("unpaywall_email") or "").strip()
    if value:
        return value
    for name in EMAIL_ENV:
        env_value = str(os.environ.get(name) or "").strip()
        if env_value:
            return env_value
    return ""


@dataclass
class Resolution:
    """One bounded DOI answer. Every non-`status` field is best-effort."""

    doi: str
    status: str = UNAVAILABLE
    reason: str = ""
    title: str = ""
    authors: List[str] = field(default_factory=list)
    year: Optional[int] = None
    container: str = ""
    publisher: str = ""
    kind: str = ""
    url: str = ""
    oa_url: str = ""
    oa_host: str = ""
    oa_version: str = ""
    license: str = ""
    sources: List[str] = field(default_factory=list)
    cached: bool = False
    fetched_at: float = 0.0

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @property
    def has_oa(self) -> bool:
        return bool(self.oa_url)


def _bounded(value: Any, limit: int = MAX_TEXT) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _http_url(value: Any) -> str:
    """A URL only when it is already a well-formed http(s) URL.

    This is the "never fabricates a URL" gate for provider output: a field that
    is empty, relative, or a non-http scheme becomes `""` rather than being
    turned into a link the resolver invented.
    """
    text = str(value or "").strip()
    if not text:
        return ""
    parsed = urllib.parse.urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return text[:600]


class _HttpFailure(RuntimeError):
    def __init__(self, reason: str, status: int = 0):
        super().__init__(reason)
        self.reason = reason
        self.status = int(status or 0)


class DoiResolver:
    """Crossref metadata + Unpaywall OA location, cached, fail-closed.

    `opener` is any object with `.open(request, timeout=...) -> response`; the
    default is a stdlib opener. Tests pass a fake so the four outcomes (found,
    no-OA, unknown DOI, network error) are exercised without a socket.
    """

    def __init__(self, cache_path: Optional[Path | str] = None, email: str = "",
                 timeout: float = TIMEOUT_SECONDS, opener: Any = None,
                 cache_ttl: float = CACHE_TTL_SECONDS,
                 user_agent: str = USER_AGENT):
        self.cache_path = Path(cache_path) if cache_path else None
        self.email = str(email or "").strip()
        self.timeout = max(1.0, float(timeout))
        self.opener = opener if opener is not None else urllib.request.build_opener()
        self.cache_ttl = max(0.0, float(cache_ttl))
        self.user_agent = user_agent

    # ── transport ───────────────────────────────────────────────────────
    def _get_json(self, url: str) -> Dict[str, Any]:
        request = urllib.request.Request(url, headers={
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        })
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                status = int(getattr(response, "status", 200) or 200)
                raw = response.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as exc:
            raise _HttpFailure("http_error:%s" % getattr(exc, "code", 0),
                               getattr(exc, "code", 0)) from exc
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

    def _crossref(self, doi: str) -> Dict[str, Any]:
        url = CROSSREF_BASE + urllib.parse.quote(doi, safe="")
        data = self._get_json(url)
        message = data.get("message")
        if not isinstance(message, dict):
            raise _HttpFailure("invalid_json")
        return message

    def _unpaywall(self, doi: str) -> Dict[str, Any]:
        query = urllib.parse.urlencode({"email": self.email})
        url = UNPAYWALL_BASE + urllib.parse.quote(doi, safe="") + "?" + query
        return self._get_json(url)

    # ── cache ───────────────────────────────────────────────────────────
    def _read_cache(self) -> Dict[str, Any]:
        if self.cache_path is None:
            return {}
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _cached(self, doi: str) -> Optional[Dict[str, Any]]:
        data = self._read_cache()
        entry = data.get(doi.lower())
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

    def _write_cache(self, doi: str, record: Dict[str, Any]) -> None:
        if self.cache_path is None or record.get("status") not in (FOUND, NO_OA):
            return
        data = self._read_cache()
        data[doi.lower()] = {"at": time.time(), "record": record}
        # Bound the file: a resolver used for years must not grow forever.
        if len(data) > 2000:
            ordered = sorted(data.items(), key=lambda item: float(
                (item[1] or {}).get("at") or 0), reverse=True)[:2000]
            data = dict(ordered)
        path = self.cache_path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".tmp.%d" % os.getpid())
            tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            pass  # a cache that cannot be written is not a failed resolution

    # ── public ──────────────────────────────────────────────────────────
    def resolve(self, value: Any, refresh: bool = False) -> Dict[str, Any]:
        """Resolve one DOI. Never raises for a network/configuration outcome."""
        doi = normalize_doi(value)
        if not refresh:
            cached = self._cached(doi)
            if cached is not None:
                return dict(cached, cached=True)
        record = self._resolve_uncached(doi)
        record["cached"] = False
        self._write_cache(doi, record)
        return record

    def _resolve_uncached(self, doi: str) -> Dict[str, Any]:
        record = Resolution(doi=doi, fetched_at=time.time())
        try:
            message = self._crossref(doi)
        except _HttpFailure as exc:
            record.reason = ("unknown_doi" if exc.status == 404
                             else (exc.reason if exc.reason != "http_error:0"
                                   else "provider_unavailable"))
            return record.as_dict()
        record.sources.append("crossref")
        self._fill_metadata(record, message)

        if not self.email:
            record.reason = "unpaywall_email_unset"
            return record.as_dict()

        try:
            unpaywall = self._unpaywall(doi)
        except _HttpFailure as exc:
            # Unpaywall 404 means "not in its index", not "bad DOI": the
            # metadata is real and the OA half is simply unknown.
            record.reason = ("unpaywall_not_indexed" if exc.status == 404
                             else exc.reason)
            return record.as_dict()
        record.sources.append("unpaywall")
        location = unpaywall.get("best_oa_location")
        if not isinstance(location, dict):
            record.status = NO_OA
            record.reason = "no_open_access_location"
            return record.as_dict()
        oa_url = _http_url(location.get("url")) or \
            _http_url(location.get("url_for_pdf")) or \
            _http_url(location.get("url_for_landing_page"))
        if not oa_url:
            record.status = NO_OA
            record.reason = "no_open_access_location"
            return record.as_dict()
        record.status = FOUND
        record.reason = ""
        record.oa_url = oa_url
        record.oa_host = _bounded(location.get("host_type"), 40)
        record.oa_version = _bounded(location.get("version"), 40)
        record.license = _bounded(location.get("license"), 60) or record.license
        return record.as_dict()

    @staticmethod
    def _fill_metadata(record: Resolution, message: Dict[str, Any]) -> None:
        titles = message.get("title")
        if isinstance(titles, list) and titles:
            record.title = _bounded(titles[0])
        authors: List[str] = []
        for author in (message.get("author") or [])[:MAX_AUTHORS]:
            if not isinstance(author, dict):
                continue
            name = " ".join(part for part in (
                _bounded(author.get("given"), 80),
                _bounded(author.get("family"), 80)) if part).strip()
            if name:
                authors.append(name)
        record.authors = authors
        record.year = _year_of(message)
        container = message.get("container-title")
        if isinstance(container, list) and container:
            record.container = _bounded(container[0], 200)
        record.publisher = _bounded(message.get("publisher"), 200)
        record.kind = _bounded(message.get("type"), 60)
        record.url = _http_url(message.get("URL"))


def _year_of(message: Dict[str, Any]) -> Optional[int]:
    for key in ("issued", "published", "published-print", "published-online",
                "created"):
        block = message.get(key)
        if not isinstance(block, dict):
            continue
        parts = block.get("date-parts")
        if not isinstance(parts, list) or not parts or not isinstance(parts[0], list):
            continue
        try:
            year = int(parts[0][0])
        except (TypeError, ValueError, IndexError):
            continue
        if 1500 <= year <= 2200:
            return year
    return None


def cache_path_for(config: Optional[Dict[str, Any]]) -> Path:
    """`<references.dir>/doi_cache.json` for the configured shelf."""
    block = ((config or {}).get("references") or {})
    root = Path(str(block.get("dir") or "references"))
    return root / CACHE_NAME


def resolve_doi(doi: Any, config: Optional[Dict[str, Any]] = None,
                refresh: bool = False, opener: Any = None) -> Dict[str, Any]:
    """Resolve a DOI with the repository's configuration. The route's entry point."""
    resolver = DoiResolver(cache_path=cache_path_for(config),
                           email=email_from_config(config), opener=opener)
    return resolver.resolve(doi, refresh=refresh)
