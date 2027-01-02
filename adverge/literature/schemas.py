"""Strict schema and invariant validation for literature artifacts.

The validators are deliberately dependency-free: every stage boundary can be
checked in tests and on disk without a model or network. A failure means the
producer emitted a malformed or contradictory artifact; callers must not treat
it as a warning.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping

CITATION_EXTRACTION_SCHEMA = "adverge.literature.citation_extraction/1"
CITATION_VERIFICATION_SCHEMA = "adverge.literature.citation_verification/1"
CITATION_FACT_CHECK_SCHEMA = "adverge.literature.citation_fact_check/1"
DATASET_CURATION_SCHEMA = "adverge.literature.dataset_curation/1"

CITATION_VERDICTS = ("CORRECT", "MINOR_INCONSISTENCY", "MAJOR_INCONSISTENCY",
                     "SKIPPED", "UNVERIFIED")
FACT_VERDICTS = ("SUPPORTED", "INCONCLUSIVE", "NO_FULLTEXT", "SKIPPED")
MATCH_FIELDS = ("title", "authors", "year", "journal", "pages", "doi")
MATCH_RATINGS = ("yes", "partial", "no", "n/a")
RESOURCE_TYPES = ("paper", "book", "dataset", "software", "blog", "web",
                  "preprint", "other", "unknown")
FIELD_TYPES = ("string", "number", "integer", "boolean", "date", "enum")


class SchemaError(ValueError):
    """A literature artifact violates its declared schema or invariants."""

    def __init__(self, errors: Iterable[str]):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors[:12]))


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_string_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_reference(row: Any, index: int) -> List[str]:
    errors: List[str] = []
    where = "references[%d]" % index
    if not isinstance(row, Mapping):
        return [where + " must be an object"]
    ident = row.get("id")
    if not _nonempty(ident):
        errors.append(where + ".id must be a non-empty string")
    if not isinstance(row.get("title"), str):
        errors.append(where + ".title must be a string")
    if not _is_string_list(row.get("authors")):
        errors.append(where + ".authors must be a list of strings")
    year = row.get("year")
    if year is not None and (not _is_int(year) or year < 1000 or year > 9999):
        errors.append(where + ".year must be a 4-digit integer or null")
    for key in ("venue", "volume", "pages", "doi", "raw"):
        if not isinstance(row.get(key), str):
            errors.append("%s.%s must be a string" % (where, key))
    if not _is_string_list(row.get("urls")):
        errors.append(where + ".urls must be a list of strings")
    if row.get("resource_type") not in RESOURCE_TYPES:
        errors.append(where + ".resource_type must be one of %s"
                      % (RESOURCE_TYPES,))
    number = row.get("number")
    if number is not None and (not _is_int(number) or number < 0):
        errors.append(where + ".number must be a non-negative integer or null")
    return errors


def validate_claim(row: Any, index: int, reference_ids: Iterable[str]) -> List[str]:
    errors: List[str] = []
    where = "claims[%d]" % index
    if not isinstance(row, Mapping):
        return [where + " must be an object"]
    if not _nonempty(row.get("id")):
        errors.append(where + ".id must be a non-empty string")
    if row.get("ref_id") not in set(reference_ids):
        errors.append(where + ".ref_id does not name a reference")
    for key in ("citing_quote", "claim_text", "general_context"):
        if not isinstance(row.get(key), str):
            errors.append("%s.%s must be a string" % (where, key))
    if not _nonempty(row.get("claim_text")):
        errors.append(where + ".claim_text must be non-empty")
    for key in ("unambiguously_attributed", "directly_verifiable"):
        if not isinstance(row.get(key), bool):
            errors.append("%s.%s must be a boolean" % (where, key))
    span = row.get("citing_span")
    if not (isinstance(span, list) and len(span) == 2
            and all(_is_int(item) and item >= 0 for item in span)
            and span[0] <= span[1]):
        errors.append(where + ".citing_span must be [start, end] offsets")
    page = row.get("citing_page")
    if page is not None and (not _is_int(page) or page < 1):
        errors.append(where + ".citing_page must be a positive integer or null")
    if not isinstance(row.get("attribution_reason"), str):
        errors.append(where + ".attribution_reason must be a string")
    return errors


def validate_extraction(document: Any) -> List[str]:
    errors: List[str] = []
    if not isinstance(document, Mapping):
        return ["extraction must be an object"]
    if document.get("schema") != CITATION_EXTRACTION_SCHEMA:
        errors.append("extraction.schema must be %s" % CITATION_EXTRACTION_SCHEMA)
    source = document.get("source")
    if not isinstance(source, Mapping) or not _nonempty(source.get("name")):
        errors.append("extraction.source.name must be a non-empty string")
    references = document.get("references")
    if not isinstance(references, list):
        errors.append("extraction.references must be a list")
        references = []
    seen_refs = set()
    for index, row in enumerate(references):
        errors.extend(validate_reference(row, index))
        ident = row.get("id") if isinstance(row, Mapping) else None
        if ident:
            if ident in seen_refs:
                errors.append("duplicate reference id: %s" % ident)
            seen_refs.add(ident)
    claims = document.get("claims")
    if not isinstance(claims, list):
        errors.append("extraction.claims must be a list")
        claims = []
    seen_claims = set()
    for index, row in enumerate(claims):
        errors.extend(validate_claim(row, index, seen_refs))
        ident = row.get("id") if isinstance(row, Mapping) else None
        if ident:
            if ident in seen_claims:
                errors.append("duplicate claim id: %s" % ident)
            seen_claims.add(ident)
    return errors


def validate_verification(document: Any, extraction: Mapping[str, Any]) -> List[str]:
    errors: List[str] = []
    if not isinstance(document, Mapping):
        return ["verification must be an object"]
    if document.get("schema") != CITATION_VERIFICATION_SCHEMA:
        errors.append("verification.schema must be %s" % CITATION_VERIFICATION_SCHEMA)
    refs = {row.get("id"): row for row in (extraction.get("references") or [])
            if isinstance(row, Mapping) and row.get("id")}
    rows = document.get("references")
    if not isinstance(rows, list):
        return errors + ["verification.references must be a list"]
    seen = set()
    for index, row in enumerate(rows):
        where = "verification.references[%d]" % index
        if not isinstance(row, Mapping):
            errors.append(where + " must be an object")
            continue
        ident = row.get("id")
        if ident not in refs:
            errors.append(where + ".id does not name an extracted reference")
        if ident in seen:
            errors.append("duplicate verification row for %s" % ident)
        seen.add(ident)
        verdict = row.get("verdict")
        if verdict not in CITATION_VERDICTS:
            errors.append(where + ".verdict must be one of %s" % (CITATION_VERDICTS,))
        match = row.get("match")
        if not isinstance(match, Mapping):
            errors.append(where + ".match must be an object")
        else:
            for field in MATCH_FIELDS:
                if match.get(field) not in MATCH_RATINGS:
                    errors.append("%s.match.%s must be one of %s"
                                  % (where, field, MATCH_RATINGS))
        if not _is_string_list(row.get("notes")):
            errors.append(where + ".notes must be a list of strings")
        matched = row.get("matched_record")
        if matched is not None and not isinstance(matched, Mapping):
            errors.append(where + ".matched_record must be an object or null")
        if verdict in ("MINOR_INCONSISTENCY", "MAJOR_INCONSISTENCY",
                       "SKIPPED", "UNVERIFIED") and not (row.get("notes") or []):
            errors.append(where + ".notes must explain %s" % verdict)
        if verdict == "CORRECT" and isinstance(match, Mapping):
            if any(match.get(field) == "no" for field in MATCH_FIELDS):
                errors.append(where + ".CORRECT cannot carry a 'no' field match")
        if verdict == "SKIPPED" and not _nonempty(row.get("skipped_reason")):
            errors.append(where + ".SKIPPED requires skipped_reason")
    missing = sorted(set(refs) - seen)
    if missing:
        errors.append("verification is missing references: %s" % ", ".join(missing))
    return errors


def validate_fact_check(document: Any, extraction: Mapping[str, Any]) -> List[str]:
    errors: List[str] = []
    if not isinstance(document, Mapping):
        return ["fact_check must be an object"]
    if document.get("schema") != CITATION_FACT_CHECK_SCHEMA:
        errors.append("fact_check.schema must be %s" % CITATION_FACT_CHECK_SCHEMA)
    claims = {row.get("id"): row for row in (extraction.get("claims") or [])
              if isinstance(row, Mapping) and row.get("id")}
    rows = document.get("claims")
    if not isinstance(rows, list):
        return errors + ["fact_check.claims must be a list"]
    seen = set()
    for index, row in enumerate(rows):
        where = "fact_check.claims[%d]" % index
        if not isinstance(row, Mapping):
            errors.append(where + " must be an object")
            continue
        claim_id = row.get("claim_id")
        claim = claims.get(claim_id)
        if claim is None:
            errors.append(where + ".claim_id does not name an extracted claim")
        elif row.get("ref_id") != claim.get("ref_id"):
            errors.append(where + ".ref_id does not match the claim's ref_id")
        if claim_id in seen:
            errors.append("duplicate fact_check row for %s" % claim_id)
        seen.add(claim_id)
        verdict = row.get("verdict")
        if verdict not in FACT_VERDICTS:
            errors.append(where + ".verdict must be one of %s" % (FACT_VERDICTS,))
        if not _nonempty(row.get("rationale")):
            errors.append(where + ".rationale must be non-empty")
        coords = row.get("coords")
        if coords is not None and not (
                isinstance(coords, list) and len(coords) == 3
                and all(_is_int(item) and item >= 1 for item in coords)):
            errors.append(where + ".coords must be [section, paragraph, sentence] or null")
        quote = row.get("quote")
        if not isinstance(quote, str):
            errors.append(where + ".quote must be a string")
        if row.get("quote_verified") is not True and row.get("quote_verified") is not False:
            errors.append(where + ".quote_verified must be a boolean")
        if verdict == "SUPPORTED":
            if coords is None or not _nonempty(quote) or row.get("quote_verified") is not True:
                errors.append(where + " SUPPORTED requires coords, a resolved quote and quote_verified=true")
            if not _nonempty(row.get("fulltext_source")):
                errors.append(where + " SUPPORTED requires fulltext_source")
        if verdict == "INCONCLUSIVE" and _nonempty(quote) and row.get("quote_verified") is not True:
            errors.append(where + " a non-empty quote must be verified")
        if row.get("checked_by") not in ("deterministic", "model", "none"):
            errors.append(where + ".checked_by must be deterministic|model|none")
    missing = sorted(set(claims) - seen)
    if missing:
        errors.append("fact_check is missing claims: %s" % ", ".join(missing))
    return errors


def validate_citation_audit(extraction: Mapping[str, Any],
                            verification: Mapping[str, Any],
                            fact_check: Mapping[str, Any]) -> List[str]:
    errors = validate_extraction(extraction)
    if errors:
        return errors
    errors.extend(validate_verification(verification, extraction))
    errors.extend(validate_fact_check(fact_check, extraction))
    return errors


# ---------------------------------------------------------------------------
# Dataset curation
# ---------------------------------------------------------------------------

def normalise_schema_definition(raw: Any) -> Dict[str, Any]:
    """Accept a concise schema file and return the canonical field list.

    Supported forms:
      * ``{"fields": [{"name": ..., "type": ...}, ...], ...}``
      * ``{"fields": {"site": {"type": "string"}, ...}}``
      * ``{"site": {"type": "string"}, ...}``
      * ``["site", "age"]`` (all strings)
    Raises ``SchemaError`` for malformed definitions.
    """
    errors: List[str] = []
    title = "Curated dataset"
    fields_raw: Any = raw
    extra: Dict[str, Any] = {}
    if isinstance(raw, Mapping):
        if "fields" in raw:
            fields_raw = raw.get("fields")
            title = str(raw.get("title") or title)
            for key in ("description", "record_id", "forward_fill", "sources"):
                if key in raw:
                    extra[key] = raw[key]
        elif all(isinstance(value, Mapping) for value in raw.values()) and raw:
            fields_raw = raw
    items: List[Dict[str, Any]] = []
    if isinstance(fields_raw, Mapping):
        iterator = [{"name": key, **(value if isinstance(value, Mapping) else {"type": value})}
                    for key, value in fields_raw.items()]
    elif isinstance(fields_raw, list):
        iterator = []
        for index, value in enumerate(fields_raw):
            if isinstance(value, str):
                iterator.append({"name": value})
            elif isinstance(value, Mapping):
                iterator.append(dict(value))
            else:
                errors.append("fields[%d] must be a string or object" % index)
    else:
        iterator = []
        errors.append("schema must define fields as a list or object")
    seen = set()
    for index, item in enumerate(iterator):
        if not isinstance(item, Mapping):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            errors.append("fields[%d].name is required" % index)
            continue
        if name in seen:
            errors.append("duplicate field name: %s" % name)
            continue
        seen.add(name)
        field_type = str(item.get("type") or "string").strip().lower()
        if field_type not in FIELD_TYPES:
            errors.append("field %s has unsupported type %r" % (name, field_type))
        entry: Dict[str, Any] = {
            "name": name,
            "type": field_type,
            "description": str(item.get("description") or ""),
            "unit": str(item.get("unit") or ""),
            "required": bool(item.get("required", False)),
        }
        aliases = item.get("aliases") or []
        if not isinstance(aliases, list):
            aliases = [aliases]
        entry["aliases"] = [str(alias) for alias in aliases if str(alias).strip()]
        if field_type == "enum":
            values = item.get("values") or []
            if not isinstance(values, list) or not values:
                errors.append("enum field %s requires a non-empty values list" % name)
            entry["values"] = [str(value) for value in values]
        items.append(entry)
    if errors:
        raise SchemaError(errors)
    if not items:
        raise SchemaError(["schema defines no fields"])
    return {"title": title, "fields": items, **extra}


def validate_dataset_record(row: Any, fields: Iterable[Mapping[str, Any]],
                            index: int) -> List[str]:
    errors: List[str] = []
    where = "records[%d]" % index
    field_names = {str(field["name"]) for field in fields}
    if not isinstance(row, Mapping):
        return [where + " must be an object"]
    if not _nonempty(row.get("id")):
        errors.append(where + ".id must be non-empty")
    if not _nonempty(row.get("source")):
        errors.append(where + ".source must be non-empty")
    values = row.get("values")
    if not isinstance(values, Mapping):
        errors.append(where + ".values must be an object")
    else:
        extra = sorted(set(values) - field_names)
        if extra:
            errors.append(where + " has values outside the schema: %s" % extra)
    provenance = row.get("provenance")
    if not isinstance(provenance, Mapping):
        errors.append(where + ".provenance must be an object")
    else:
        for field_name, entry in provenance.items():
            if field_name not in field_names:
                errors.append("%s.provenance names unknown field %s" % (where, field_name))
            if not isinstance(entry, Mapping):
                errors.append("%s.provenance.%s must be an object" % (where, field_name))
                continue
            if not isinstance(entry.get("quote"), str):
                errors.append("%s.provenance.%s.quote must be a string" % (where, field_name))
            if not isinstance(entry.get("location"), Mapping):
                errors.append("%s.provenance.%s.location must be an object" % (where, field_name))
            if not isinstance(entry.get("verified"), bool):
                errors.append("%s.provenance.%s.verified must be a boolean" % (where, field_name))
    if row.get("status") not in ("verified", "warning"):
        errors.append(where + ".status must be verified|warning")
    if not _is_string_list(row.get("warnings")):
        errors.append(where + ".warnings must be a list of strings")
    return errors


def validate_dataset_result(document: Any) -> List[str]:
    errors: List[str] = []
    if not isinstance(document, Mapping):
        return ["dataset result must be an object"]
    if document.get("schema") != DATASET_CURATION_SCHEMA:
        errors.append("dataset.schema must be %s" % DATASET_CURATION_SCHEMA)
    schema_def = document.get("schema_definition")
    if not isinstance(schema_def, Mapping) or not isinstance(schema_def.get("fields"), list):
        return errors + ["dataset.schema_definition.fields must be a list"]
    fields = schema_def["fields"]
    for index, field in enumerate(fields):
        if not isinstance(field, Mapping) or not _nonempty(field.get("name")):
            errors.append("schema_definition.fields[%d] is malformed" % index)
    records = document.get("records")
    if not isinstance(records, list):
        return errors + ["dataset.records must be a list"]
    seen = set()
    for index, row in enumerate(records):
        errors.extend(validate_dataset_record(row, fields, index))
        ident = row.get("id") if isinstance(row, Mapping) else None
        if ident:
            if ident in seen:
                errors.append("duplicate record id: %s" % ident)
            seen.add(ident)
    summary = document.get("summary")
    if not isinstance(summary, Mapping):
        errors.append("dataset.summary must be an object")
    elif summary.get("records") != len(records):
        errors.append("dataset.summary.records does not match records length")
    return errors


def assert_valid_citation_audit(extraction: Mapping[str, Any],
                                verification: Mapping[str, Any],
                                fact_check: Mapping[str, Any]) -> None:
    errors = validate_citation_audit(extraction, verification, fact_check)
    if errors:
        raise SchemaError(errors)


def assert_valid_dataset(document: Mapping[str, Any]) -> None:
    errors = validate_dataset_result(document)
    if errors:
        raise SchemaError(errors)
