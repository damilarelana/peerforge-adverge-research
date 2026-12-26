#!/usr/bin/env python3
"""Literature API routes for the stdlib GUI router.

All uploads arrive as JSON with base64 content so the router's single-body
contract stays intact. Runs are persisted under the user state root; the API
never accepts an arbitrary filesystem path from a page.
"""
from __future__ import annotations

import base64
import binascii
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

from adverge.literature import citations, datasets, store
from adverge.literature.schemas import SchemaError, normalise_schema_definition

MAX_FILES = 50
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024


def _ok(payload: dict, status: int = 200) -> tuple[int, dict]:
    return status, {"status": status, "payload": payload}


def _bad(fields: List[str], reason: str = "validation_failed") -> tuple[int, dict]:
    return 400, {"status": 400, "error": reason, "fields": list(fields)}


def _missing(ident: str) -> tuple[int, dict]:
    return 404, {"status": 404, "error": "unknown_run", "fields": [ident]}


def _decode_files(entries: Any) -> Tuple[List[Tuple[str, bytes]], List[dict]]:
    files: List[Tuple[str, bytes]] = []
    refused: List[dict] = []
    if not isinstance(entries, list):
        return files, [{"name": "?", "reason": "files must be a list"}]
    total = 0
    for entry in entries[:MAX_FILES + 1]:
        if not isinstance(entry, dict):
            refused.append({"name": "?", "reason": "file entry must be an object"})
            continue
        name = Path(str(entry.get("name") or "upload.bin")).name or "upload.bin"
        encoded = entry.get("content_b64")
        if not isinstance(encoded, str) or not encoded:
            refused.append({"name": name, "reason": "content_b64 is missing"})
            continue
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as exc:
            refused.append({"name": name, "reason": "not valid base64: %s" % exc})
            continue
        if len(raw) > MAX_FILE_BYTES:
            refused.append({"name": name, "reason": "file exceeds %d bytes" % MAX_FILE_BYTES})
            continue
        total += len(raw)
        if total > MAX_TOTAL_BYTES:
            refused.append({"name": name, "reason": "request exceeds %d bytes" % MAX_TOTAL_BYTES})
            continue
        files.append((name, raw))
    return files, refused


def _write_temp(files: List[Tuple[str, bytes]], directory: Path) -> List[Path]:
    paths: List[Path] = []
    for name, raw in files:
        target = directory / Path(name).name
        target.write_bytes(raw)
        paths.append(target)
    return paths


def h_literature_status(_body):
    return _ok({"service": "literature", **store.status()})


def h_citations_check(body):
    if not isinstance(body, dict):
        return _bad(["body"])
    text = body.get("text")
    entries = body.get("files")
    cited_entries = body.get("cited_pdfs") or []
    if text is None and not entries:
        return _bad(["text", "files"], "provide manuscript text or a file")
    manuscript_files, refused = _decode_files(entries or [])
    cited_files, cited_refused = _decode_files(cited_entries)
    refused.extend(cited_refused)
    if entries and not manuscript_files and refused:
        return _bad(["files"], "no readable manuscript file")
    try:
        with tempfile.TemporaryDirectory(prefix="pf-literature-api-") as workdir:
            work = Path(workdir)
            cited_paths = _write_temp(cited_files, work)
            if text is not None:
                name = Path(str(body.get("name") or "input.md")).name or "input.md"
                audit = citations.run_citation_audit(
                    text=str(text), name=name, cited_pdfs=cited_paths,
                    offline=bool(body.get("offline")), use_model=bool(body.get("use_model")))
            else:
                manuscript = _write_temp(manuscript_files[:1], work)[0]
                audit = citations.run_citation_audit(
                    path=manuscript, cited_pdfs=cited_paths,
                    offline=bool(body.get("offline")), use_model=bool(body.get("use_model")))
            stored = store.save_run("citations", audit)
    except SchemaError as exc:
        return _bad(["artifact"], str(exc))
    except Exception as exc:  # noqa: BLE001 - API refusal names the failure class
        return 500, {"status": 500, "error": "citation_audit_failed",
                     "fields": [type(exc).__name__], "reason": str(exc)[:300]}
    if refused:
        stored = {**stored, "refused_files": refused}
    return _ok(stored)


def h_citations_list(_body):
    return _ok({"runs": store.list_runs("citations", 25)})


def h_citations_get(body):
    ident = str((body or {}).get("id") or "").strip() if isinstance(body, dict) else ""
    if not ident:
        return _bad(["id"])
    found = store.load_run("citations", ident)
    if found is None:
        return _missing(ident)
    return _ok(found)


def h_datasets_curate(body):
    if not isinstance(body, dict):
        return _bad(["body"])
    schema = body.get("schema")
    if schema is None:
        return _bad(["schema"])
    entries = body.get("files")
    text = body.get("text")
    if not entries and text is None:
        return _bad(["files", "text"], "provide source files or text")
    files, refused = _decode_files(entries or [])
    if entries and not files and refused:
        return _bad(["files"], "; ".join(item.get("reason", "") for item in refused[:3]))
    try:
        normalise_schema_definition(schema)
        with tempfile.TemporaryDirectory(prefix="pf-literature-api-") as workdir:
            work = Path(workdir)
            paths = _write_temp(files, work)
            if text is not None:
                target = work / (Path(str(body.get("name") or "source.txt")).name or "source.txt")
                target.write_text(str(text), encoding="utf-8")
                paths.append(target)
            curation = datasets.curate_dataset(
                paths, schema, forward_fill=bool(body.get("forward_fill", True)))
            stored = store.save_run("datasets", curation)
    except SchemaError as exc:
        return _bad(["schema"], str(exc))
    except Exception as exc:  # noqa: BLE001
        return 500, {"status": 500, "error": "dataset_curation_failed",
                     "fields": [type(exc).__name__], "reason": str(exc)[:300]}
    if refused:
        stored = {**stored, "refused_files": refused}
    return _ok(stored)


def h_datasets_list(_body):
    return _ok({"runs": store.list_runs("datasets", 25)})


def h_datasets_get(body):
    ident = str((body or {}).get("id") or "").strip() if isinstance(body, dict) else ""
    if not ident:
        return _bad(["id"])
    found = store.load_run("datasets", ident)
    if found is None:
        return _missing(ident)
    return _ok(found)


ROUTES_EXTENSION = {
    "literature/status": {"method": "GET", "path": "/api/v3/literature/status",
                          "handler": h_literature_status},
    "literature/citations/check": {"method": "POST", "path": "/api/v3/literature/citations/check",
                                   "handler": h_citations_check},
    "literature/citations/list": {"method": "GET", "path": "/api/v3/literature/citations/list",
                                  "handler": h_citations_list},
    "literature/citations/get": {"method": "POST", "path": "/api/v3/literature/citations/get",
                                 "handler": h_citations_get},
    "literature/datasets/curate": {"method": "POST", "path": "/api/v3/literature/datasets/curate",
                                   "handler": h_datasets_curate},
    "literature/datasets/list": {"method": "GET", "path": "/api/v3/literature/datasets/list",
                                 "handler": h_datasets_list},
    "literature/datasets/get": {"method": "POST", "path": "/api/v3/literature/datasets/get",
                                "handler": h_datasets_get},
}
