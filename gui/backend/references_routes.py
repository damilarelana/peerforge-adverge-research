#!/usr/bin/env python3
"""Curated-source API for the stdlib GUI router (PART 316 §316.7.3).

`gui/backend/main.py` is a stdlib-only router: each route is a handler that
takes a parsed JSON body (or None) and returns `(status, payload)`. This module
supplies the curated-source routes in that shape and exports
`ROUTES_EXTENSION`, which `main.py` merges into `ROUTES` at import time.

Contract notes, each one a deliberate choice:

* **No multipart.** The stdlib router parses JSON only, so an upload arrives as
  `{"files": [{"name": ..., "content_b64": ...}]}`. The server decodes base64,
  enforces `MAX_FILES_PER_REQUEST` and `MAX_UPLOAD_BYTES`, and returns every
  refused file with its reason. A browser that cannot read a file reports the
  failure itself; nothing is silently dropped.
* **No query parsing.** Filters that need an argument are POST bodies, so the
  same handler works behind any router that hands it a dict.
* **No parsing here.** Each handler calls `CuratedStore` and returns the stored
  record. The client never decides what an item means, which is what keeps the
  preview and the save from disagreeing.
* **One file per request is the normal path (PART 323 §323.2).** The batch shape
  survives because it costs nothing to keep, but the workspace posts one file at
  a time so a twenty-file selection cannot build a body larger than the router
  will read, and so one bad file cannot fail the other nineteen. `MAX_UPLOAD_BYTES`
  is the ceiling for a single request, chosen at 96 MiB: a 64 MiB file is
  85 MiB once base64-encoded, so the item limit is still reachable and the
  request limit can never be.
* **Links arrive in batches of up to 50 (PART 323 §323.6).** Sequential fetches,
  per-URL refusals, never one failure aborting the rest.
"""

from __future__ import annotations

import base64
import binascii
import tempfile
from pathlib import Path

from adverge.references import curated

MAX_FILES_PER_REQUEST = 20
MAX_UPLOAD_BYTES = 96 * 1024 * 1024
MAX_LINKS_PER_REQUEST = 50


def _ok(payload: dict) -> tuple[int, dict]:
    return 200, {"status": 200, "payload": payload}


def _bad(fields: list[str], reason: str = "validation_failed") -> tuple[int, dict]:
    return 400, {"status": 400, "error": reason, "fields": list(fields)}


def _missing(payload_id: str) -> tuple[int, dict]:
    return 404, {"status": 404, "error": "unknown_item", "fields": [payload_id]}


def _store() -> curated.CuratedStore:
    from adverge.config.loader import load_global_config

    return curated.shelf_from_config(load_global_config())


def h_references_list(body):
    store = _store()
    filters = body if isinstance(body, dict) else {}
    return _ok({"items": [r.as_dict() for r in store.list(
        kind=filters.get("kind"), status=filters.get("status"),
        tag=filters.get("tag"), include_removed=bool(filters.get("include_removed")))],
        "stats": store.stats(),
        # GAP-MEM-03: the saved-query strip and the shelf list are one read, so
        # a reload cannot show a strip from a different index version.
        "saved_searches": store.list_searches()})


def h_references_stats(_body):
    return _ok(_store().stats())


def h_references_upload(body):
    if not isinstance(body, dict) or not isinstance(body.get("files"), list):
        return _bad(["files"])
    files = body["files"]
    added: list[dict] = []
    refused: list[dict] = []
    if len(files) > MAX_FILES_PER_REQUEST:
        refused.extend({"name": str(f.get("name", "?")),
                        "reason": "request exceeded %d files" % MAX_FILES_PER_REQUEST}
                       for f in files[MAX_FILES_PER_REQUEST:])
        files = files[:MAX_FILES_PER_REQUEST]
    store = _store()
    total = 0
    with tempfile.TemporaryDirectory(prefix="pf-shelf-upload-") as workdir:
        for entry in files:
            name = Path(str(entry.get("name", "upload.bin"))).name or "upload.bin"
            encoded = entry.get("content_b64")
            if not isinstance(encoded, str) or not encoded:
                refused.append({"name": name, "reason": "content_b64 is missing"})
                continue
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError) as exc:
                refused.append({"name": name, "reason": "not valid base64: %s" % exc})
                continue
            total += len(raw)
            if total > MAX_UPLOAD_BYTES:
                refused.append({"name": name,
                                "reason": "request exceeded %d bytes" % MAX_UPLOAD_BYTES})
                continue
            target = Path(workdir) / name
            target.write_bytes(raw)
            try:
                added.append(store.add_file(target, origin="upload").as_dict())
            except curated.ShelfError as exc:
                refused.append({"name": name, "reason": str(exc)})
    return _ok({"added": added, "refused": refused})


