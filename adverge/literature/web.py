"""Portable JSON/base64 request handlers for literature endpoints.

Each handler returns ``(http_status, payload)``: status 200 with the persisted
run, or 400 with ``{"error": ..., "fields": [...]}``. Transport adapters (stdlib
`wiki_server`, FastAPI, the study ingestion bridge) keep their own HTTP vocabulary
and security guards; this module owns the shared upload/validation behavior.
"""
from __future__ import annotations

import base64
import binascii
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Mapping, Tuple

from . import citations, datasets, store
from .schemas import SchemaError, normalise_schema_definition

MAX_FILES = 50
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024


def failure(fields: List[str], reason: str = "validation_failed",
            status: int = 400) -> Tuple[int, Dict[str, Any]]:
    return status, {"error": reason, "fields": list(fields)}


def decode_files(entries: Any) -> Tuple[List[Tuple[str, bytes]], List[Dict[str, Any]]]:
    files: List[Tuple[str, bytes]] = []
    refused: List[Dict[str, Any]] = []
    if entries is None:
        return files, refused
    if not isinstance(entries, list):
        return files, [{"name": "?", "reason": "files must be a list"}]
    total = 0
    if len(entries) > MAX_FILES:
        refused.append({"name": "?", "reason": "more than %d files supplied" % MAX_FILES})
        entries = entries[:MAX_FILES]
    for entry in entries:
        if not isinstance(entry, Mapping):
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


def write_temp(files: List[Tuple[str, bytes]], directory: Path) -> List[Path]:
    paths: List[Path] = []
    for name, raw in files:
        target = directory / Path(name).name
        target.write_bytes(raw)
        paths.append(target)
    return paths


def status() -> Dict[str, Any]:
    return {"service": "literature", **store.status()}


def list_citations(limit: int = 25) -> Dict[str, Any]:
    return {"runs": store.list_runs("citations", max(1, int(limit)))}


def list_datasets(limit: int = 25) -> Dict[str, Any]:
    return {"runs": store.list_runs("datasets", max(1, int(limit)))}


def get_citation(run_id: str) -> Tuple[int, Any]:
    ident = str(run_id or "").strip()
    if not ident:
        return failure(["id"])
    found = store.load_run("citations", ident)
    if found is None:
        return 404, {"error": "unknown_run", "fields": [ident]}
    return 200, found


def get_dataset(run_id: str) -> Tuple[int, Any]:
    ident = str(run_id or "").strip()
    if not ident:
        return failure(["id"])
    found = store.load_run("datasets", ident)
    if found is None:
        return 404, {"error": "unknown_run", "fields": [ident]}
    return 200, found


def check_citations(body: Any) -> Tuple[int, Any]:
    if not isinstance(body, Mapping):
        return failure(["body"])
    text = body.get("text")
    entries = body.get("files")
    cited_entries = body.get("cited_pdfs") or []
    if text is None and not entries:
        return failure(["text", "files"], "provide manuscript text or a file")
    manuscript_files, refused = decode_files(entries or [])
    cited_files, cited_refused = decode_files(cited_entries)
    refused.extend(cited_refused)
    if entries and not manuscript_files and refused:
        return failure(["files"], "no readable manuscript file")
    try:
        with tempfile.TemporaryDirectory(prefix="pf-literature-") as workdir:
            work = Path(workdir)
            cited_paths = write_temp(cited_files, work)
            if text is not None:
                name = Path(str(body.get("name") or "input.md")).name or "input.md"
                audit = citations.run_citation_audit(
                    text=str(text), name=name, cited_pdfs=cited_paths,
                    offline=bool(body.get("offline")),
                    use_model=bool(body.get("use_model")))
            else:
                manuscript = write_temp(manuscript_files[:1], work)[0]
                audit = citations.run_citation_audit(
                    path=manuscript, cited_pdfs=cited_paths,
                    offline=bool(body.get("offline")),
                    use_model=bool(body.get("use_model")))
            stored = store.save_run("citations", audit)
    except SchemaError as exc:
        return failure(["artifact"], str(exc))
    except Exception as exc:  # noqa: BLE001
        return 500, {"error": "citation_audit_failed", "fields": [type(exc).__name__],
                     "reason": str(exc)[:300]}
    if refused:
        stored = {**stored, "refused_files": refused}
    return 200, stored


def handle_request(method: str, route: str, body: Any = None) -> Tuple[int, Any]:
    """Dispatch one literature API path for stdlib/HTTP adapters.

    Accepts both ``/api/literature/...`` and the ``/api/v3/literature/...``
    alias. Returns ``(status, payload)``; unknown paths are 404 and wrong
    methods are 405 so a transport never needs a second route table.
    """
    path = str(route or "").split("?", 1)[0].rstrip("/")
    path = path.replace("/api/v3/literature", "/api/literature", 1)
    method = str(method or "GET").upper()
    if method == "GET":
        if path == "/api/literature/status":
            return 200, status()
        if path == "/api/literature/citations/list":
            return 200, list_citations()
        if path == "/api/literature/datasets/list":
            return 200, list_datasets()
        if path.startswith("/api/literature/"):
            return 405, {"error": "method_not_allowed", "fields": [path]}
        return 404, {"error": "not_found", "fields": [path]}
    if method == "POST":
        if path == "/api/literature/citations/check":
            return check_citations(body)
        if path == "/api/literature/citations/get":
            return get_citation(str((body or {}).get("id") or "")
                                if isinstance(body, Mapping) else "")
        if path == "/api/literature/datasets/curate":
            return curate_dataset(body)
        if path == "/api/literature/datasets/get":
            return get_dataset(str((body or {}).get("id") or "")
                               if isinstance(body, Mapping) else "")
        if path.startswith("/api/literature/"):
            return 405, {"error": "method_not_allowed", "fields": [path]}
        return 404, {"error": "not_found", "fields": [path]}
    return 405, {"error": "method_not_allowed", "fields": [path]}


def curate_dataset(body: Any) -> Tuple[int, Any]:
    if not isinstance(body, Mapping):
        return failure(["body"])
    schema = body.get("schema")
    if schema is None:
        return failure(["schema"])
    entries = body.get("files")
    text = body.get("text")
    if not entries and text is None:
        return failure(["files", "text"], "provide source files or text")
    files, refused = decode_files(entries or [])
    if entries and not files and refused:
        return failure(["files"], "; ".join(item.get("reason", "") for item in refused[:3]))
    try:
        normalise_schema_definition(schema)
        with tempfile.TemporaryDirectory(prefix="pf-literature-") as workdir:
            work = Path(workdir)
            paths = write_temp(files, work)
            if text is not None:
                target = work / (Path(str(body.get("name") or "source.txt")).name or "source.txt")
                target.write_text(str(text), encoding="utf-8")
                paths.append(target)
            curation = datasets.curate_dataset(
                paths, schema, forward_fill=bool(body.get("forward_fill", True)))
            stored = store.save_run("datasets", curation)
    except SchemaError as exc:
        return failure(["schema"], str(exc))
    except Exception as exc:  # noqa: BLE001
        return 500, {"error": "dataset_curation_failed", "fields": [type(exc).__name__],
                     "reason": str(exc)[:300]}
    if refused:
        stored = {**stored, "refused_files": refused}
    return 200, stored
