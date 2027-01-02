#!/usr/bin/env python3
"""Curated sources — the user's own reference material (PART 315 §315.6).

A run can be given material from four places, and they are not
interchangeable:

  authored input    the paragraph describing the task
  attached input    files attached to one prompt (`tasks/<id>/inputs/`)
  curated sources   this module: files, images and links the user vouches for,
                    kept across runs, provenance-tracked, and reported back
  discovered sources what the system found itself, with its own provenance

The shelf answers "these are my references, use them whenever relevant, and
tell me when you did". It is deliberately not a chat attachment (per-task and
gone), and not the external-feed ingestor (`adverge/ingest/external_sources.py`,
which reads path-configured technical feeds and has no user authorship).

Storage layout (all under `references.dir`, default `references/`):

    index.json              {"schema_version": 1, "items": {id: record}}
    blobs/<sha256>          raw bytes, content-addressed
    extracted/<id>.txt      extracted text, one file per item
    snapshots/<sha256>.json link fetch provenance (no body)
    snapshots/<sha256>.txt  link snapshot text
    usage.jsonl             one line per run that consumed the shelf

Rules this module enforces:

  1. **Content-addressed identity.** A file is `ref-<sha256[:16]>`; a link is
     `lnk-<sha256(url)[:16]>`. Adding the same bytes twice yields one item and
     a version bump, never a duplicate.
  2. **Honest extraction.** An image with no OCR backend, or a PDF with no
     parser, is recorded `attachment_only` with `extractor: "none"`. It is
     never reported as extracted, and it is never passed to the model as text.
     A file that could not be read at all is `unreadable` with the reason:
     "there is no text in this file" and "this file could not be opened" are
     different facts and a user repairs them differently (PART 329 §329.3).
  3. **Unusable is a state, not a deletion.** A link that returned `empty`,
     `blocked` or `error` stays on the shelf with its verdict and reason so the
     user can retry or remove it deliberately.
  4. **Atomic writes.** The index is written to a temporary file in the same
     directory and renamed, so a crash leaves either the old index or the new
     one. The lock is a create-exclusive file with a bounded wait.
  5. **Bounded.** `max_items` and `max_bytes` are enforced with a refusal that
     names the limit, never a silent truncation.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from adverge.references import linkfetch
from adverge.references import identity

SCHEMA_VERSION = 1
TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".rst", ".json", ".yaml", ".yml",
                 ".csv", ".tsv", ".py", ".js", ".ts", ".html", ".htm", ".xml",
                 ".toml", ".ini", ".cfg", ".log", ".sql"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff",
                  ".tif", ".svg"}
MIN_USEFUL_CHARS = 40

# GAP-MEM-03: saved searches are a bounded section of the same index, not a
# second store. The cap is a refusal with a reason, never a silent eviction.
MAX_SAVED_SEARCHES = 50
MAX_SEARCH_QUERY = 500
MAX_SEARCH_LABEL = 120
SEARCH_FILTER_KEYS = ("source_types", "depth", "breadth", "output_format",
                      "run_mode", "category", "mode")


@dataclass
class Record:
    id: str
    kind: str                      # "file" | "image" | "link"
    title: str
    origin: str                    # "upload" | "link" | "chat-attachment"
    sha256: str
    bytes: int
    mime: str
    added_at: float
    status: str = "ready"          # ready | attachment_only | unreadable | unusable | removed
    extractor: str = "none"
    text_path: str = ""
    snapshot_path: str = ""
    url: str = ""
    verdict: str = ""
    reason: str = ""
    tags: list[str] = field(default_factory=list)
    notes: str = ""
    version: int = 1
    last_used_run: str = ""
    uses: int = 0
    # PART 339 §339.11.2 — what a discovered source has to carry: an SPDX id or
    # the word "unknown" (never a guess), the retention deadline the shelf
    # enforces, and the URL the run actually read (which may differ from `url`
    # after a redirect). A curated item leaves them at these defaults.
    license: str = "unknown"
    retained_until: Optional[float] = None
    source_url: str = ""
    #: PART 422 — identity, not provenance. `canonical` is the comparison key of
    #: a link (never a rewrite of `url`), `site` groups pages of one host,
    #: `text_key` identifies a document re-encoded under another filename, and
    #: `variant_of` names the item whose extracted text is the same.
    canonical: str = ""
    site: str = ""
    text_key: str = ""
    variant_of: str = ""
    #: When the item was moved to trash. `purge_expired` uses it; `remove` never
    #: deletes bytes, so a mistaken deletion is reversible for 30 days.
    removed_at: Optional[float] = None
    previous_status: str = ""
    #: PART 472: `DiscoveredShelf.purge` keeps a tombstone and has always set
    #: `purged_at` in the index. The dataclass did not declare it, so returning
    #: the row raised `TypeError` *after* the bytes were deleted — a 500 on a
    #: destructive verb whose effect had already happened. Declared here.
    purged_at: Optional[float] = None

    def as_dict(self) -> dict:
        return asdict(self)


class ShelfError(RuntimeError):
    """Raised for a limit or a bad request, always with a human reason."""


_TITLE_WORD = __import__("re").compile(r"[a-z0-9]+")
_TITLE_STOP = frozenset({
    "the", "and", "for", "with", "from", "that", "this", "what", "when",
    "where", "which", "into", "about", "your", "our", "you", "are", "was",
    "were", "has", "have", "will", "can", "all", "any", "per", "via", "at",
    "of", "in", "on", "to", "a", "an", "is", "be", "or", "by",
})


def _title_tokens(title: Any) -> set:
    words = _TITLE_WORD.findall(str(title or "").lower())
    return {word for word in words if len(word) >= 3 and word not in _TITLE_STOP}


def _cross_host_candidates(items: dict) -> list:
    """Different sites, overlapping title words: advisory review only.

    The score is the share of the smaller title's words that both share. It is
    not an embedding and not an entity-resolution claim; a pair is a candidate
    for a human to inspect and no retention policy can drop it.
    """
    token_rows = []
    index: dict = {}
    for key, row in items.items():
        site = str(row.get("site") or "")
        tokens = _title_tokens(row.get("title"))
        if not site or len(tokens) < 2:
            continue
        token_rows.append((key, site, tokens))
        for token in tokens:
            index.setdefault(token, []).append(key)
    by_key = {key: (site, tokens) for key, site, tokens in token_rows}
    shared: dict = {}
    for _token, keys in index.items():
        if len(keys) < 2:
            continue
        for left_index, left in enumerate(keys):
            for right in keys[left_index + 1:]:
                pair = tuple(sorted((left, right)))
                shared[pair] = shared.get(pair, 0) + 1
    out = []
    for (left, right), count in shared.items():
        if left not in by_key or right not in by_key:
            continue
        left_site, left_tokens = by_key[left]
        right_site, right_tokens = by_key[right]
        if left_site == right_site or count < 2:
            continue
        score = count / float(min(len(left_tokens), len(right_tokens)))
        if score < 0.4:
            continue
        out.append({
            "older": left, "newer": right,
            "shared_tokens": count, "score": round(score, 3),
            "kind": "cross_host_candidate", "advisory": True,
            "reason": "different hosts; title words overlap; operator review only",
        })
    out.sort(key=lambda row: (-row["score"], row["older"], row["newer"]))
    return out


class CuratedStore:
    def __init__(self, root: Path | str, config: Optional[dict] = None):
        self.root = Path(root)
        self.config = config or {}
        self.max_items = int(self.config.get("max_items", 5000))
        self.max_bytes = int(self.config.get("max_bytes", 2 * 1024 ** 3))
        self.max_item_bytes = int(self.config.get("max_item_bytes", 64 * 1024 ** 2))
        self.allow_private_links = bool(self.config.get("allow_private_links", False))
        for sub in ("blobs", "extracted", "snapshots"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ io
    @contextlib.contextmanager
    def _locked(self, timeout: float = 5.0):
        lock = self.root / ".lock"
        deadline = time.time() + timeout
        handle = None
        while True:
            try:
                handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.write(handle, str(os.getpid()).encode())
                break
            except FileExistsError:
                if time.time() > deadline:
                    raise ShelfError("shelf is locked by another writer: %s" % lock)
                time.sleep(0.05)
        try:
            yield
        finally:
            os.close(handle)
            with contextlib.suppress(FileNotFoundError):
                lock.unlink()

    def _index_path(self) -> Path:
        return self.root / "index.json"

    def _load(self) -> dict:
        path = self._index_path()
        if not path.exists():
            return {"schema_version": SCHEMA_VERSION, "items": {},
                    "saved_searches": []}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ShelfError("index.json is not valid JSON: %s" % exc)
        data.setdefault("schema_version", SCHEMA_VERSION)
        data.setdefault("items", {})
        data.setdefault("saved_searches", [])
        return data

    def _save(self, data: dict) -> None:
        path = self._index_path()
        tmp = path.with_suffix(".json.tmp.%d" % os.getpid())
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, path)

    # -------------------------------------------------------------- helpers
    def _total_bytes(self, items: dict) -> int:
        return sum(int(item.get("bytes", 0)) for item in items.values()
                   if item.get("status") != "removed")

    def _guard_capacity(self, items: dict, incoming: int) -> None:
        live = [i for i in items.values() if i.get("status") != "removed"]
        if len(live) >= self.max_items:
            raise ShelfError("shelf holds %d items; the limit is %d" %
                             (len(live), self.max_items))
        if incoming > self.max_item_bytes:
            raise ShelfError("item is %d bytes; the per-item limit is %d" %
                             (incoming, self.max_item_bytes))
        if self._total_bytes(items) + incoming > self.max_bytes:
            raise ShelfError("shelf holds %d bytes; adding %d would exceed the %d limit" %
                             (self._total_bytes(items), incoming, self.max_bytes))

    @staticmethod
    def _merge_tags(old: Iterable[str], new: Iterable[str]) -> list[str]:
        seen: list[str] = []
        for tag in list(old) + list(new):
            tag = str(tag).strip()
            if tag and tag not in seen:
                seen.append(tag)
        return seen

    def _extract(self, path: Path, kind: str) -> tuple[str, str, str]:
        """Return ``(extractor, text, failure)``.

        ``failure`` is empty when the file was read. It carries a sentence when
        the file exists and could not be read at all. The two outcomes are not
        the same and are never recorded as one: a PDF with no text layer, an
        image with no OCR backend and a `.zip` carry no *extractor*, while an
        unreadable file carries no *result*. Only the first is
        ``attachment_only``; the second is ``unreadable``. PART 329 §329.3.
        """
        suffix = path.suffix.lower()
        if kind == "image":
            return self._extract_image(path)
        if suffix == ".pdf":
            try:
                import fitz  # type: ignore  # PyMuPDF
            except Exception:
                return "none", "", ""
            try:
                document = fitz.open(str(path))
                text = "\n".join(page.get_text() for page in document)
                document.close()
                return ("pymupdf", text.strip(), "") if text.strip() else ("none", "", "")
            except Exception as exc:
                return "none", "", "the PDF could not be opened: %s" % exc
        if suffix in TEXT_SUFFIXES:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                return "none", "", "the file could not be read: %s" % exc
            return "text", text.strip(), ""
        return "none", "", ""

    def _extract_image(self, path: Path) -> tuple[str, str, str]:
        try:
            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore
        except Exception:
            return "none", "", ""
        try:
            text = pytesseract.image_to_string(Image.open(path))
        except Exception as exc:
            return "none", "", "the image could not be decoded: %s" % exc
        return ("tesseract", text.strip(), "") if text.strip() else ("none", "", "")

    # ----------------------------------------------------------------- api
    def add_file(self, path: Path | str, tags: Optional[Iterable[str]] = None,
                 notes: str = "", origin: str = "upload",
                 kind: Optional[str] = None) -> Record:
        source = Path(path)
        if not source.is_file():
            raise ShelfError("not a file: %s" % source)
        try:
            raw = source.read_bytes()
        except OSError as exc:
            # A refusal with a sentence, not a PermissionError that reaches the
            # route as a 500. The user needs to know which file and why.
            # PART 329 §329.3.
            raise ShelfError("the file could not be read: %s" % exc) from exc
        digest = hashlib.sha256(raw).hexdigest()
        ref_id = "ref-%s" % digest[:16]
        resolved_kind = kind or ("image" if source.suffix.lower() in IMAGE_SUFFIXES
                                 else "file")
        with self._locked():
            data = self._load()
            items = data["items"]
            existing = items.get(ref_id)
            if existing:
                existing["tags"] = self._merge_tags(existing.get("tags", []), tags or [])
                if notes:
                    existing["notes"] = notes
                existing["version"] = int(existing.get("version", 1)) + 1
                self._save(data)
                self._append_notification(
                    "duplicate_upload",
                    "Repeated upload: %s" % source.name,
                    "The same bytes are already stored as %s; the shelf kept one "
                    "item and merged the tags." % ref_id,
                    [ref_id], len(raw))
                return Record(**existing)
            self._guard_capacity(items, len(raw))
            blob = self.root / "blobs" / digest
            if not blob.exists():
                blob.write_bytes(raw)
            extractor, text, failure = self._extract(source, resolved_kind)
            key = identity.text_key(text)
            variant = ""
            if key:
                for other_id, other in items.items():
                    if other_id != ref_id and other.get("text_key") == key:
                        variant = other_id
                        break
            text_path = ""
            # A read that failed is not an item with nothing to extract. The
            # first was never read; the second was read and carries no text
            # layer or no backend. They need different repairs, so they carry
            # different states. PART 329 §329.3.
            if failure:
                status, reason = "unreadable", failure
            elif len(text) >= MIN_USEFUL_CHARS:
                status, reason = "ready", ""
            else:
                status, reason = "attachment_only", ""
            if status == "ready":
                target = self.root / "extracted" / ("%s.txt" % ref_id)
                target.write_text(text, encoding="utf-8")
                text_path = str(target.relative_to(self.root))
            record = Record(
                id=ref_id, kind=resolved_kind, title=source.name, origin=origin,
                sha256=digest, bytes=len(raw),
                mime=_guess_mime(source.suffix.lower()),
                added_at=time.time(), status=status, extractor=extractor,
                text_path=text_path, reason=reason,
                tags=self._merge_tags([], tags or []), notes=notes,
                text_key=key, variant_of=variant,
            )
            items[ref_id] = record.as_dict()
            self._save(data)
            if variant:
                self._append_notification(
                    "text_variant",
                    "Same text under another name: %s" % source.name,
                    "%s has the same extracted text as %s; the bytes are kept "
                    "separate, and the variant is reported." % (ref_id, variant),
                    [ref_id, variant], len(raw))
            return record

    def add_link(self, url: str, tags: Optional[Iterable[str]] = None,
                 notes: str = "", origin: str = "link") -> Record:
        url = url.strip()
        canonical = identity.canonical_url(url)
        if not canonical:
            raise ShelfError("only http and https links can be curated: %s" % url)
        # PART 422: the key is the canonical form, so `page`, `page/`,
        # `www.page` and `page?utm_source=x` are one item. The raw URL is stored
        # untouched; only the identity moves.
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        ref_id = "lnk-%s" % digest[:16]
        with self._locked():
            data = self._load()
            items = data["items"]
            existing = items.get(ref_id)
            if existing is None:
                # A shelf written before canonical keys: match on the stored URL.
                legacy = next((key for key, row in items.items()
                               if row.get("kind") == "link"
                               and (row.get("canonical")
                                    or identity.canonical_url(row.get("url"))) == canonical),
                              "")
                if legacy:
                    existing = items[legacy]
                    ref_id = legacy
            if existing and existing.get("status") == "ready":
                existing["tags"] = self._merge_tags(existing.get("tags", []), tags or [])
                if notes:
                    existing["notes"] = notes
                existing["version"] = int(existing.get("version", 1)) + 1
                self._save(data)
                self._append_notification(
                    "duplicate_link",
                    "Same link in another spelling: %s" % url,
                    "The canonical link is already stored as %s; the shelf kept "
                    "one item." % ref_id, [ref_id], 0)
                return Record(**existing)
            if not existing:
                self._guard_capacity(items, 0)
            result = linkfetch.fetch(url, allow_private=self.allow_private_links)
            snapshot_path = ""
            text_path = ""
            # PART 472: the snapshot is keyed by the item, not by the body
            # digest. Two URLs that return one body used to write the same
            # `snapshots/<sha16>.json`, so the second fetch overwrote the first
            # item's provenance with its own URL — two rows, one record, and the
            # surviving record described only one of them. Same-body bodies are
            # now shared at the blob (when there is one) and kept separate as
            # provenance, which is what a snapshot is for.
            if result.sha256:
                snapshot = self.root / "snapshots" / ("%s.json" % ref_id)
                snapshot.write_text(json.dumps(linkfetch.snapshot_record(result), indent=1),
                                    encoding="utf-8")
                snapshot_path = str(snapshot.relative_to(self.root))
                if result.text:
                    text = self.root / "snapshots" / ("%s.txt" % ref_id)
                    text.write_text(result.text, encoding="utf-8")
                    text_path = str(text.relative_to(self.root))
            status = "ready" if (result.verdict == "ok" and text_path) else "unusable"
            record = Record(
                id=ref_id, kind="link", title=result.title or url, origin=origin,
                sha256=result.sha256, bytes=result.bytes_read, mime=result.content_type,
                added_at=time.time(), status=status,
                extractor="html" if text_path else "none", text_path=text_path,
                snapshot_path=snapshot_path, url=url, verdict=result.verdict,
                reason=result.reason,
                canonical=canonical, site=identity.site_key(url),
                tags=self._merge_tags((existing or {}).get("tags", []), tags or []),
                notes=notes or (existing or {}).get("notes", ""),
                version=int((existing or {}).get("version", 0)) + 1,
            )
            items[ref_id] = record.as_dict()
            self._save(data)
            return record

    def retry_link(self, ref_id: str) -> Record:
        with self._locked():
            data = self._load()
            record = data["items"].get(ref_id)
            if not record:
                raise ShelfError("unknown item: %s" % ref_id)
            if record.get("kind") != "link":
                raise ShelfError("not a link: %s" % ref_id)
            url = record["url"]
        # The network call runs outside the lock: a slow site must not block
        # every other shelf write.
        return self.add_link(url, tags=record.get("tags", []),
                             notes=record.get("notes", ""))

    def add_links(self, urls: Iterable[str], tags: Optional[Iterable[str]] = None,
                  notes: str = "", limit: int = 50) -> tuple[list[Record], list[dict]]:
        """Add many links, one fetch at a time.

        Why this exists at all: the single-URL path is fine for one page and
        hostile for twelve. The UI it served was a modal that took one URL and
        threw the paste away on cancel; the CLI it served had no way to enter a
        reading list at all.

        Contract:

          * Sequential, never concurrent. A shelf pointed at one slow host must
            not open twelve sockets to it, and a run must not wait on a batch
            that promises parallelism it cannot bound.
          * One bad URL never aborts the batch. It comes back in `refused` with
            a reason, and the good ones are stored.
          * Duplicates inside the batch are collapsed before fetching, so a
            pasted list that repeats a link costs one fetch.
          * Over the limit is a refusal that names the limit, and the remainder
            is reported rather than dropped silently.
        """
        cleaned: list[str] = []
        refused: list[dict] = []
        seen: set[str] = set()
        for raw in urls:
            url = (raw or "").strip()
            if not url:
                continue
            if url in seen:
                continue
            seen.add(url)
            if len(cleaned) >= limit:
                refused.append({"url": url, "reason": "batch exceeded %d links" % limit})
                continue
            cleaned.append(url)

        added: list[Record] = []
        for url in cleaned:
            try:
                added.append(self.add_link(url, tags=tags, notes=notes))
            except ShelfError as exc:
                refused.append({"url": url, "reason": str(exc)})
            except Exception as exc:  # a fetch backend failure is a refusal here
                refused.append({"url": url, "reason": "fetch failed: %s" % exc})
        return added, refused

    # ---------------------------------------------------- saved searches
    def _search_row(self, raw: Any) -> dict:
        """One saved search in the shape the routes and the strip render."""
        row = dict(raw or {})
        return {
            "id": str(row.get("id") or ""),
            "query": str(row.get("query") or "")[:MAX_SEARCH_QUERY],
            "label": str(row.get("label") or "")[:MAX_SEARCH_LABEL],
            "filters": dict(row.get("filters") or {}),
            "created_at": float(row.get("created_at") or 0.0),
            "last_run_at": (float(row["last_run_at"])
                            if row.get("last_run_at") is not None else None),
            "runs": int(row.get("runs") or 0),
        }

    @staticmethod
    def _clean_search_filters(filters: Any) -> dict:
        """Only the whitelisted run facts, each in its documented shape.

        A saved search remembers what a run of it would need, not a raw request
        body: an unknown key is dropped here (the plan/request validators would
        refuse it later, and a bookmark is not the place to learn that), while a
        value that is present is kept only when it is bounded.
        """
        if not isinstance(filters, Mapping):
            return {}
        clean: dict = {}
        for key in SEARCH_FILTER_KEYS:
            if key not in filters:
                continue
            value = filters.get(key)
            if key == "source_types":
                if isinstance(value, (list, tuple)):
                    types = [str(item).strip()[:40] for item in value
                             if str(item).strip()]
                    if types:
                        clean[key] = types[:7]
                continue
            if key == "breadth":
                try:
                    number = int(value)
                except (TypeError, ValueError):
                    continue
                if 1 <= number <= 8:
                    clean[key] = number
                continue
            text = str(value or "").strip()
            if text:
                clean[key] = text[:40]
        return clean

    def save_search(self, query: str, label: str = "",
                    filters: Optional[dict] = None) -> dict:
        """Bookmark one query. Idempotent by the query's own spelling.

        The id is derived from the normalised query, so saving the same search
        twice updates the bookmark instead of growing a list of duplicates. A
        different query at the cap is refused with the limit, never evicted.
        """
        text = re.sub(r"\s+", " ", str(query or "")).strip()[:MAX_SEARCH_QUERY]
        if not text:
            raise ShelfError("a saved search needs a non-empty query")
        search_id = "ss-" + hashlib.sha256(text.lower().encode()).hexdigest()[:16]
        clean_filters = self._clean_search_filters(filters)
        clean_label = re.sub(r"\s+", " ", str(label or "")).strip()[:MAX_SEARCH_LABEL]
        with self._locked():
            data = self._load()
            rows = data["saved_searches"]
            existing = next((row for row in rows
                             if str(row.get("id")) == search_id), None)
            if existing is None:
                if len(rows) >= MAX_SAVED_SEARCHES:
                    raise ShelfError("the shelf holds %d saved searches; the limit is %d"
                                     % (len(rows), MAX_SAVED_SEARCHES))
                existing = {"id": search_id, "created_at": time.time(),
                            "last_run_at": None, "runs": 0}
                rows.append(existing)
            existing.update({"query": text, "filters": clean_filters,
                             "label": clean_label,
                             "created_at": float(existing.get("created_at")
                                                 or time.time())})
            self._save(data)
            return self._search_row(existing)

    def list_searches(self) -> list[dict]:
        data = self._load()
        rows = [self._search_row(row) for row in data.get("saved_searches") or []
                if isinstance(row, dict) and row.get("id")]
        rows.sort(key=lambda row: (-float(row.get("last_run_at") or row.get("created_at") or 0),
                                   row["id"]))
        return rows

    def run_search(self, search_id: str) -> dict:
        """The query to re-run, and a record that it was run.

        The shelf does not start a research run from here; it returns the saved
        query and its filters to the caller that does, and marks the bookmark
        used. That keeps this store a store.
        """
        with self._locked():
            data = self._load()
            target = next((row for row in data["saved_searches"]
                           if str(row.get("id")) == str(search_id)), None)
            if target is None:
                raise ShelfError("unknown saved search: %s" % search_id)
            target["last_run_at"] = time.time()
            target["runs"] = int(target.get("runs") or 0) + 1
            self._save(data)
            return self._search_row(target)

    def remove_search(self, search_id: str) -> dict:
        with self._locked():
            data = self._load()
            rows = data["saved_searches"]
            target = next((row for row in rows
                           if str(row.get("id")) == str(search_id)), None)
            if target is None:
                raise ShelfError("unknown saved search: %s" % search_id)
            rows.remove(target)
            self._save(data)
            return self._search_row(target)

    def list(self, kind: Optional[str] = None, status: Optional[str] = None,
             tag: Optional[str] = None, include_removed: bool = False) -> list[Record]:
        data = self._load()
        rows: list[Record] = []
        for item in data["items"].values():
            if not include_removed and item.get("status") == "removed":
                continue
            if kind and item.get("kind") != kind:
                continue
            if status and item.get("status") != status:
                continue
            if tag and tag not in item.get("tags", []):
                continue
            rows.append(Record(**item))
        rows.sort(key=lambda r: (-float(r.added_at), r.id))
        return rows

    def get(self, ref_id: str) -> Record:
        data = self._load()
        item = data["items"].get(ref_id)
        if not item:
            raise ShelfError("unknown item: %s" % ref_id)
        return Record(**item)

    def update(self, ref_id: str, tags: Optional[Iterable[str]] = None,
               notes: Optional[str] = None) -> Record:
        with self._locked():
            data = self._load()
            item = data["items"].get(ref_id)
            if not item:
                raise ShelfError("unknown item: %s" % ref_id)
            if tags is not None:
                item["tags"] = self._merge_tags([], tags)
            if notes is not None:
                item["notes"] = notes
            item["version"] = int(item.get("version", 1)) + 1
            self._save(data)
            return Record(**item)

    def remove(self, ref_id: str) -> Record:
        """Tombstone the item. The blob is kept: removing a row to make a list
        look clean destroys the only evidence of what the run consumed."""
        with self._locked():
            data = self._load()
            item = data["items"].get(ref_id)
            if not item:
                raise ShelfError("unknown item: %s" % ref_id)
            item["removed_at"] = time.time()
            item["previous_status"] = str(item.get("status") or "ready")
            item["status"] = "removed"
            item["version"] = int(item.get("version", 1)) + 1
            self._save(data)
            return Record(**item)

    def restore(self, ref_id: str) -> Record:
        """Undo a `remove`. The bytes were never deleted, so this is a flip."""
        with self._locked():
            data = self._load()
            item = data["items"].get(ref_id)
            if not item:
                raise ShelfError("unknown item: %s" % ref_id)
            if item.get("status") != "removed":
                return Record(**item)
            item["status"] = item.pop("previous_status", "") or "ready"
            item["removed_at"] = None
            item["version"] = int(item.get("version", 1)) + 1
            self._save(data)
            return Record(**item)

    def purge(self, ref_id: str) -> dict:
        """Delete the bytes for one trashed item, permanently.

        PART 472: a blob or snapshot another row still names is not this row's
        to delete. Two origins can share one digest — a text file the operator
        uploaded and the same text the loop discovered are byte-identical, and
        a mirrored page under two URLs has one body — so the delete is
        refcounted and reports what it had to retain.
        """
        with self._locked():
            data = self._load()
            item = data["items"].get(ref_id)
            if not item:
                raise ShelfError("unknown item: %s" % ref_id)
            if item.get("status") != "removed":
                raise ShelfError("only a trashed item can be purged: %s" % ref_id)
            freed, retained = self._delete_bytes(item, data["items"])
            data["items"].pop(ref_id, None)
            self._save(data)
            return {"purged": ref_id, "bytes": freed, "retained_for": retained}

    def purge_expired(self, days: float = 30.0, *,
                      now: Optional[float] = None) -> dict:
        """Purge every trashed item older than `days` (default 30)."""
        cutoff = (time.time() if now is None else float(now)) - float(days) * 86400.0
        with self._locked():
            data = self._load()
            expired = [key for key, item in data["items"].items()
                       if item.get("status") == "removed"
                       and float(item.get("removed_at") or 0) <= cutoff]
            freed = 0
            retained: Dict[str, list] = {}
            for key in expired:
                # Each delete sees the index as it stands, so a digest shared by
                # two expired rows survives the first delete and is removed by
                # the last one that names it.
                got, held = self._delete_bytes(data["items"][key], data["items"])
                freed += got
                for digest, ids in held.items():
                    retained.setdefault(digest, []).extend(ids)
                data["items"].pop(key, None)
            if expired:
                self._save(data)
            return {"purged": expired, "bytes": freed, "retained_for": retained}

    def _blob_sharers(self, items: Mapping[str, Any], digest: str,
                      exclude: str) -> list:
        """Ids other than `exclude` whose `sha256` is `digest` and still need the bytes.

        A tombstone (`status: "purged"`) keeps its `sha256` so a report that
        cited the id can still say what was deleted, but it no longer owns the
        bytes; counting it as a sharer would leak every blob whose last owner
        was a discovery. A `removed` row is still a sharer, because `restore`
        promises its bytes back.
        """
        if not digest:
            return []
        return sorted(key for key, row in items.items()
                      if key != exclude
                      and str(row.get("sha256") or "") == digest
                      and str(row.get("status") or "") != "purged")

    def _delete_bytes(self, item: Mapping[str, Any],
                      items: Optional[Mapping[str, Any]] = None,
                      ) -> tuple[int, Dict[str, list]]:
        """Delete what this row solely owns; report what a shared digest keeps.

        The digest-keyed files (`blobs/<sha>`, `snapshots/<sha16>.*`) are shared
        by construction when two rows carry one `sha256`: `add_discovered`
        reuses an existing blob, and two URLs can return one body. The
        per-item paths (`text_path`, and `snapshot_path` since PART 472) are
        always this row's own. A legacy snapshot written under the digest is
        deleted only when no other row still names that digest.
        """
        freed = 0
        retained: Dict[str, list] = {}
        index = items if items is not None else {}
        digest = str(item.get("sha256") or "")
        sharers = self._blob_sharers(index, digest, exclude=str(item.get("id") or ""))
        if digest and sharers:
            retained[digest] = sharers
        if digest and not sharers:
            blob = self.root / "blobs" / digest
            if blob.exists():
                freed += blob.stat().st_size
                blob.unlink(missing_ok=True)
            for suffix in (".json", ".txt"):
                snap = self.root / "snapshots" / ("%s%s" % (digest[:16], suffix))
                if snap.exists():
                    freed += snap.stat().st_size
                    snap.unlink(missing_ok=True)
        for key in ("text_path", "snapshot_path"):
            relative = str(item.get(key) or "")
            if not relative:
                continue
            target = self.root / relative
            try:
                if target.exists():
                    freed += target.stat().st_size
                    target.unlink(missing_ok=True)
            except OSError:
                continue
        return freed, retained

    def _read_text(self, item: Mapping[str, Any]) -> str:
        path = str(item.get("text_path") or "")
        if not path:
            return ""
        try:
            return (self.root / path).read_text(encoding="utf-8")
        except OSError:
            return ""

    def duplicates(self, *, include_removed: bool = False) -> dict:
        """Every group of items that are one document by any of the three keys.

        `exact` is the same bytes, `canonical` the same link, `text` the same
        extracted text under another filename/format. `relations` names the
        pairs where one text is a superset or subset of the other; `reclaimable`
        is the bytes the exact groups could return.
        """
        with self._locked():
            items = {key: dict(row) for key, row in self._load()["items"].items()
                     if include_removed or row.get("status") != "removed"}

        def groups(key_fn):
            found: dict = {}
            for key, row in items.items():
                value = key_fn(row)
                if value:
                    found.setdefault(value, []).append(key)
            return {value: sorted(ids) for value, ids in found.items()
                    if len(ids) > 1}

        exact = groups(lambda row: str(row.get("sha256") or ""))
        canonical = groups(
            lambda row: str(row.get("canonical")
                            or (identity.canonical_url(row.get("url"))
                                if row.get("kind") == "link" else "")))
        texts = groups(lambda row: str(row.get("text_key") or ""))
        relations = []
        similar = []
        cross_host_content = []
        rows = [(key, row) for key, row in items.items() if row.get("text_path")]
        for index, (left_id, left) in enumerate(rows):
            left_text = self._read_text(left)
            if not left_text:
                continue
            for right_id, right in rows[index + 1:]:
                if right.get("kind") != left.get("kind"):
                    continue
                right_text = self._read_text(right)
                if not right_text:
                    continue
                # `relation(old, new)` answers "what is the newer text to the
                # older one", so the pair is ordered by `added_at`, never by the
                # index order a hash-sorted index happens to have.
                if float(left.get("added_at") or 0) <= float(right.get("added_at") or 0):
                    older_id, newer_id, older, newer = left_id, right_id, left_text, right_text
                else:
                    older_id, newer_id, older, newer = right_id, left_id, right_text, left_text
                rel = identity.relation(older, newer)
                if rel["relation"] in ("superset", "subset"):
                    relations.append({"older": older_id, "newer": newer_id,
                                      "relation": rel["relation"],
                                      **{k: v for k, v in rel.items()
                                         if k != "relation"}})
                elif rel["relation"] == "overlap":
                    # Different keys, substantial shared text: a *possible*
                    # duplicate, never an automatic one. Two pages describing
                    # one opportunity sit here when their wording overlaps, and
                    # the operator decides; no policy drops a similar pair.
                    similar.append({"older": older_id, "newer": newer_id,
                                    "jaccard": rel["jaccard"],
                                    "containment": rel["containment"]})
                # Cross-host content candidates: the same overlap measured
                # across two sites. This is lexical, not an embedding: the pair
                # is a review signal with its measured Jaccard/containment and
                # no policy may drop it.
                left_site = str(left.get("site") or "")
                right_site = str(right.get("site") or "")
                if (rel["relation"] in ("overlap", "superset", "subset")
                        and left_site and right_site
                        and left_site != right_site):
                    cross_host_content.append({
                        "older": older_id, "newer": newer_id,
                        "relation": rel["relation"],
                        "jaccard": rel["jaccard"],
                        "containment": rel["containment"],
                        "kind": "cross_host_content_candidate",
                        "advisory": True,
                        "reason": ("different hosts; extracted text overlaps; "
                                   "operator review only"),
                    })
        reclaimable = 0
        drop_ids: set = set()
        for ids in list(exact.values()) + list(texts.values()) + list(canonical.values()):
            ordered = sorted(ids, key=lambda key: int(items[key].get("bytes") or 0),
                             reverse=True)
            drop_ids.update(ordered[1:])
        reclaimable = sum(int(items[key].get("bytes") or 0) for key in drop_ids)
        # Same-host pages are *candidates* for one opportunity (contact page,
        # programme page, application page), never duplicates. Different text
        # keys on one site is the signal; no policy drops this group.
        by_site: dict = {}
        for key, row in items.items():
            site = str(row.get("site") or "")
            if site:
                by_site.setdefault(site, []).append(key)
        opportunities = []
        for site, ids in by_site.items():
            if len(ids) < 2:
                continue
            documents = {str(items[key].get("text_key")
                              or items[key].get("canonical") or key)
                         for key in ids}
            if len(documents) < 2:
                continue
            opportunities.append({
                "site": site,
                "ids": sorted(ids),
                "documents": len(documents),
                "kind": "same_host_opportunity_candidate",
                "advisory": True,
                "reason": "pages on one host; operator review only",
            })
        # Cross-host title candidates: deterministic, advisory, and deliberately
        # lexical. Two sites often spell one opportunity differently; shared
        # title words are a review signal, not semantic identity and never a
        # drop. The inverted index keeps this linear in shared tokens rather
        # than an all-pairs scan.
        cross_host = _cross_host_candidates(items)
        cross_host_content.sort(
            key=lambda row: (-row["containment"], -row["jaccard"],
                             row["older"], row["newer"]))
        cross_host_content = cross_host_content[:200]
        return {"exact": exact, "canonical": canonical, "text": texts,
                "relations": relations[:200], "similar": similar[:200],
                "opportunity_candidates": opportunities[:200],
                "cross_host_candidates": cross_host[:200],
                "cross_host_content_candidates": cross_host_content,
                "reclaimable": reclaimable,
                "counts": {"items": len(items), "exact": len(exact),
                           "canonical": len(canonical), "text": len(texts),
                           "relations": len(relations),
                           "similar": len(similar),
                           "opportunity_candidates": len(opportunities),
                           "cross_host_candidates": len(cross_host),
                           "cross_host_content_candidates":
                               len(cross_host_content)}}


    def semantic_candidates(self, *, model: str = "nomic-embed-text",
                            threshold: float = 0.82,
                            limit: int = 200) -> dict:
        """Cross-host embedding candidates; advisory and never a drop."""
        from . import semantic

        with self._locked():
            items = {key: dict(row) for key, row in self._load()["items"].items()
                     if row.get("status") != "removed"}
        rows = []
        for key, row in items.items():
            text = self._read_text(row)
            site = str(row.get("site") or "")
            if not text or not site:
                continue
            rows.append({"id": key, "site": site, "text": text[:semantic.MAX_TEXT]})
        result = semantic.candidates(rows, model=model, threshold=threshold,
                                     limit=limit)
        if not result.get("ok"):
            return result
        return result

    def recommend(self, policy: str = "notify_only") -> dict:
        """What `policy` would keep and drop. Never deletes."""
        report = self.duplicates()
        with self._locked():
            items = self._load()["items"]
        rows = []
        seen: set = set()
        for label in ("exact", "text", "canonical"):
            for ids in report[label].values():
                key = tuple(ids)
                if key in seen:
                    continue
                seen.add(key)
                entries = [{"id": i,
                            "bytes": int(items.get(i, {}).get("bytes") or 0),
                            "added_at": float(items.get(i, {}).get("added_at") or 0)}
                           for i in ids]
                decision = identity.plan(entries, policy)
                if decision["drop"] or decision["notify"]:
                    rows.append({"group": label, "ids": ids, **decision})
        # `keep_superset` is the one policy that reads a *version relation*, not
        # a content group: for a superset pair the complete text wins, for a
        # subset pair the older complete text wins. An item that is itself the
        # superset of another pair is never dropped by this pass, so a chain of
        # versions keeps its most complete member rather than oscillating.
        if policy == "keep_superset" and report.get("relations"):
            keepers = set()
            for pair in report["relations"]:
                keepers.add(pair["newer"] if pair["relation"] == "superset"
                            else pair["older"])
            seen_pairs = set()
            for pair in report["relations"]:
                ids = (pair["older"], pair["newer"])
                if ids in seen_pairs:
                    continue
                seen_pairs.add(ids)
                keep = pair["newer"] if pair["relation"] == "superset" else pair["older"]
                drop = pair["older"] if keep == pair["newer"] else pair["newer"]
                if drop in keepers:
                    continue
                dropped = items.get(drop, {})
                size = int(dropped.get("bytes") or 0)
                rows.append({
                    "group": "version",
                    "ids": [pair["older"], pair["newer"]],
                    "policy": policy,
                    "keep": [keep],
                    "drop": [{"id": drop, "bytes": size,
                              "reason": "keep_superset: the other member is the "
                                        "more complete version"}],
                    "notify": [],
                    "reclaimable": size,
                    "automatic": True,
                    "relation": pair["relation"],
                })
        return {"policy": policy, "groups": rows,
                "reclaimable": sum(row["reclaimable"] for row in rows)}

    # ── notifications and the sanitation tracker (PART 427) ──────────────
    def _notification_path(self) -> Path:
        return self.root / "notifications.jsonl"

    def _read_notifications(self) -> list:
        path = self._notification_path()
        if not path.is_file():
            return []
        rows = []
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
        except OSError:
            return []
        return rows

    def _write_notifications(self, rows: list) -> None:
        path = self._notification_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text("\n".join(json.dumps(row, sort_keys=True) for row in rows)
                       + ("\n" if rows else ""), encoding="utf-8")
        tmp.replace(path)

    @staticmethod
    def _notification_id(kind: str, policy: str, ids: Iterable[str]) -> str:
        body = "%s|%s|%s" % (kind, policy, ",".join(sorted(str(i) for i in ids)))
        return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]

    def _append_notification(self, kind: str, title: str, detail: str,
                             ids: Iterable[str], byte_count: int = 0,
                             policy: str = "") -> str:
        """Upsert one notification by (kind, policy, ids). Caller holds the lock."""
        wanted = [str(i) for i in ids if i]
        ident = self._notification_id(kind, policy, wanted)
        rows = self._read_notifications()
        now = time.time()
        for row in rows:
            if row.get("id") == ident:
                row.update({"title": title, "detail": detail, "ids": wanted,
                            "bytes": int(byte_count or 0), "updated_at": now,
                            "policy": policy, "active": True})
                break
        else:
            rows.append({"id": ident, "kind": kind, "title": title,
                         "detail": detail, "ids": wanted,
                         "bytes": int(byte_count or 0), "created_at": now,
                         "updated_at": now, "read": False, "active": True,
                         "policy": policy})
        self._write_notifications(rows)
        return ident

    def notifications(self, include_read: bool = True) -> dict:
        with self._locked():
            rows = self._read_notifications()
        active = [row for row in rows if row.get("active", True)]
        shown = [row for row in active if include_read or not row.get("read")]
        shown.sort(key=lambda row: float(row.get("updated_at") or 0), reverse=True)
        return {"items": shown, "unread": sum(1 for row in active if not row.get("read")),
                "active": len(active)}

    def mark_notification(self, ident: str, read: bool = True) -> dict:
        with self._locked():
            rows = self._read_notifications()
            for row in rows:
                if row.get("id") == ident:
                    row["read"] = bool(read)
                    row["updated_at"] = time.time()
                    self._write_notifications(rows)
                    return row
        raise ShelfError("unknown notification: %s" % ident)

    def track_sanitation(self, policy: str = "keep_superset") -> dict:
        """Price the whole shelf under a policy and record its recommendations.

        A scan stays read-only with respect to the items; this writes only the
        notification ledger and the last-report snapshot, so an operator can
        see what is recommended without the shelf changing. Previous sanitation
        rows are marked inactive first, so a resolved duplicate stops nagging.
        """
        report = self.duplicates()
        recommendation = self.recommend(policy)
        groups = recommendation["groups"]
        with self._locked():
            rows = self._read_notifications()
            for row in rows:
                if str(row.get("kind") or "").startswith("sanitation_"):
                    row["active"] = False
            self._write_notifications(rows)
            for group in groups:
                drops = group.get("drop") or []
                notices = group.get("notify") or []
                if drops:
                    ids = [row.get("id") for row in drops]
                    kind = "sanitation_drop"
                    title = "%d duplicate(s) recommended for the trash" % len(ids)
                    detail = ("Policy %s would keep %s and move %s to the trash."
                              % (policy, ", ".join(group.get("keep") or []),
                                 ", ".join(str(i) for i in ids)))
                    self._append_notification(kind, title, detail, ids,
                                              group.get("reclaimable") or 0, policy)
                elif notices:
                    kind = "sanitation_notify"
                    title = "%d duplicate(s) recommended for review" % len(notices)
                    detail = ("Policy %s names %s for review and drops nothing."
                              % (policy, ", ".join(str(i) for i in notices)))
                    self._append_notification(kind, title, detail, notices,
                                              group.get("reclaimable") or 0, policy)
            snapshot = {
                "schema": 1,
                "generated_at": time.time(),
                "policy": policy,
                "counts": report.get("counts") or {},
                "reclaimable": recommendation.get("reclaimable") or 0,
                "groups": groups[:200],
                "similar": (report.get("similar") or [])[:200],
            }
            tmp = self.root / "sanitation.json.tmp"
            tmp.write_text(json.dumps(snapshot, indent=1), encoding="utf-8")
            tmp.replace(self.root / "sanitation.json")
        return {"policy": policy, "groups": len(groups),
                "notifications": sum(1 for group in groups
                                     if group.get("drop") or group.get("notify")),
                "unread": self.notifications()["unread"],
                "reclaimable": recommendation.get("reclaimable") or 0,
                "similar": len(report.get("similar") or [])}

    def record_use(self, run_id: str, ref_ids: Iterable[str]) -> None:
        ids = [r for r in ref_ids if r]
        if not ids:
            return
        stamp = time.time()
        with self._locked():
            data = self._load()
            for ref_id in ids:
                item = data["items"].get(ref_id)
                if not item:
                    continue
                item["last_used_run"] = run_id
                item["uses"] = int(item.get("uses", 0)) + 1
            self._save(data)
            with (self.root / "usage.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"run_id": run_id, "ids": ids,
                                         "at": stamp}) + "\n")

    def context_for(self, max_chars: int = 12000, report: Optional[dict] = None) -> list[dict]:
        """The shelf as generator context. Only `ready` items are included, and
        the total is truncated at `max_chars` with a named remainder.

        Two costs and one truth are handled here, because this method became
        live in PART 329 and was only ever exercised by its own tests before:

        * a file is read at most `remaining` characters, not in full and then
          sliced — a shelf of large documents must not be fully read to fill a
          12 000-character block;
        * once the budget is spent the remaining items are counted, not read;
        * a `ready` item whose text file is gone or unreadable is `skipped`, and
          `report` receives it by id. It is not silently dropped: "ready" is a
          claim about the item, and a claim the store can no longer honour is a
          fact the caller needs.
        """
        blocks: list[dict] = []
        used = 0
        omitted = 0
        skipped: list[str] = []
        for record in self.list(status="ready"):
            remaining = max_chars - used
            if remaining <= 0:
                omitted += 1
                continue
            if not record.text_path:
                skipped.append(record.id)
                continue
            path = self.root / record.text_path
            if not path.exists():
                skipped.append(record.id)
                continue
            try:
                with path.open("r", encoding="utf-8", errors="replace") as handle:
                    text = handle.read(remaining)
                    truncated = bool(handle.read(1))
            except OSError:
                skipped.append(record.id)
                continue
            blocks.append({
                "id": record.id, "title": record.title, "kind": record.kind,
                "origin": record.url or record.title,
                "text": text,
                "truncated": truncated,
            })
            used += len(text)
        if omitted and blocks:
            # The remainder is reported on the last block rather than as a block
            # of its own: a synthetic row with no id would be filtered out by
            # every consumer and the truncation would go unmentioned.
            blocks[-1]["omitted"] = omitted
        if report is not None:
            report.update({"omitted": omitted, "skipped": skipped, "chars": used})
        return blocks

    def stats(self) -> dict:
        data = self._load()
        items = data["items"].values()
        by_status: dict[str, int] = {}
        by_kind: dict[str, int] = {}
        for item in items:
            by_status[item.get("status", "?")] = by_status.get(item.get("status", "?"), 0) + 1
            by_kind[item.get("kind", "?")] = by_kind.get(item.get("kind", "?"), 0) + 1
        live = [i for i in items if i.get("status") != "removed"]
        return {
            "items": len(live),
            "bytes": self._total_bytes(data["items"]),
            "by_status": by_status,
            "by_kind": by_kind,
            "saved_searches": len([row for row in data.get("saved_searches") or []
                                   if isinstance(row, dict) and row.get("id")]),
            "max_saved_searches": MAX_SAVED_SEARCHES,
            "max_items": self.max_items,
            "max_bytes": self.max_bytes,
        }


def render_context_block(blocks: Iterable[dict]) -> tuple[str, list[str]]:
    """Format shelf blocks for the generator prompt.

    Returns (text, ids). The ids are what `record_use` stores, so a run can be
    asked later exactly which references it consumed. An empty shelf yields an
    empty string, and the caller then adds no references section at all — an
    empty heading would imply material that is not there.
    """
    rows = [b for b in blocks if b.get("id")]
    if not rows:
        return "", []
    lines = ["", "## CURATED REFERENCES (user-vouched; cite by id)", ""]
    for block in rows:
        lines.append("### %s — %s" % (block["id"], block["title"]))
        if block.get("origin"):
            lines.append("source: %s" % (block["origin"],))
        lines.append(block["text"])
        if block.get("truncated"):
            lines.append("[truncated in this context]")
        if block.get("omitted"):
            lines.append("[%d more curated item(s) not included in this context]"
                         % block["omitted"])
        lines.append("")
    return "\n".join(lines), [b["id"] for b in rows]


def _guess_mime(suffix: str) -> str:
    table = {
        ".txt": "text/plain", ".md": "text/markdown", ".html": "text/html",
        ".htm": "text/html", ".json": "application/json", ".pdf": "application/pdf",
        ".csv": "text/csv", ".png": "image/png", ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
        ".svg": "image/svg+xml", ".py": "text/x-python",
    }
    return table.get(suffix, "application/octet-stream")


def shelf_root_for(config: dict) -> Path:
    """Where the curated shelf lives, without touching the filesystem.

    Precedence: an active design workspace (one-shot ``--workspace`` or
    ``workspace.json`` mode=design) receives the curated corpus; otherwise
    ``$ADVERGE_LIBRARY``, else the configured ``references.dir``. A relative
    ``references.dir`` that does not exist beside the caller resolves under the
    XDG state root. An invalid active workspace binding raises
    :class:`adverge.workspace.WorkspaceError`; it never falls back to user mode.
    Shared by :func:`shelf_from_config` and by callers that only need to test
    existence, so a shelf the operator dropped into their own data directory is
    never skipped by a checkout-relative check.
    """
    import os

    from adverge.workspace import active_design_workspace

    workspace = active_design_workspace()
    if workspace is not None:
        return workspace
    override = os.environ.get("ADVERGE_LIBRARY", "").strip()
    if override:
        return Path(override).expanduser()
    block = (config or {}).get("references", {}) or {}
    raw = block.get("dir", "references")
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute() and not candidate.exists():
        from adverge.paths import state_location
        candidate = state_location(candidate)
    return candidate


def shelf_from_config(config: dict) -> CuratedStore:
    """Build a store from the root config's `references` block."""
    block = (config or {}).get("references", {}) or {}
    return CuratedStore(shelf_root_for(config), block)