def h_references_link(body):
    if not isinstance(body, dict) or not isinstance(body.get("url"), str):
        return _bad(["url"])
    try:
        record = _store().add_link(body["url"], tags=body.get("tags") or [],
                                   notes=body.get("notes") or "")
    except curated.ShelfError as exc:
        return _bad(["url"], str(exc))
    return _ok(record.as_dict())


def h_references_retry(body):
    if not isinstance(body, dict) or not isinstance(body.get("id"), str):
        return _bad(["id"])
    try:
        return _ok(_store().retry_link(body["id"]).as_dict())
    except curated.ShelfError as exc:
        return _missing(str(exc))


def h_references_remove(body):
    if not isinstance(body, dict) or not isinstance(body.get("id"), str):
        return _bad(["id"])
    try:
        return _ok(_store().remove(body["id"]).as_dict())
    except curated.ShelfError as exc:
        return _missing(str(exc))


def h_references_tags(body):
    if not isinstance(body, dict) or not isinstance(body.get("id"), str):
        return _bad(["id"])
    try:
        return _ok(_store().update(body["id"], tags=body.get("tags"),
                                   notes=body.get("notes")).as_dict())
    except curated.ShelfError as exc:
        return _missing(str(exc))


def h_references_text(body):
    if not isinstance(body, dict) or not isinstance(body.get("id"), str):
        return _bad(["id"])
    store = _store()
    try:
        record = store.get(body["id"])
    except curated.ShelfError as exc:
        return _missing(str(exc))
    limit = int(body.get("max_chars") or 20000)
    if not record.text_path:
        return _ok({"id": record.id, "text": "", "truncated": False,
                    "note": "no text extracted; the item is stored as an attachment only"})
    path = store.root / record.text_path
    if not path.exists():
        return _ok({"id": record.id, "text": "", "truncated": False,
                    "note": "extracted text file is missing from the shelf"})
    text = path.read_text(encoding="utf-8", errors="replace")
    return _ok({"id": record.id, "text": text[:limit], "truncated": len(text) > limit})


def h_references_links(body):
    """Add many links in one call (PART 323 §323.6).

    Sequential on the server: a pasted reading list of nine pages must not open
    nine sockets at once, and one slow host must not fail the batch. Every URL
    that could not be fetched comes back in `refused` with its reason.
    """
    if not isinstance(body, dict) or not isinstance(body.get("urls"), list):
        return _bad(["urls"])
    urls = [str(u) for u in body["urls"] if isinstance(u, (str, int, float))]
    if not urls:
        return _bad(["urls"], "no_links_given")
    try:
        added, refused = _store().add_links(urls, tags=body.get("tags") or [],
                                            notes=body.get("notes") or "",
                                            limit=MAX_LINKS_PER_REQUEST)
    except curated.ShelfError as exc:
        return _bad(["urls"], str(exc))
    return _ok({"added": [r.as_dict() for r in added], "refused": refused})


def h_references_patterns(_body):
    """Return the last distilled pattern document (does not re-distil)."""
    from adverge.references import distill

    store = _store()
    document = distill.load_patterns(store)
    if document is None:
        return _ok({"patterns": [], "per_source": {}, "produced_at": None,
                    "note": "no distillation has been produced for this shelf yet"})
    return _ok(document)


def h_references_distill(_body):
    """Re-distil the shelf now and return the document."""
    from adverge.references import distill

    store = _store()
    try:
        return _ok(distill.distill_store(store))
    except distill.DistillError as exc:
        return _bad(["references.dir"], str(exc))


# ── saved searches (GAP-MEM-03) ─────────────────────────────────────────────


