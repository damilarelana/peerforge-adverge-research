"""Dataset curation: schema-first extraction with deterministic provenance."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .parsers import (TABULAR_SUFFIXES, flatten_document, load_document,
                      read_tabular_source, text_document)
from .schemas import (DATASET_CURATION_SCHEMA, SchemaError,
                      assert_valid_dataset, normalise_schema_definition)

MAX_SOURCES = 200
MAX_FIELDS = 200
MAX_RECORDS = 10000


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def _header_matches(header: Any, field: Mapping[str, Any]) -> bool:
    probe = _key(header)
    if not probe:
        return False
    names = [field.get("name")] + list(field.get("aliases") or [])
    return any(probe == _key(name) for name in names if name)


def _normalise_value(raw: Any, field: Mapping[str, Any]) -> Tuple[Any, Optional[str]]:
    """Return (normalized value, warning-or-None); never invent a value."""
    text = str(raw if raw is not None else "").strip()
    field_type = field.get("type") or "string"
    try:
        if field_type == "number":
            cleaned = text.replace(",", "")
            match = re.search(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", cleaned)
            if not match:
                return text, "type_mismatch:number"
            return float(match.group(0)), None
        if field_type == "integer":
            cleaned = text.replace(",", "")
            match = re.search(r"[-+]?\d+(?:\.\d+)?", cleaned)
            if not match:
                return text, "type_mismatch:integer"
            value = float(match.group(0))
            if not value.is_integer():
                return text, "type_mismatch:integer"
            return int(value), None
        if field_type == "boolean":
            low = text.lower()
            if low in ("true", "yes", "y", "1", "t"):
                return True, None
            if low in ("false", "no", "n", "0", "f"):
                return False, None
            return text, "type_mismatch:boolean"
        if field_type == "enum":
            allowed = [str(value) for value in (field.get("values") or [])]
            for option in allowed:
                if text.casefold() == option.casefold():
                    return option, None
            return text, "value_not_in_enum"
        if field_type == "date":
            return text, None
        return text, None
    except (TypeError, ValueError):
        return text, "type_mismatch:%s" % field_type


def _normalise_ws(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _verify_quote(quote: str, source_text: str) -> bool:
    if not quote or not source_text:
        return False
    return _normalise_ws(quote) in _normalise_ws(source_text)


def _find_pdf_bbox(pdf_path: str, page_number: Optional[int], quote: str) -> Optional[List[float]]:
    if not pdf_path or not page_number or not quote or not str(pdf_path).lower().endswith(".pdf"):
        return None
    try:
        import fitz  # type: ignore
    except Exception:
        return None
    try:
        with fitz.open(str(pdf_path)) as document:
            page = document[int(page_number) - 1]
            rects = page.search_for(_normalise_ws(quote)[:200]) or page.search_for(str(quote)[:200])
            if rects:
                rect = rects[0]
                return [float(rect.x0), float(rect.y0), float(rect.x1), float(rect.y1)]
    except Exception:
        return None
    return None


def _tabular_records(source: Mapping[str, Any], schema_definition: Mapping[str, Any],
                     forward_fill: bool) -> Tuple[List[Dict[str, Any]], List[str]]:
    fields = list(schema_definition.get("fields") or [])
    records: List[Dict[str, Any]] = []
    warnings: List[str] = []
    source_name = str(source.get("name") or "")
    for sheet in source.get("sheets") or []:
        rows = [[str(cell) for cell in row] for row in (sheet.get("rows") or [])]
        if not rows:
            continue
        sheet_name = str(sheet.get("name") or "sheet")
        header = rows[0]
        column_map: Dict[int, Mapping[str, Any]] = {}
        for col_index, cell in enumerate(header):
            for field in fields:
                if _header_matches(cell, field):
                    column_map[col_index] = field
                    break
        if not column_map:
            # Positional fallback for headerless tables: fields map by index.
            for col_index in range(min(len(header), len(fields))):
                column_map[col_index] = fields[col_index]
            warnings.append("%s/%s: no header matched schema fields; used positional mapping"
                            % (source_name, sheet_name))
        cell_lookup: Dict[str, str] = {}
        cell_ref_by_pos: Dict[Tuple[int, int], str] = {}
        for cell in sheet.get("cells") or []:
            ref = str(cell.get("cell") or "")
            cell_lookup[ref] = str(cell.get("value") or "")
            cell_ref_by_pos[(int(cell.get("row") or 0), int(cell.get("column") or 0))] = ref
        last_values: Dict[str, Dict[str, Any]] = {}
        for row_index in range(1, len(rows)):
            row = rows[row_index]
            row_number = row_index + 1
            if not any(str(cell).strip() for cell in row):
                continue
            values: Dict[str, Any] = {}
            provenance: Dict[str, Dict[str, Any]] = {}
            row_warnings: List[str] = []
            non_empty = 0
            for col_index, field in column_map.items():
                if col_index >= len(row):
                    continue
                raw = str(row[col_index] or "")
                field_name = str(field.get("name"))
                if raw.strip():
                    non_empty += 1
                    normalized, warning = _normalise_value(raw, field)
                    cell_ref = cell_ref_by_pos.get((row_number, col_index + 1), "")
                    location = {
                        "source": source_name, "sheet": sheet_name,
                        "row": row_number, "column": header[col_index] if col_index < len(header) else "",
                        "cell": cell_ref,
                    }
                    provenance[field_name] = {
                        "quote": raw, "location": location, "verified": False,
                        "raw_value": raw,
                    }
                    values[field_name] = normalized
                    if warning:
                        row_warnings.append("%s:%s" % (field_name, warning))
                    last_values[field_name] = {"value": normalized, "raw": raw,
                                               "provenance": dict(provenance[field_name])}
                elif forward_fill and field_name in last_values:
                    previous = last_values[field_name]
                    values[field_name] = previous["value"]
                    inherited = dict(previous["provenance"])
                    inherited["location"] = dict(inherited.get("location") or {})
                    inherited["forward_filled"] = True
                    inherited["forward_filled_from_row"] = inherited["location"].get("row")
                    inherited["verified"] = False
                    provenance[field_name] = inherited
                    # Verified later against the origin cell, not the blank cell.
            if not values or non_empty == 0:
                continue
            records.append({
                "id": "rec-%d" % (len(records) + 1),
                "source": source_name,
                "sheet": sheet_name,
                "row": row_number,
                "values": values,
                "provenance": provenance,
                "verified": False,
                "warnings": row_warnings,
                "_cell_lookup": cell_lookup,
            })
    return records, warnings


def _extract_labeled_block(text: str, schema_definition: Mapping[str, Any],
                           page: Optional[int]) -> List[Dict[str, Any]]:
    fields = list(schema_definition.get("fields") or [])
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    if not lines:
        return []
    rows: List[Dict[str, Any]] = []
    current_values: Dict[str, Any] = {}
    current_provenance: Dict[str, Dict[str, Any]] = {}
    warnings: List[str] = []
    def flush() -> None:
        nonlocal current_values, current_provenance, warnings
        if current_values:
            rows.append({"values": dict(current_values),
                         "provenance": dict(current_provenance),
                         "warnings": list(warnings),
                         "page": page})
        current_values = {}
        current_provenance = {}
        warnings = []
    for line in lines:
        matched = False
        match = re.match(r"^\s*([^:=]{1,80}?)\s*[:=]\s*(.+?)\s*$", line)
        if match:
            label, raw = match.group(1), match.group(2)
            for field in fields:
                if _header_matches(label, field):
                    name = str(field.get("name"))
                    if name in current_values:
                        flush()
                    normalized, warning = _normalise_value(raw, field)
                    current_values[name] = normalized
                    if warning:
                        warnings.append("%s:%s" % (name, warning))
                    current_provenance[name] = {
                        "quote": raw,
                        "location": {"source": "", "page": page, "line": line},
                        "verified": False,
                    }
                    matched = True
                    break
        if not matched:
            continue
    flush()
    return rows


def _text_records(document: Mapping[str, Any], schema_definition: Mapping[str, Any]
                  ) -> Tuple[List[Dict[str, Any]], List[str]]:
    records: List[Dict[str, Any]] = []
    warnings: List[str] = []
    source_name = str(document.get("name") or "")
    page_text = {
        int(p.get("page") or 1): str(p.get("text") or "")
        for p in (document.get("pages") or [])
    }
    for page in document.get("pages") or []:
        page_number = int(page.get("page") or 1)
        blocks = [str(block) for block in (page.get("blocks") or []) if str(block).strip()]
        if not blocks:
            blocks = [str(page.get("text") or "")]
        # A PDF often emits each line as its own block; parse the page stream
        # as one unit so four labeled fields become one record, not four.
        extracted = _extract_labeled_block("\n".join(blocks), schema_definition, page_number)
        for item in extracted:
            provenance = item.get("provenance") or {}
            for entry in provenance.values():
                entry["location"]["source"] = source_name
            records.append({
                "id": "rec-%d" % (len(records) + 1),
                "source": source_name,
                "page": page_number,
                "values": item.get("values") or {},
                "provenance": provenance,
                "verified": False,
                "warnings": list(item.get("warnings") or []),
                "_page_text": page_text,
            })
    return records, warnings


def _records_from_extractor(extractor: Callable[..., Any], source: Any,
                            schema_definition: Mapping[str, Any]) -> List[Dict[str, Any]]:
    raw = extractor(source, schema_definition)
    if isinstance(raw, Mapping):
        raw = raw.get("records") or raw.get("rows") or []
    if not isinstance(raw, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        out.append({
            "values": dict(item.get("values") or {}),
            "provenance": dict(item.get("provenance") or {}),
            "warnings": list(item.get("warnings") or []),
        })
    return out


def curate_dataset(sources: Sequence[Any], schema: Any, *,
                   forward_fill: bool = True,
                   extractor: Optional[Callable[..., Any]] = None,
                   pdf_bbox: bool = True) -> Dict[str, Any]:
    """Run schema-first curation over one or more sources and verify provenance."""
    schema_definition = normalise_schema_definition(schema)
    fields = list(schema_definition.get("fields") or [])
    if len(fields) > MAX_FIELDS:
        raise SchemaError(["schema exceeds %d fields" % MAX_FIELDS])
    source_list = list(sources or [])
    if len(source_list) > MAX_SOURCES:
        raise SchemaError(["too many sources (max %d)" % MAX_SOURCES])
    all_records: List[Dict[str, Any]] = []
    per_source: List[Dict[str, Any]] = []
    source_text_cache: Dict[str, Dict[int, str]] = {}
    pdf_paths: Dict[str, str] = {}
    for source_entry in source_list:
        if isinstance(source_entry, Mapping):
            name = str(source_entry.get("name") or "source.txt")
            if source_entry.get("path"):
                path = Path(source_entry["path"])
                data = str(path)
            else:
                content = source_entry.get("content")
                if content is None:
                    content = source_entry.get("text") or ""
                path = None
                data = str(content)
        else:
            path = Path(source_entry)
            name = path.name
            data = str(path)
        source_summary: Dict[str, Any] = {"name": name, "records": 0, "warnings": []}
        if extractor is not None:
            try:
                items = _records_from_extractor(extractor, data if path is None else str(path),
                                                schema_definition)
            except Exception as exc:  # noqa: BLE001 - named source warning
                source_summary["warnings"].append("extractor_error:%s" % type(exc).__name__)
                items = []
            source_text = data if path is None else ""
            cell_lookup: Dict[str, str] = {}
            page_text: Dict[int, str] = {1: source_text}
            for item in items:
                visible_values = {str(key): value for key, value in (item.get("values") or {}).items()}
                provenance: Dict[str, Dict[str, Any]] = {}
                for field_name, entry in (item.get("provenance") or {}).items():
                    if not isinstance(entry, Mapping):
                        continue
                    provenance[str(field_name)] = {
                        "quote": str(entry.get("quote") or ""),
                        "location": dict(entry.get("location") or {"source": name}),
                        "verified": False,
                    }
                all_records.append({
                    "id": "rec-%d" % (len(all_records) + 1),
                    "source": name,
                    "values": visible_values,
                    "provenance": provenance,
                    "verified": False,
                    "warnings": list(item.get("warnings") or []),
                    "_cell_lookup": cell_lookup,
                    "_page_text": page_text,
                })
                source_summary["records"] += 1
            per_source.append(source_summary)
            continue
        # Natural source loading from a path; text input is a text document.
        suffix = path.suffix.lower() if path is not None else ".txt"
        if path is not None and suffix in TABULAR_SUFFIXES:
            tabular = read_tabular_source(path)
            if tabular.get("unreadable"):
                source_summary["warnings"].append(tabular["unreadable"])
                per_source.append(source_summary)
                continue
            items, warnings = _tabular_records(tabular, schema_definition, forward_fill)
            source_summary["warnings"].extend(warnings)
        elif path is not None and suffix == ".json":
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                source_summary["warnings"].append("json_unreadable:%s" % type(exc).__name__)
                raw = None
            if isinstance(raw, Mapping) and (raw.get("records") is not None or raw.get("rows") is not None):
                raw = raw.get("records") if raw.get("records") is not None else raw.get("rows")
            items = []
            if isinstance(raw, list):
                text = path.read_text(encoding="utf-8", errors="replace")
                for row in raw:
                    if not isinstance(row, Mapping):
                        continue
                    values: Dict[str, Any] = {}
                    provenance: Dict[str, Dict[str, Any]] = {}
                    for field in fields:
                        name_field = str(field.get("name"))
                        if name_field not in row:
                            continue
                        raw_value = row[name_field]
                        normalized, warning = _normalise_value(raw_value, field)
                        values[name_field] = normalized
                        quote = str(raw_value)
                        provenance[name_field] = {
                            "quote": quote, "verified": False,
                            "location": {"source": name, "json_key": name_field},
                        }
                        if warning:
                            source_summary["warnings"].append("%s:%s" % (name_field, warning))
                    items.append({"values": values, "provenance": provenance, "warnings": []})
                source_text_cache[name] = {1: text}
            else:
                items = []
                source_summary["warnings"].append("json did not contain records/rows")
        else:
            if path is not None:
                document = load_document(path)
                if document.get("unreadable") or not document.get("pages"):
                    source_summary["warnings"].append(document.get("unreadable") or "no readable text")
                    per_source.append(source_summary)
                    continue
                if path.suffix.lower() == ".pdf":
                    pdf_paths[name] = str(path)
            else:
                document = text_document(data, name=name)
            items, warnings = _text_records(document, schema_definition)
            source_summary["warnings"].extend(warnings)
            source_text_cache[name] = {
                int(page.get("page") or 1): str(page.get("text") or "")
                for page in document.get("pages") or []
            }
        # Attach helpers used by deterministic verification, then strip them.
        for item in items:
            item.setdefault("warnings", [])
            if "page_text" not in item and source_text_cache.get(name):
                item["_page_text"] = source_text_cache[name]
            if "pdf_path" not in item and name in pdf_paths:
                item["_pdf_path"] = pdf_paths[name]
            all_records.append({
                "id": "rec-%d" % (len(all_records) + 1),
                "source": name,
                "sheet": item.get("sheet") or "",
                "row": item.get("row"),
                "page": item.get("page"),
                "values": item.get("values") or {},
                "provenance": item.get("provenance") or {},
                "verified": False,
                "warnings": list(item.get("warnings") or []),
                "_cell_lookup": item.get("_cell_lookup") or {},
                "_page_text": item.get("_page_text") or source_text_cache.get(name) or {},
                "_pdf_path": item.get("_pdf_path") or pdf_paths.get(name, ""),
            })
            source_summary["records"] += 1
        per_source.append(source_summary)

    # Deterministic value/provenance verification.
    for record in all_records:
        warnings = list(record.get("warnings") or [])
        cell_lookup = record.pop("_cell_lookup", {}) or {}
        page_text = record.pop("_page_text", {}) or {}
        pdf_path = record.pop("_pdf_path", "") or ""
        values = record.get("values") or {}
        provenance = record.get("provenance") or {}
        for field in fields:
            name_field = str(field.get("name"))
            if field.get("required") and name_field not in values:
                warnings.append("missing_required_field:%s" % name_field)
            if name_field not in values:
                continue
            entry = provenance.get(name_field)
            if not isinstance(entry, Mapping):
                warnings.append("missing_provenance:%s" % name_field)
                continue
            quote = str(entry.get("quote") or "")
            location = entry.get("location") or {}
            verified = False
            if quote:
                if cell_lookup:
                    cell_ref = str(location.get("cell") or "")
                    if cell_ref:
                        source_value = cell_lookup.get(cell_ref)
                        verified = source_value is not None and _normalise_ws(source_value) == _normalise_ws(quote)
                elif page_text:
                    page_number = int(location.get("page") or record.get("page") or 1)
                    text = page_text.get(page_number) or "\n".join(page_text.values())
                    verified = _verify_quote(quote, text)
                    if verified and pdf_path and pdf_bbox:
                        bbox = _find_pdf_bbox(pdf_path, page_number, quote)
                        if bbox:
                            location = dict(location)
                            location["bbox"] = bbox
                            entry = {**entry, "location": location}
                            provenance[name_field] = entry
                elif not cell_lookup:
                    # JSON/quotes with no searchable body cannot be verified here.
                    verified = False
            entry = dict(entry)
            entry["verified"] = bool(verified)
            provenance[name_field] = entry
            if not verified:
                warnings.append("provenance_unverified:%s" % name_field)
            if values.get(name_field) is None or (
                    isinstance(values.get(name_field), str) and not values[name_field].strip()):
                warnings.append("empty_value:%s" % name_field)
        record["provenance"] = provenance
        record["warnings"] = warnings
        record["status"] = "verified" if not warnings else "warning"
        record["verified"] = not warnings
        if len(all_records) > MAX_RECORDS:
            raise SchemaError(["dataset exceeds %d records" % MAX_RECORDS])

    summary = {
        "sources": len(per_source),
        "records": len(all_records),
        "verified": sum(1 for row in all_records if row.get("status") == "verified"),
        "warnings": sum(1 for row in all_records if row.get("status") != "verified"),
        "source_warnings": sum(len(item.get("warnings") or []) for item in per_source),
    }
    result = {
        "schema": DATASET_CURATION_SCHEMA,
        "created_at": time.time(),
        "schema_definition": schema_definition,
        "records": all_records,
        "per_source": per_source,
        "summary": summary,
    }
    assert_valid_dataset(result)
    return result


def write_dataset_artifacts(out_dir: Path | str, curation: Mapping[str, Any]) -> Dict[str, str]:
    """Write schema/records/verification JSON, per-source files and CSV export."""
    root = Path(out_dir)
    root.mkdir(parents=True, exist_ok=True)
    schema_definition = curation.get("schema_definition") or {}
    fields = [str(field.get("name")) for field in schema_definition.get("fields") or []]
    records = list(curation.get("records") or [])
    paths = {
        "schema": root / "schema.json",
        "records": root / "records.json",
        "verification": root / "verification.json",
        "csv": root / "records.csv",
        "curation": root / "dataset_curation.json",
    }
    _atomic_write(paths["schema"], json.dumps(schema_definition, indent=2, sort_keys=True) + "\n")
    _atomic_write(paths["records"], json.dumps(records, indent=2, sort_keys=True) + "\n")
    _atomic_write(paths["verification"], json.dumps({
        "schema": "adverge.literature.dataset_verification/1",
        "summary": curation.get("summary") or {},
        "records": [{"id": row.get("id"), "source": row.get("source"),
                     "status": row.get("status"), "warnings": row.get("warnings"),
                     "provenance": row.get("provenance")} for row in records],
        "per_source": curation.get("per_source") or [],
    }, indent=2, sort_keys=True) + "\n")
    _atomic_write(paths["curation"], json.dumps(curation, indent=2, sort_keys=True) + "\n")
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(fields + ["source", "status", "warnings"])
    for row in records:
        values = row.get("values") or {}
        writer.writerow([values.get(name, "") for name in fields]
                        + [row.get("source"), row.get("status"),
                           "; ".join(row.get("warnings") or [])])
    _atomic_write(paths["csv"], stream.getvalue())
    per_source_root = root / "per_source"
    per_source_root.mkdir(parents=True, exist_ok=True)
    for source in curation.get("per_source") or []:
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", str(source.get("name") or "source"))[:80] or "source"
        target = per_source_root / (name + ".json")
        _atomic_write(target, json.dumps(source, indent=2, sort_keys=True) + "\n")
    return {key: str(path) for key, path in paths.items()}


def render_dataset_report(curation: Mapping[str, Any]) -> str:
    summary = curation.get("summary") or {}
    lines = [
        "Dataset curation: schema=%s" % (curation.get("schema_definition") or {}).get("title", ""),
        "sources: %s  records: %s  verified: %s  warnings: %s"
        % (summary.get("sources"), summary.get("records"), summary.get("verified"),
           summary.get("warnings")),
    ]
    for source in curation.get("per_source") or []:
        lines.append("  source %s: %s record(s)%s" % (
            source.get("name"), source.get("records"),
            " — " + "; ".join(source.get("warnings") or []) if source.get("warnings") else ""))
    for row in (curation.get("records") or [])[:20]:
        lines.append("  %s [%s/%s] %s%s" % (
            row.get("id"), row.get("source"), row.get("status"),
            json.dumps(row.get("values") or {}, ensure_ascii=False),
            " — " + "; ".join(row.get("warnings") or []) if row.get("warnings") else ""))
    if len(curation.get("records") or []) > 20:
        lines.append("  … %d more record(s)" % (len(curation.get("records") or []) - 20))
    return "\n".join(lines) + "\n"
