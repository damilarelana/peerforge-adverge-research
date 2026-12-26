# adverge/retrieval/acquisition.py
"""Acquisition into the existing curated shelf (PART 339 §339.11).

Three content classes, three paths, one store:

* PMC  -> `fullTextXML` -> `abstract` / `methods` / `results` / `discussion`;
* PDF  -> `pdftotext` when the host provides it, else `attachment_only`;
* HTML -> DeepSeek Fetch (or `linkfetch.fetch`) -> text.

No third-party Python import, and no raw `urllib` call to a source URL: the PDF
byte fetch goes through `linkfetch.fetch_bytes`, which owns the host guard and
re-checks every redirect hop. The shelf primitives are imported at call time,
which keeps `adverge.retrieval` independent of `adverge.references` at module
scope and leaves the dependency one-way.
"""
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path
from typing import Dict, Optional, Tuple

from .contract import SourceRecord
from . import urlbuilder

RETENTION_DAYS = 90
PDF_MIN_CHARS = 40
_HTML_TAG = re.compile(r"<(html|body|div|p|article|main|section)\b", re.IGNORECASE)


def _localname(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _text_of(element) -> str:
    return " ".join("".join(element.itertext()).split())


def split_sections(xml_bytes: bytes) -> Dict[str, str]:
    """Split a JATS/PMC article into the four named sections plus `body`.

    A missing section is absent; it is never inserted as an empty string
    (INV-5748). Nested `<sec>` elements contribute their text to the parent
    section, which is how a methods section with subsections is read.
    """
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return {}
    out: Dict[str, str] = {}
    for element in root.iter():
        if _localname(element.tag) == "abstract" and "abstract" not in out:
            value = _text_of(element)
            if value:
                out["abstract"] = value
    for element in root.iter():
        if _localname(element.tag) != "sec":
            continue
        title = ""
        for child in list(element):
            if _localname(child.tag) == "title":
                title = _text_of(child).lower()
                break
        for key in ("methods", "results", "discussion"):
            if key in title and key not in out:
                value = _text_of(element)
                if value:
                    out[key] = value
                break
    body = _text_of(root)
    if body:
        out.setdefault("body", body)
    return out


def pdf_text(path: Path | str, timeout: float = 20.0) -> Tuple[str, str]:
    """Return `(text, extractor)`. `("", "none")` means attachment-only.

    `pdftotext` is an external binary, not a Python module, so INV-5739 holds.
    A host without it refuses honestly instead of returning a partial parse.
    """
    import shutil
    import subprocess

    executable = shutil.which("pdftotext")
    if not executable:
        return "", "none"
    try:
        proc = subprocess.run(
            [executable, "-layout", "-nopgbrk", str(path), "-"],
            capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return "", "none"
    if proc.returncode != 0:
        return "", "none"
    text = proc.stdout.decode("utf-8", "replace").strip()
    return (text, "pdftotext") if len(text) >= PDF_MIN_CHARS else ("", "none")


def acquire(record: SourceRecord, config: Dict,
            fetch_adapter=None) -> Tuple[SourceRecord, str, str]:
    """Fill a record from its URL. Returns `(record, status, extractor)`.

    A failed acquisition never rewrites an `ok` record's verdict: the metadata
    the adapter returned is real even when the full text is not reachable, and
    dropping it would turn a paywalled-but-cited paper into a non-source. The
    status (`ready` / `attachment_only`) is what the caller records.
    """
    retrieval = config.get("retrieval", {}) or {}
    max_bytes = int(retrieval.get("max_bytes", 2_000_000))
    if record.text or record.sections.get("body"):
        return record, "ready", "native"
    url = record.url or record.source_url
    if not url:
        return record, "attachment_only", "none"
    if fetch_adapter is not None:
        fetched = fetch_adapter.fetch(url)
        if fetched.verdict != "ok" or not fetched.text:
            return record, "attachment_only", "none"
        content = fetched.text
        title = fetched.title or record.title
    else:
        from adverge.references import linkfetch  # call time: no cycle

        fetched = linkfetch.fetch(url, max_bytes=max_bytes,
                                  allow_private=bool(
                                      (config.get("references") or {})
                                      .get("allow_private_links", False)))
        if fetched.verdict != "ok" or not fetched.text:
            return record, "attachment_only", "none"
        content = fetched.text
        title = fetched.title or record.title
    if _HTML_TAG.search(content):
        from adverge.references import linkfetch  # call time: no cycle

        stripped, _title = linkfetch.strip_html(content)
        if stripped:
            content = stripped
    if not content.strip():
        return record, "attachment_only", "none"
    sections = dict(record.sections)
    sections.setdefault("body", content)
    return (replace(record, title=title, text=content, sections=sections,
                    source_url=url), "ready", "html")


def acquire_xml(record: SourceRecord, xml_bytes: bytes) -> Tuple[SourceRecord, str, str]:
    sections = split_sections(xml_bytes)
    if not sections:
        return record, "attachment_only", "none"
    text = sections.get("body") or "\n\n".join(sections.values())
    return (replace(record, text=text, sections=sections), "ready", "jats")


def acquire_pdf(record: SourceRecord, path: Path | str) -> Tuple[SourceRecord, str, str]:
    text, extractor = pdf_text(path)
    if not text:
        return record, "attachment_only", "none"
    return replace(record, text=text, sections={"body": text}), "ready", extractor


def _acquisition_timeout(retrieval: Dict) -> float:
    """Full text is slower than metadata: a live PMC `fullTextXML` answer took
    11.3 s on 2026-11-05, inside the round cap but outside the 10 s search
    timeout. Acquisition therefore has its own, longer ceiling."""
    block = (retrieval or {}).get("acquisition", {}) or {}
    return float(block.get("timeout_seconds", 30))


def acquire_pmc(record: SourceRecord, config: Dict) -> Tuple[SourceRecord, str, str]:
    """Read a PMC open-access article's full text by its PMCID.

    The URL is composed from the identifier, never from a page URL, and the
    bytes come through `linkfetch.fetch_bytes`, so the host guard and the
    per-hop redirect check apply. A record without a PMCID is not touched.
    """
    from adverge.references import linkfetch  # call time: no cycle

    pmcid = (record.identifiers or {}).get("pmcid") or ""
    if not pmcid and record.id.startswith("pmcid:"):
        pmcid = record.id.split(":", 1)[1]
    if not pmcid:
        return record, "attachment_only", "none"
    retrieval = config.get("retrieval", {}) or {}
    url = urlbuilder.build(
        "https://www.ebi.ac.uk/europepmc/webservices/rest",
        "/%s/fullTextXML" % (pmcid if str(pmcid).upper().startswith("PMC")
                             else "PMC" + str(pmcid)), {})
    raw, verdict, _reason = linkfetch.fetch_bytes(
        url, timeout=_acquisition_timeout(retrieval),
        max_bytes=int(retrieval.get("max_bytes", 2_000_000)))
    if verdict != "ok" or not raw:
        return record, "attachment_only", "none"
    return acquire_xml(record, raw)


def acquire_best(record: SourceRecord, config: Dict,
                 fetch_adapter=None) -> Tuple[SourceRecord, str, str]:
    """Choose the path from the record, in the order that costs least.

    PMCID -> PMC XML (a section map, the only path that yields `methods` and
    `results`); `.pdf` -> the guarded byte fetch plus `pdftotext`; everything
    else -> HTML. This is the single entry the loop calls, so the three paths
    PART 338 §338.5 names are all reachable from the running pipeline.
    """
    if record.text or record.sections.get("body"):
        return record, "ready", "native"
    pmcid = str((record.identifiers or {}).get("pmcid") or "")
    if pmcid or record.id.startswith("pmcid:"):
        out = acquire_pmc(record, config)
        if out[1] == "ready":
            return out
    url = (record.url or record.source_url or "").split("?", 1)[0]
    if url.lower().endswith(".pdf"):
        out = _acquire_pdf_url(record, url, config)
        if out[1] == "ready":
            return out
    return acquire(record, config, fetch_adapter=fetch_adapter)


def _acquire_pdf_url(record: SourceRecord, url: str,
                     config: Dict) -> Tuple[SourceRecord, str, str]:
    """Download an open-access PDF through the guarded byte fetch, then extract.

    The file lands in the scratch directory, is read once and is removed; the
    extracted text is what the shelf stores. A host without `pdftotext` refuses
    with `attachment_only` and the record keeps its metadata.
    """
    from adverge.references import linkfetch  # call time: no cycle

    retrieval = config.get("retrieval", {}) or {}
    raw, verdict, _reason = linkfetch.fetch_bytes(
        url, timeout=_acquisition_timeout(retrieval),
        max_bytes=int(retrieval.get("max_bytes", 2_000_000)))
    if verdict != "ok" or not raw:
        return record, "attachment_only", "none"
    import tempfile

    handle = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    try:
        handle.write(raw)
        handle.flush()
        handle.close()
        return acquire_pdf(record, handle.name)
    finally:
        try:
            Path(handle.name).unlink()
        except OSError:
            pass


def store_acquired(record: SourceRecord, config: Dict,
                   extractor: str = "html") -> str:
    """Write to the curated shelf with `origin: "discovered"`. Returns the id.

    A shelf write failure is not allowed to lose the research run; the caller
    keeps the in-memory record and the report still cites it.
    """
    retained = record.retained_until or (time.time() + RETENTION_DAYS * 86_400)
    try:
        from adverge.references.discovered import discovered_shelf_from_config

        shelf = discovered_shelf_from_config(config)
        item = shelf.add_discovered(
            url=record.url,
            title=record.title,
            text=record.text or "\n\n".join(record.sections.values()),
            extractor=extractor,
            kind=record.kind or "page",
            license=record.license or "unknown",
            retained_until=retained,
            source_url=record.source_url or record.url,
            adapter=record.retrieved_by,
            record_id=record.id,
            tags=["discovered"])
    except Exception:
        return ""
    return item.id


def purge_expired(config: Dict, now: Optional[float] = None) -> int:
    """Purge every discovered item whose retention has elapsed.

    Called by `peerforge research doctor` and by the first run of the day, so
    a retention promise is kept by the running system and not only by a
    document. Curated items are never purged by this function: the user's own
    material has no expiry this build can invent.
    """
    from adverge.references.discovered import discovered_shelf_from_config

    shelf = discovered_shelf_from_config(config)
    moment = time.time() if now is None else float(now)
    purged = 0
    for item in shelf.list():
        if item.origin != "discovered":
            continue
        if item.status in ("purged", "removed"):
            continue
        if item.retained_until is not None and item.retained_until <= moment:
            shelf.purge(item.id)
            purged += 1
    return purged