def h_references_search_save(body):
    """Bookmark one query (idempotent by the query itself)."""
    if not isinstance(body, dict) or not str(body.get("query") or "").strip():
        return _bad(["query"])
    filters = body.get("filters")
    try:
        saved = _store().save_search(
            str(body["query"]), label=body.get("label") or "",
            filters=filters if isinstance(filters, dict) else None)
    except curated.ShelfError as exc:
        return _bad(["query"], str(exc))
    return _ok(saved)


def h_references_search_list(_body):
    return _ok({"saved_searches": _store().list_searches()})


def h_references_search_run(body):
    """Mark a saved query used and return it for the surface that runs it."""
    if not isinstance(body, dict) or not str(body.get("id") or "").strip():
        return _bad(["id"])
    try:
        return _ok(_store().run_search(str(body["id"])))
    except curated.ShelfError as exc:
        return _missing(str(exc))


def h_references_search_remove(body):
    if not isinstance(body, dict) or not str(body.get("id") or "").strip():
        return _bad(["id"])
    try:
        return _ok(_store().remove_search(str(body["id"])))
    except curated.ShelfError as exc:
        return _missing(str(exc))


# ── DOI -> open access (GAP-CITE-08) ────────────────────────────────────────


def h_references_doi(body):
    """Resolve a DOI to metadata and its best legal open-access URL.

    A read, never a write to the shelf. The DOI is validated before any request
    so a typo is a 400 naming the field, and the answer is the resolver's own
    bounded record: `status` is `found`, `no_oa` or `unavailable`, and
    `unavailable` always carries a `reason` (no Unpaywall email configured, an
    unknown DOI, a network error) rather than an invented link. `refresh: true`
    skips the cache.
    """
    from adverge.config.loader import load_global_config
    from adverge.references import doi as doi_mod

    if not isinstance(body, dict):
        return _bad(["doi"])
    raw = body.get("doi") if body.get("doi") is not None else body.get("url")
    try:
        doi = doi_mod.normalize_doi(raw)
    except doi_mod.DoiError as exc:
        return _bad(["doi"], str(exc))
    try:
        result = doi_mod.resolve_doi(
            doi, config=load_global_config(), refresh=bool(body.get("refresh")))
    except doi_mod.DoiError as exc:  # defensive: normalize already ran
        return _bad(["doi"], str(exc))
    return _ok(result)


# ── Semantic Scholar citation graph (GAP-CITE-03) ──────────────────────────


