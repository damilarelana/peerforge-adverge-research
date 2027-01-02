"""Reference metadata lookup and deterministic field comparison.

Crossref and OpenAlex are queried with plain urllib against fixed API hosts.
Every network failure is a named record, not an exception, and an offline or
unavailable lookup yields ``UNVERIFIED`` rather than falsely claiming that a
reference does not exist. Field comparison is deterministic; a caller may
supply a candidate list from a fake lookup in tests.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from .schemas import CITATION_VERDICTS, MATCH_FIELDS

CROSSREF_BASE = "https://api.crossref.org"
OPENALEX_BASE = "https://api.openalex.org"
TIMEOUT_S = 8.0
MAX_BYTES = 2 * 1024 * 1024
USER_AGENT = "PeerForgeAdvergeLiterature/1.0 (+citation-audit)"
OFFLINE_REASONS = {"offline", "network", "http_timeout", "config_error"}

_STOP = frozenset("""a an and are as at be been by for from has have in is it its
of on or that the their there these this to was were which with without we you
they he she our your not no also than then so such can could may might""".split())


class MetadataError(RuntimeError):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def _token(text: Any) -> List[str]:
    return [word for word in re.findall(r"[a-z0-9]+", str(text or "").lower())
            if len(word) >= 2 and word not in _STOP]


def _token_set(text: Any) -> set:
    return set(_token(text))


_INITIALS_RE = re.compile(r"^(?:[A-Z]\.?){1,4}$")


def _surname(name: Any) -> str:
    text = re.sub(r"\s+", " ", str(name or "")).strip()
    if not text:
        return ""
    if "," in text:
        return text.split(",", 1)[0].strip(" .").lower()
    parts = [part for part in re.split(r"\s+", text) if part]
    # "Boiko DA", "Wang Q." and "Navarro-Vázquez A." put initials after the
    # surname without a comma; they are not the surname.
    while parts and (parts[-1].lower() in ("et", "al", "al.")
                     or _INITIALS_RE.match(parts[-1])):
        parts.pop()
    return parts[-1].strip(" .").lower() if parts else ""


def _norm_venue(value: Any) -> str:
    text = str(value or "").lower()
    text = re.sub(r"&", " and ", text)
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_doi(value: Any) -> str:
    text = str(value or "").strip()
    for prefix in ("https://doi.org/", "http://doi.org/",
                   "https://dx.doi.org/", "http://dx.doi.org/", "doi:"):
        if text.lower().startswith(prefix):
            text = text[len(prefix):]
            break
    return text.strip().strip("/").lower()


def _normal_pages(value: Any) -> str:
    return re.sub(r"[\s–—\-]+", "-", str(value or "").strip().lower()).strip("-")


def _year_of(value: Any) -> Optional[int]:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 1000 <= number <= 9999 else None


def _crossref_candidate(item: Mapping[str, Any]) -> Dict[str, Any]:
    issued = (item.get("issued") or item.get("published-print") or
              item.get("published-online") or {})
    parts = (issued.get("date-parts") or [[None]])[0] if isinstance(issued, Mapping) else [None]
    year = _year_of(parts[0] if parts else None)
    authors: List[str] = []
    for author in item.get("author") or []:
        if not isinstance(author, Mapping):
            continue
        given = str(author.get("given") or "").strip()
        family = str(author.get("family") or author.get("name") or "").strip()
        if family:
            authors.append((family + (", " + given if given else "")).strip())
    titles = item.get("title") or []
    title = str(titles[0] if isinstance(titles, list) and titles else (titles or "")).strip()
    venues = item.get("container-title") or []
    venue = str(venues[0] if isinstance(venues, list) and venues else (venues or "")).strip()
    pages = str(item.get("page") or "").strip()
    if not pages:
        article_number = item.get("article-number")
        if isinstance(article_number, list):
            article_number = article_number[0] if article_number else ""
        pages = str(article_number or "").strip()
    doi = str(item.get("DOI") or "").strip()
    oa_url = ""
    for link in item.get("link") or []:
        if not isinstance(link, Mapping):
            continue
        url = str(link.get("URL") or "").strip()
        if url and (str(link.get("content-type") or "").lower() in ("application/pdf", "unspecified")
                    or url.lower().endswith(".pdf")):
            oa_url = url
            break
    return {
        "source": "crossref",
        "source_id": "doi:" + doi if doi else "",
        "doi": doi,
        "title": title,
        "authors": authors,
        "year": year,
        "venue": venue,
        "volume": str(item.get("volume") or ""),
        "pages": pages,
        "url": ("https://doi.org/" + doi) if doi else str(item.get("URL") or ""),
        "oa_url": oa_url,
        "type": str(item.get("type") or ""),
    }


def _openalex_candidate(item: Mapping[str, Any]) -> Dict[str, Any]:
    authors: List[str] = []
    for author in item.get("authorships") or []:
        if not isinstance(author, Mapping):
            continue
        name = str((author.get("author") or {}).get("display_name") or "").strip()
        if name:
            authors.append(name)
    location = item.get("primary_location") or {}
    source = (location.get("source") or {}) if isinstance(location, Mapping) else {}
    venue = str(source.get("display_name") or source.get("host_organization_name") or "").strip()
    biblio = item.get("biblio") or {}
    first = str(biblio.get("first_page") or "").strip()
    last = str(biblio.get("last_page") or "").strip()
    pages = (first + ("-" + last if last and last != first else "")) if first else ""
    doi = str(item.get("doi") or "").strip()
    oa = item.get("best_oa_location") or {}
    oa_url = ""
    for holder in (oa, location):
        if isinstance(holder, Mapping):
            candidate = str(holder.get("pdf_url") or holder.get("landing_page_url") or "").strip()
            if candidate and candidate.lower().endswith(".pdf"):
                oa_url = candidate
                break
    if not oa_url:
        open_access = item.get("open_access") or {}
        if isinstance(open_access, Mapping):
            candidate = str(open_access.get("oa_url") or "").strip()
            if candidate.lower().endswith(".pdf"):
                oa_url = candidate
    return {
        "source": "openalex",
        "source_id": str(item.get("id") or ""),
        "doi": doi.replace("https://doi.org/", "").strip().lower(),
        "title": str(item.get("display_name") or item.get("title") or "").strip(),
        "authors": authors,
        "year": _year_of(item.get("publication_year")),
        "venue": venue,
        "volume": str(biblio.get("volume") or ""),
        "pages": pages,
        "url": str(item.get("id") or item.get("doi") or ""),
        "oa_url": oa_url,
        "type": str(item.get("type") or ""),
    }


def _is_public_host(host: str) -> bool:
    if not host:
        return False
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(str(info[4][0]))
        except ValueError:
            return False
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


class MetadataClient:
    """Crossref/OpenAlex lookup with bounded network behavior."""

    def __init__(self, *, timeout: float = TIMEOUT_S, mailto: str = "",
                 crossref: bool = True, openalex: bool = True,
                 delay: float = 0.0):
        self.timeout = float(timeout)
        self.mailto = (mailto or os.environ.get("OPENALEX_MAILTO")
                       or os.environ.get("CROSSREF_MAILTO") or "").strip()
        self.crossref = crossref
        self.openalex = openalex
        self.delay = max(0.0, float(delay))

    def _get_json(self, url: str) -> Dict[str, Any]:
        headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
        request = urllib.request.Request(url, headers=headers)
        if self.delay:
            time.sleep(self.delay)
        attempts = 3
        for attempt in range(1, attempts + 1):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    raw = response.read(MAX_BYTES + 1)
                    if len(raw) > MAX_BYTES:
                        raise MetadataError("too_large", "metadata response exceeded limit")
                    data = json.loads(raw.decode("utf-8", errors="replace"))
                break
            except urllib.error.HTTPError as exc:
                if attempt < attempts and exc.code in (429, 500, 502, 503, 504):
                    time.sleep(0.5 * attempt)
                    continue
                raise MetadataError("http_%d" % exc.code, "HTTP %d" % exc.code) from exc
            except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as exc:
                if attempt < attempts:
                    time.sleep(0.5 * attempt)
                    continue
                raise MetadataError("network", str(getattr(exc, "reason", exc))) from exc
            except ValueError as exc:
                raise MetadataError("malformed", str(exc)) from exc
        if not isinstance(data, dict):
            raise MetadataError("malformed", "response was not an object")
        return data

    def _query(self, url: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        try:
            return self._get_json(url), None
        except MetadataError as exc:
            return None, exc.code

    def lookup_doi(self, doi: str) -> Tuple[List[Dict[str, Any]], List[str]]:
        normalized = normalize_doi(doi)
        if not normalized:
            return [], ["missing_doi"]
        candidates: List[Dict[str, Any]] = []
        errors: List[str] = []
        if self.crossref:
            url = CROSSREF_BASE + "/works/" + urllib.parse.quote(normalized, safe="/")
            data, error = self._query(url)
            if data and isinstance(data.get("message"), Mapping):
                candidates.append(_crossref_candidate(data["message"]))
            elif error and error != "http_404":
                errors.append("crossref:" + error)
        if self.openalex:
            params = {"filter": "doi:" + normalized, "per-page": "2"}
            if self.mailto:
                params["mailto"] = self.mailto
            url = OPENALEX_BASE + "/works?" + urllib.parse.urlencode(params)
            data, error = self._query(url)
            if data:
                for item in data.get("results") or []:
                    if isinstance(item, Mapping):
                        candidates.append(_openalex_candidate(item))
            elif error and error != "http_404":
                errors.append("openalex:" + error)
        return _dedupe_candidates(candidates), errors

    def search_title(self, title: str, *, rows: int = 10) -> Tuple[List[Dict[str, Any]], List[str]]:
        query = re.sub(r"\s+", " ", str(title or "")).strip()
        if len(query) < 4:
            return [], ["missing_title"]
        candidates: List[Dict[str, Any]] = []
        errors: List[str] = []
        if self.crossref:
            params = {"query.bibliographic": query, "rows": str(max(1, min(rows, 10)))}
            if self.mailto:
                params["mailto"] = self.mailto
            url = CROSSREF_BASE + "/works?" + urllib.parse.urlencode(params)
            data, error = self._query(url)
            if data:
                message = data.get("message") or {}
                for item in message.get("items") or []:
                    if isinstance(item, Mapping):
                        candidates.append(_crossref_candidate(item))
            elif error and error != "http_404":
                errors.append("crossref:" + error)
        if self.openalex:
            params = {"search": query, "per-page": str(max(1, min(rows, 10)))}
            if self.mailto:
                params["mailto"] = self.mailto
            url = OPENALEX_BASE + "/works?" + urllib.parse.urlencode(params)
            data, error = self._query(url)
            if data:
                for item in data.get("results") or []:
                    if isinstance(item, Mapping):
                        candidates.append(_openalex_candidate(item))
            elif error and error != "http_404":
                errors.append("openalex:" + error)
        return _dedupe_candidates(candidates), errors

    def lookup_reference(self, reference: Mapping[str, Any]) -> Dict[str, Any]:
        """Return {'candidates', 'errors', 'looked_up'} for one reference."""
        doi = str(reference.get("doi") or "").strip()
        title = str(reference.get("title") or "").strip()
        candidates: List[Dict[str, Any]] = []
        errors: List[str] = []
        if doi:
            found, doi_errors = self.lookup_doi(doi)
            candidates.extend(found)
            errors.extend(doi_errors)
        # A DOI can resolve to an unrelated work (for example a hallucinated DOI
        # or a transposed digit).  Search by title whenever the DOI-resolved
        # candidates do not actually match the cited title, not only when the
        # DOI lookup returned nothing.
        title_matched = any(
            compare_reference(reference, candidate)[0].get("title") == "yes"
            for candidate in candidates)
        if title and not title_matched:
            searched, search_errors = self.search_title(title)
            candidates.extend(searched)
            errors.extend(search_errors)
        return {"candidates": _dedupe_candidates(candidates),
                "errors": sorted(set(errors)),
                "looked_up": bool(doi or title),
                "offline": not (self.crossref or self.openalex)}


def _candidate_key(candidate: Mapping[str, Any]) -> str:
    doi = normalize_doi(candidate.get("doi"))
    if doi:
        return "doi:" + doi
    return str(candidate.get("source") or "") + ":" + re.sub(
        r"\W+", "", str(candidate.get("title") or "").lower())[:80]


_NON_SCHOLARLY_TYPES = {"peer-review", "component"}
_NON_SCHOLARLY_TITLE_RE = re.compile(r"^(?:review for|decision letter for)\b", re.I)
_NON_SCHOLARLY_DOI_RE = re.compile(r"/(?:review|decision)\d+$", re.I)


def _is_nonscholarly_candidate(candidate: Mapping[str, Any]) -> bool:
    """Crossref returns peer reviews as DOIs that embed the reviewed title.

    Selecting one as the matched record would make a real citation look like a
    partial match with no venue or authors.  Reviews are evidence about the
    cited work, never the cited work itself.
    """
    if str(candidate.get("type") or "").strip().lower() in _NON_SCHOLARLY_TYPES:
        return True
    if _NON_SCHOLARLY_TITLE_RE.match(str(candidate.get("title") or "").strip()):
        return True
    return bool(_NON_SCHOLARLY_DOI_RE.search(str(candidate.get("doi") or "").strip()))


def _dedupe_candidates(candidates: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        if _is_nonscholarly_candidate(candidate):
            continue
        key = _candidate_key(candidate)
        if not key or key in seen:
            continue
        seen.add(key)
        row = dict(candidate)
        row["doi"] = normalize_doi(row.get("doi"))
        row["title"] = str(row.get("title") or "").strip()
        row["authors"] = [str(a) for a in (row.get("authors") or []) if str(a).strip()]
        row["year"] = _year_of(row.get("year"))
        for key_name in ("source", "source_id", "venue", "volume", "pages", "url", "oa_url", "type"):
            row[key_name] = str(row.get(key_name) or "").strip()
        out.append(row)
    return out


def compare_reference(reference: Mapping[str, Any],
                      candidate: Mapping[str, Any]) -> Tuple[Dict[str, str], List[str]]:
    """Return per-field ratings and human-readable discrepancy notes."""
    notes: List[str] = []
    ref_doi = normalize_doi(reference.get("doi"))
    cand_doi = normalize_doi(candidate.get("doi"))
    ref_title = str(reference.get("title") or "")
    cand_title = str(candidate.get("title") or "")
    ref_tokens, cand_tokens = _token_set(ref_title), _token_set(cand_title)
    if not ref_title.strip() or not cand_title.strip():
        title_rating = "n/a"
    else:
        overlap = len(ref_tokens & cand_tokens) / float(max(1, len(ref_tokens | cand_tokens)))
        if ref_tokens == cand_tokens or overlap >= 0.85 or (
                ref_tokens and (ref_tokens <= cand_tokens or cand_tokens <= ref_tokens)
                and overlap >= 0.7):
            title_rating = "yes"
        elif overlap >= 0.5:
            title_rating = "partial"
        else:
            title_rating = "no"
    ref_surnames = [_surname(author) for author in (reference.get("authors") or [])]
    cand_surnames = [_surname(author) for author in (candidate.get("authors") or [])]
    ref_surnames = [name for name in ref_surnames if name]
    cand_surnames = [name for name in cand_surnames if name]
    if not ref_surnames or not cand_surnames:
        authors_rating = "n/a"
    elif ref_surnames[0] == cand_surnames[0]:
        authors_rating = "yes"
    elif set(ref_surnames) & set(cand_surnames):
        authors_rating = "partial"
    else:
        authors_rating = "no"
    ref_year = reference.get("year")
    cand_year = candidate.get("year")
    if ref_year is None or cand_year is None:
        year_rating = "n/a"
    elif int(ref_year) == int(cand_year):
        year_rating = "yes"
    elif abs(int(ref_year) - int(cand_year)) == 1:
        year_rating = "partial"
    else:
        year_rating = "no"
    ref_venue, cand_venue = _norm_venue(reference.get("venue")), _norm_venue(candidate.get("venue"))
    if not ref_venue or not cand_venue:
        journal_rating = "n/a"
    else:
        ref_words, cand_words = set(ref_venue.split()), set(cand_venue.split())
        overlap = len(ref_words & cand_words) / float(max(1, len(ref_words | cand_words)))
        if ref_venue == cand_venue or ref_venue in cand_venue or cand_venue in ref_venue or overlap >= 0.75:
            journal_rating = "yes"
        elif overlap >= 0.35:
            journal_rating = "partial"
        else:
            journal_rating = "no"
    ref_pages, cand_pages = _normal_pages(reference.get("pages")), _normal_pages(candidate.get("pages"))
    if not ref_pages or not cand_pages:
        pages_rating = "n/a"
    elif ref_pages == cand_pages or ref_pages in cand_pages or cand_pages in ref_pages:
        pages_rating = "yes"
    else:
        pages_rating = "no"
    if not ref_doi or not cand_doi:
        doi_rating = "n/a"
    elif ref_doi == cand_doi:
        doi_rating = "yes"
    else:
        doi_rating = "no"
    match = {
        "title": title_rating,
        "authors": authors_rating,
        "year": year_rating,
        "journal": journal_rating,
        "pages": pages_rating,
        "doi": doi_rating,
    }
    if title_rating == "partial":
        notes.append("title differs: cited %r vs matched %r"
                     % (ref_title[:120], cand_title[:120]))
    elif title_rating == "no":
        notes.append("title mismatch: cited %r vs matched %r"
                     % (ref_title[:120], cand_title[:120]))
    if authors_rating == "partial":
        notes.append("author list partially matches the matched record")
    elif authors_rating == "no":
        notes.append("author list does not match the matched record")
    if year_rating == "partial":
        notes.append("year differs: cited %s vs published %s" % (ref_year, cand_year))
    elif year_rating == "no":
        notes.append("year mismatch: cited %s vs matched %s" % (ref_year, cand_year))
    if journal_rating == "partial":
        notes.append("venue differs: cited %r vs matched %r"
                     % (reference.get("venue"), candidate.get("venue")))
    elif journal_rating == "no":
        notes.append("venue mismatch: cited %r vs matched %r"
                     % (reference.get("venue"), candidate.get("venue")))
    if pages_rating == "no":
        notes.append("pages differ: cited %r vs matched %r"
                     % (reference.get("pages"), candidate.get("pages")))
    if doi_rating == "no":
        notes.append("DOI differs: cited %r vs matched %r"
                     % (reference.get("doi"), candidate.get("doi")))
    return match, notes


def _score_candidate(reference: Mapping[str, Any], candidate: Mapping[str, Any]) -> float:
    match, _ = compare_reference(reference, candidate)
    score = 0.0
    weights = {"title": 0.5, "authors": 0.25, "year": 0.15, "journal": 0.05,
               "pages": 0.03, "doi": 0.02}
    ratings = {"yes": 1.0, "partial": 0.5, "no": 0.0, "n/a": 0.25}
    for field, weight in weights.items():
        score += weight * ratings.get(match.get(field), 0.0)
    # A DOI equality only reinforces a matching work; it must not outrank a
    # candidate that actually matches the cited title when the DOI is wrong.
    if match.get("doi") == "yes" and match.get("title") != "no":
        score += 1.0
    return score


def choose_candidate(reference: Mapping[str, Any],
                     candidates: Sequence[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    if not candidates:
        return None
    return max(candidates, key=lambda candidate: _score_candidate(reference, candidate))


def classify_reference(reference: Mapping[str, Any],
                       lookup: Mapping[str, Any]) -> Dict[str, Any]:
    """Build one verification row from a lookup result."""
    ref_type = reference.get("resource_type") or "paper"
    if ref_type not in ("paper", "preprint"):
        return {
            "id": reference.get("id"), "verdict": "SKIPPED",
            "match": {field: "n/a" for field in MATCH_FIELDS},
            "notes": ["non-paper resource (%s); existence check skipped" % ref_type],
            "skipped_reason": "resource_type=%s" % ref_type,
            "matched_record": None,
        }
    candidates = lookup.get("candidates") or []
    errors = list(lookup.get("errors") or [])
    if lookup.get("offline"):
        errors.append("offline")
    best = choose_candidate(reference, candidates)
    if best is None:
        networkish = [error for error in errors if error.split(":")[-1] in
                      ("offline", "network", "http_timeout", "config_error", "no_query", "missing_title")]
        if networkish:
            return {
                "id": reference.get("id"), "verdict": "UNVERIFIED",
                "match": {field: "n/a" for field in MATCH_FIELDS},
                "notes": ["metadata lookup unavailable: %s" % ", ".join(sorted(set(networkish)))],
                "matched_record": None,
            }
        notes = ["no matching record found in Crossref/OpenAlex"]
        if errors:
            notes.append("lookup errors: " + ", ".join(sorted(set(errors))))
        return {
            "id": reference.get("id"), "verdict": "MAJOR_INCONSISTENCY",
            "match": {field: "n/a" for field in MATCH_FIELDS},
            "notes": notes,
            "matched_record": None,
        }
    match, notes = compare_reference(reference, best)
    missing_fields = []
    for field in ("authors", "year", "venue", "volume", "pages", "doi"):
        ref_value = reference.get(field)
        cand_value = best.get(field)
        ref_missing = (not ref_value) if field != "year" else ref_value in (None, "")
        cand_present = bool(cand_value) if field != "year" else cand_value not in (None, "")
        if ref_missing and cand_present:
            missing_fields.append(field)
    if missing_fields:
        notes.append("reference omits %s available from the matched record"
                     % ", ".join(missing_fields))
    verdict = "CORRECT"
    if match.get("title") == "no":
        verdict = "MAJOR_INCONSISTENCY"
        if "matched record title does not match the citation" not in notes:
            notes.append("matched record title does not match the citation")
    elif match.get("doi") == "no" and reference.get("doi"):
        verdict = "MAJOR_INCONSISTENCY"
    elif match.get("authors") == "no" and match.get("title") != "yes":
        verdict = "MAJOR_INCONSISTENCY"
    elif any(match.get(field) == "partial" for field in MATCH_FIELDS):
        verdict = "MINOR_INCONSISTENCY"
    elif notes:
        verdict = "MINOR_INCONSISTENCY"
    if verdict == "MAJOR_INCONSISTENCY" and not notes:
        notes.append("matched record disagrees with the citation")
    if verdict == "MINOR_INCONSISTENCY" and not notes:
        notes.append("minor metadata discrepancy")
    return {
        "id": reference.get("id"), "verdict": verdict,
        "match": match, "notes": notes,
        "matched_record": best,
    }


def lookup_reference_offline(reference: Mapping[str, Any]) -> Dict[str, Any]:
    return {"candidates": [], "errors": ["offline"], "looked_up": False,
            "offline": True}


def make_lookup(offline: bool = False, client: Optional[MetadataClient] = None
                ) -> Callable[[Mapping[str, Any]], Dict[str, Any]]:
    if offline:
        return lookup_reference_offline
    metadata_client = client or MetadataClient()
    return metadata_client.lookup_reference