def _int_or(value, default: int, low: int, high: int) -> int:
    """A bounded integer from a request body, or the default. Never 500s."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(number, high))


def _graph_attachment_keys(graph: dict, source_id: str) -> list[str]:
    """The keys the report's claim map may look this graph up by.

    The report looks a claim up by the record's own `id` (`doi:…`, `pmid:…`), so
    the artifact carries every identifier the provider returned, in the
    spellings the session uses. A caller-supplied `source_id` is used verbatim.
    """
    keys = []

    def add(value) -> None:
        text = str(value or "").strip()
        if text and text not in keys:
            keys.append(text)

    add(source_id)
    add(graph.get("paper_id"))
    external = (graph.get("paper") or {}).get("external_ids") or {}
    for prefix, name in (("doi", "doi"), ("pmid", "pubmed"),
                         ("arxiv", "arxiv")):
        value = str(external.get(name) or "").strip()
        if not value:
            continue
        add("%s:%s" % (prefix, value))
        add("%s:%s" % (prefix.upper(), value))
    return keys[:8]


def h_references_citation_graph(body):
    """Read one paper's citation graph, and optionally attach it to a task.

    A read of Semantic Scholar, never a shelf write. `id` accepts a DOI, PMID,
    arXiv id or paperId (see `adverge/references/s2_client.py`); the answer is
    the client's bounded record: `status` is `ok` or `unavailable` with a reason,
    the paper and the citing contexts are provider fields, and a failed
    citations read is reported as `citing_status: unavailable` rather than an
    empty list that would read as "nobody cites this".

    When `task_id` is supplied the graph is written beside the task as
    `citation_graph.json` and the report is rebuilt from the session state, so
    the claim map's `citing_contexts` / `literature_verification` fields become
    available. `source_id` may name the record's id in that task (it defaults to
    every identifier the provider returned).
    """
    from adverge.config.loader import load_global_config
    from adverge.references import s2_client

    if not isinstance(body, dict):
        return _bad(["id"])
    raw = body.get("id")
    if raw in (None, ""):
        raw = body.get("doi") if body.get("doi") is not None else body.get("paper_id")
    try:
        paper_id = s2_client.normalize_paper_id(raw)
    except s2_client.S2Error as exc:
        return _bad(["id"], str(exc))
    config = load_global_config()
    graph = s2_client.citation_graph(
        paper_id, config=config,
        max_citing=_int_or(body.get("max_citing"), s2_client.MAX_CITING, 1,
                           s2_client.MAX_CITING),
        max_recommendations=_int_or(body.get("max_recommendations"),
                                    s2_client.MAX_RECOMMENDATIONS, 1,
                                    s2_client.MAX_RECOMMENDATIONS),
        refresh=bool(body.get("refresh")))
    payload = dict(graph)
    task_id = str(body.get("task_id") or "").strip()
    if task_id:
        from adverge.retrieval.session import tasks_root

        task_dir = tasks_root() / task_id
        if not task_dir.is_dir():
            return 404, {"status": 404, "error": "unknown_task",
                         "fields": ["task_id"]}
        keys = _graph_attachment_keys(graph, str(body.get("source_id") or ""))
        document = {
            "schema_version": s2_client.GRAPH_SCHEMA_VERSION,
            "generated_at": graph.get("fetched_at") or 0.0,
            "provider": "semantic_scholar",
            "papers": {key: graph for key in keys},
            "skipped": [],
        }
        s2_client.write_citation_graph(task_dir, document)
        rebuilt = False
        try:
            from adverge.retrieval import report as report_mod

            rebuilt = report_mod.enrich_report(task_dir) is not None
        except Exception:  # noqa: BLE001 - a report rebuild is a surface, not a gate
            rebuilt = False
        payload["attached"] = {"task_id": task_id,
                               "citation_graph": s2_client.GRAPH_NAME,
                               "report_rebuilt": rebuilt}
    return _ok(payload)


def h_references_duplicates(body):
    """Every group of items that are one document, and what a policy would drop.

    Four keys, four questions: `exact` (same bytes), `canonical` (same link),
    `text` (same extracted text under another name), `relations` (one text a
    superset or subset of the other). `recommendation` is the same groups with a
    keep/drop decision under `policy`, and never deletes.
    """
    payload = body if isinstance(body, dict) else {}
    policy = str(payload.get("policy") or "notify_only")
    store = _store()
    try:
        report = store.duplicates()
        report["recommendation"] = store.recommend(policy)
        if payload.get("semantic"):
            semantic = store.semantic_candidates()
            report["cross_host_semantic_candidates"] = semantic.get("candidates", [])
            report["semantic"] = {key: semantic.get(key) for key in
                                  ("ok", "unavailable", "reason", "model",
                                   "threshold", "count") if key in semantic}
    except (curated.ShelfError, ValueError) as exc:
        return _bad(["policy"], str(exc))
    return _ok(report)


def h_references_notifications(body):
    """`action`: `list` (default), `read`, `track`.

    `list` and `read` are read/bookkeeping; `track` prices the whole shelf under
    a policy and writes the recommendation ledger. No action here deletes an
    item or moves one to the trash.
    """
    payload = body if isinstance(body, dict) else {}
    action = str(payload.get("action") or "list")
    store = _store()
    try:
        if action == "list":
            return _ok(store.notifications(
                include_read=bool(payload.get("include_read", True))))
        if action == "read":
            return _ok(store.mark_notification(str(payload.get("id") or ""),
                                               bool(payload.get("read", True))))
        if action == "track":
            return _ok(store.track_sanitation(
                str(payload.get("policy") or "keep_superset")))
        return _bad(["action"], "unknown action")
    except (curated.ShelfError, ValueError) as exc:
        return _bad(["id"], str(exc))


def h_references_trash(body):
    """`action`: `list` (default), `restore`, `purge`, `empty`, `expire`.

    A removed item keeps its bytes. `purge` deletes one; `empty` purges every
    trashed item; `expire` applies the 30-day deadline early. Nothing here
    touches an item that is not already trashed.
    """
    payload = body if isinstance(body, dict) else {}
    action = str(payload.get("action") or "list")
    store = _store()
    try:
        if action == "list":
            rows = [row.as_dict() for row in
                    store.list(status="removed", include_removed=True)]
            return _ok({"items": rows, "count": len(rows),
                        "retention_days": 30})
        if action == "restore":
            return _ok(store.restore(str(payload.get("id") or "")).as_dict())
        if action == "purge":
            return _ok(store.purge(str(payload.get("id") or "")))
        if action == "empty":
            return _ok(store.purge_expired(days=0))
        if action == "expire":
            days = float(payload.get("days") or 30)
            return _ok(store.purge_expired(days=days))
        return _bad(["action"], "unknown action")
    except (curated.ShelfError, ValueError) as exc:
        return _bad(["id"], str(exc))


ROUTES_EXTENSION = {
    "references/citation-graph": {"method": "POST",
                                  "path": "/api/v3/references/citation-graph",
                                  "handler": h_references_citation_graph},
    # The same handler answers GET so a host that cannot send a body (a browser
    # address bar, a health-style probe) still reaches the read. The router has
    # no query parser, which is a deliberate simplification: a bodyless GET gets
    # the 400 that names `id`.
    "references/citation-graph/get": {"method": "GET",
                                      "path": "/api/v3/references/citation-graph",
                                      "handler": h_references_citation_graph},
    "references/links": {"method": "POST", "path": "/api/v3/references/links",
                         "handler": h_references_links},
    "references/patterns": {"method": "GET", "path": "/api/v3/references/patterns",
                            "handler": h_references_patterns},
    "references/distill": {"method": "POST", "path": "/api/v3/references/distill",
                           "handler": h_references_distill},
    "references/doi": {"method": "POST", "path": "/api/v3/references/doi",
                       "handler": h_references_doi},
    "references/search/save": {"method": "POST",
                               "path": "/api/v3/references/search/save",
                               "handler": h_references_search_save},
    "references/search/list": {"method": "GET",
                               "path": "/api/v3/references/search/list",
                               "handler": h_references_search_list},
    "references/search/list/post": {"method": "POST",
                                    "path": "/api/v3/references/search/list",
                                    "handler": h_references_search_list},
    "references/search/run": {"method": "POST",
                              "path": "/api/v3/references/search/run",
                              "handler": h_references_search_run},
    "references/search/remove": {"method": "POST",
                                 "path": "/api/v3/references/search/remove",
                                 "handler": h_references_search_remove},
    "references/list": {"method": "GET", "path": "/api/v3/references/list",
                        "handler": h_references_list},
    # The same handler answers POST so a filter that needs an argument
    # (`include_removed`) can be expressed at all: this router has no query
    # parser, which is a deliberate simplification, not an oversight.
    "references/list/filtered": {"method": "POST", "path": "/api/v3/references/list",
                                 "handler": h_references_list},
    "references/stats": {"method": "GET", "path": "/api/v3/references/stats",
                         "handler": h_references_stats},
    "references/upload": {"method": "POST", "path": "/api/v3/references/upload",
                          "handler": h_references_upload},
    "references/link": {"method": "POST", "path": "/api/v3/references/link",
                        "handler": h_references_link},
    "references/retry": {"method": "POST", "path": "/api/v3/references/retry",
                         "handler": h_references_retry},
    "references/remove": {"method": "POST", "path": "/api/v3/references/remove",
                          "handler": h_references_remove},
    "references/tags": {"method": "POST", "path": "/api/v3/references/tags",
                        "handler": h_references_tags},
    "references/text": {"method": "POST", "path": "/api/v3/references/text",
                        "handler": h_references_text},
    "references/duplicates": {"method": "POST",
                              "path": "/api/v3/references/duplicates",
                              "handler": h_references_duplicates},
    "references/duplicates/get": {"method": "GET",
                                  "path": "/api/v3/references/duplicates",
                                  "handler": h_references_duplicates},
    "references/notifications": {"method": "POST",
                                 "path": "/api/v3/references/notifications",
                                 "handler": h_references_notifications},
    "references/trash": {"method": "POST",
                         "path": "/api/v3/references/trash",
                         "handler": h_references_trash},
}
