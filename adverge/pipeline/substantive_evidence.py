"""Deterministic substantive-evidence gate for publication approval.

This is deliberately a separate layer from the adversarial review and the
publication hash check: a technically passing review of an empty, stub or
"no research performed" artifact must not be promoted.  The gate requires
readable, non-trivial content plus at least one concrete evidence unit
(citation/link, quantitative claim, table/data row, code/tests, or a
supporting verification/record file).  It is static and source-agnostic
across the five products; non-text media is recognized as a file-backed
artifact rather than rejected merely for lacking prose.
"""
from __future__ import annotations

import csv
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

SCHEMA = "adverge.substantive_evidence/1"

DEFAULT_MIN_WORDS = 25
DEFAULT_MIN_EVIDENCE_UNITS = 1
DEFAULT_MIN_CODE_LINES = 4
DEFAULT_MIN_TABLE_ROWS = 2
DEFAULT_MIN_DATA_ROWS = 1
DEFAULT_MIN_SUPPORTING = 0

CODE_EXTENSIONS = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".rs", ".go", ".java",
    ".c", ".h", ".cc", ".cpp", ".hpp", ".cs", ".rb", ".php", ".swift",
    ".kt", ".kts", ".scala", ".lua", ".r", ".sh", ".bash", ".zsh", ".sql",
}
DATA_EXTENSIONS = {".json", ".jsonl", ".csv", ".tsv", ".yaml", ".yml", ".xml"}
MEDIA_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff",
    ".svg", ".pdf", ".mp3", ".wav", ".ogg", ".mp4", ".mov", ".webm",
    ".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".xlsx", ".xls", ".docx",
    ".pptx",
}
SKIP_DIRS = {".git", ".lake", "__pycache__", "node_modules", ".venv", "venv"}
MAX_SCAN_BYTES = 2 * 1024 * 1024

# Evidence markers.  A bare "verified" label is not enough on its own; it
# must accompany readable content and a concrete evidence unit.
CITATION_RE = re.compile(
    r"\[\d+\]|doi:\s*10\.\d{4,9}/\S+|https?://\S+|\bet al\.,?\s*\(\d{4}\)",
    re.I,
)
REFERENCE_SECTION_RE = re.compile(
    r"(?im)^#{1,6}\s*(references|sources|bibliography|citations)\b"
)
QUANT_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:%|percent|percentage points?|mg|mmol|n\s*=\s*\d+|"
    r"p\s*[<=>]\s*0?\.\d+|\d+\s*(?:rows?|records?|samples?|subjects?|trials?|"
    r"tests?|checks?|participants?))\b",
    re.I,
)
TABLE_ROW_RE = re.compile(r"^\s*\|.+\|\s*$")
TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")
CODE_FENCE_RE = re.compile(r"^\s*```")
CODE_TOKEN_RE = re.compile(
    r"\b(?:def|class|function|import|return|assert|pytest|test_[A-Za-z0-9_]+|"
    r"diff --git|fn\s+\w+|func\s+\w+|SELECT\s+|CREATE\s+TABLE|"
    r"package\s+\w+|struct\s+\w+|interface\s+\w+)\b"
)
VERIFICATION_RE = re.compile(
    r"\b(?:verified|verification|pytest|test(?:s)?\s+(?:passed|failed)|"
    r"checks?\s+(?:passed|ok)|audit(?:ed)?|replayed|reproduced)\b",
    re.I,
)
STRONG_VERIFICATION_RE = re.compile(
    r"\b(?:pytest|test(?:s)?\s+passed|checks?\s+passed|"
    r"replayed|reproduced)\b",
    re.I,
)
NO_RESEARCH_RE = re.compile(
    r"\b(?:no\s+research|no\s+results?|no\s+evidence|no\s+data|nothing\s+found|"
    r"could\s+not\s+(?:find|obtain|access)|unable\s+to\s+(?:find|obtain|access)|"
    r"insufficient\s+evidence|no\s+sources?|placeholder|lorem\s+ipsum|"
    r"tbd|todo|insert\s+.{0,30}\s+here)\b",
    re.I,
)
DEFAULT_SUPPORT_NAMES = (
    "verification.json", "fact_check.json", "citation_audit.json",
    "records.json", "records.csv", "dataset/records.json",
    "dataset/records.csv", "dataset/schema.json", "research_session.json",
    "synthesis.json", "evidence.json", "sources.json", "citations.json",
)


def _block(config: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    if not isinstance(config, Mapping):
        return {}
    direct = config.get("substantive_evidence")
    if isinstance(direct, Mapping):
        return direct
    lead = config.get("strategy_lead")
    if isinstance(lead, Mapping) and isinstance(lead.get("substantive_evidence"), Mapping):
        return lead["substantive_evidence"]
    return {}


def _int_setting(block: Mapping[str, Any], key: str, default: int, minimum: int = 0) -> int:
    value = block.get(key, default)
    try:
        return max(minimum, int(value))
    except (TypeError, ValueError):
        return default


def _read_text(path: Path) -> Tuple[str, bool]:
    try:
        raw = path.read_bytes()
    except OSError:
        return "", False
    if not raw.strip():
        return "", True
    if len(raw) > MAX_SCAN_BYTES:
        raw = raw[:MAX_SCAN_BYTES]
    try:
        return raw.decode("utf-8"), True
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace"), False


def _words(text: str) -> int:
    return len(re.findall(r"[A-Za-z][A-Za-z0-9'-]*|\d+(?:\.\d+)?", text))


def _kind(path: Optional[Path], text: str) -> str:
    suffix = path.suffix.lower() if path is not None else ""
    if suffix in MEDIA_EXTENSIONS:
        return "media"
    if suffix in CODE_EXTENSIONS:
        return "code"
    if suffix in DATA_EXTENSIONS:
        return "data"
    if "diff --git " in text[:2000]:
        return "code"
    return "report"


def _count_table_rows(text: str) -> int:
    rows = 0
    for line in text.splitlines():
        if not TABLE_ROW_RE.match(line) or TABLE_SEPARATOR_RE.match(line):
            continue
        # Header separator has dashes only; header itself is not evidence.
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            continue
        rows += 1
    return max(0, rows - 1)  # exclude the header row when present


def _code_metrics(path: Optional[Path], text: str, kind: str) -> Dict[str, int]:
    nonblank = [line for line in text.splitlines() if line.strip()]
    fenced = 0
    in_fence = False
    for line in text.splitlines():
        if CODE_FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence and line.strip():
            fenced += 1
    token_hits = len(CODE_TOKEN_RE.findall(text))
    if kind == "code":
        code_lines = len(nonblank)
    elif path is not None and CODE_FENCE_RE.search(text):
        code_lines = fenced
    else:
        code_lines = token_hits
    return {"code_lines": int(code_lines), "code_tokens": int(token_hits)}


def _data_metrics(path: Optional[Path], text: str, kind: str) -> Dict[str, Any]:
    rows = 0
    records: List[Any] = []
    if kind == "data" and path is not None:
        suffix = path.suffix.lower()
        try:
            if suffix in {".json", ".jsonl"}:
                if suffix == ".jsonl":
                    records = [json.loads(line) for line in text.splitlines() if line.strip()]
                else:
                    payload = json.loads(text)
                    if isinstance(payload, list):
                        records = payload
                    elif isinstance(payload, Mapping):
                        for key in ("records", "rows", "items", "results", "data"):
                            if isinstance(payload.get(key), list):
                                records = payload[key]
                                break
                        if not records and payload:
                            records = [payload]
                rows = len(records)
            elif suffix in {".csv", ".tsv"}:
                delimiter = "\t" if suffix == ".tsv" else ","
                reader = csv.DictReader(text.splitlines(), delimiter=delimiter)
                rows = sum(1 for _ in reader)
        except (ValueError, csv.Error, OSError):
            rows = 0
    return {"data_rows": int(rows), "data_records": records[:20]}


def _supporting(task_dir: Optional[Path]) -> Dict[str, Any]:
    result = {
        "supporting_files": 0,
        "supporting_names": [],
        "dataset_rows": 0,
        "test_files": 0,
    }
    if task_dir is None or not Path(task_dir).is_dir():
        return result
    base = Path(task_dir)
    seen = set()
    for rel in DEFAULT_SUPPORT_NAMES:
        path = base / rel
        if not path.is_file() or path.is_symlink():
            continue
        try:
            if path.stat().st_size <= 0:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        seen.add(str(path))
        result["supporting_files"] += 1
        result["supporting_names"].append(rel)
        if path.suffix.lower() in {".json", ".jsonl"}:
            try:
                payload = json.loads(text) if path.suffix.lower() == ".json" else [
                    json.loads(line) for line in text.splitlines() if line.strip()
                ]
            except ValueError:
                payload = None
            if isinstance(payload, list):
                result["dataset_rows"] += len(payload)
            elif isinstance(payload, Mapping):
                for key in ("records", "rows", "items", "results", "data",
                            "checks", "verified", "claims"):
                    value = payload.get(key)
                    if isinstance(value, list):
                        result["dataset_rows"] += len(value)
                        break
        elif path.suffix.lower() in {".csv", ".tsv"}:
            delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
            try:
                result["dataset_rows"] += sum(
                    1 for _ in csv.DictReader(text.splitlines(), delimiter=delimiter))
            except csv.Error:
                pass
    for pattern in ("test_*.py", "*_test.py", "tests/test_*.py"):
        for path in sorted(base.glob(pattern)):
            if path.is_file() and not path.is_symlink() and path.stat().st_size > 0:
                key = str(path)
                if key not in seen:
                    seen.add(key)
                    result["test_files"] += 1
    return result


def evaluate_substantive_evidence(
    *,
    artifact_path: Optional[Path],
    task_dir: Optional[Path] = None,
    config: Optional[Mapping[str, Any]] = None,
    session_config: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Evaluate one reviewed artifact for readable, concrete evidence."""
    block = _block(config)
    if os.environ.get("ADVERGE_SUBSTANTIVE_EVIDENCE", "").strip().lower() in {
            "0", "false", "off", "no"}:
        return {"schema": SCHEMA, "status": "disabled", "ok": True,
                "reasons": [], "reason": "env_disabled", "metrics": {}}
    if isinstance(session_config, Mapping) and session_config.get("_skip_substantive_evidence"):
        return {"schema": SCHEMA, "status": "disabled", "ok": True,
                "reasons": [], "reason": "session_disabled", "metrics": {}}
    if block.get("enabled") is False:
        return {"schema": SCHEMA, "status": "disabled", "ok": True,
                "reasons": [], "reason": "config_disabled", "metrics": {}}

    min_words = _int_setting(block, "min_words", DEFAULT_MIN_WORDS, 1)
    min_evidence = _int_setting(block, "min_evidence_units", DEFAULT_MIN_EVIDENCE_UNITS, 1)
    min_code = _int_setting(block, "min_code_lines", DEFAULT_MIN_CODE_LINES, 1)
    min_table = _int_setting(block, "min_table_rows", DEFAULT_MIN_TABLE_ROWS, 1)
    min_data = _int_setting(block, "min_data_rows", DEFAULT_MIN_DATA_ROWS, 1)
    min_support = _int_setting(block, "min_supporting_files", DEFAULT_MIN_SUPPORTING, 0)

    info: Dict[str, Any] = {
        "schema": SCHEMA,
        "status": "fail",
        "ok": False,
        "criteria": {
            "min_words": min_words,
            "min_evidence_units": min_evidence,
            "min_code_lines": min_code,
            "min_table_rows": min_table,
            "min_data_rows": min_data,
            "min_supporting_files": min_support,
        },
        "metrics": {},
        "reasons": [],
    }
    if artifact_path is None or not Path(artifact_path).is_file():
        info["reasons"] = ["reviewed artifact is missing"]
        return info
    path = Path(artifact_path)
    text, is_text = _read_text(path)
    if not text.strip():
        info["reasons"] = ["reviewed artifact is empty"]
        return info
    kind = _kind(path, text)
    if kind == "media":
        # Binary/media outputs are file-backed evidence; size is the only
        # deterministic signal this text gate can inspect.
        info["status"] = "pass"
        info["ok"] = True
        info["metrics"] = {
            "kind": kind,
            "bytes": path.stat().st_size,
            "media_file": True,
        }
        return info

    words = _words(text)
    lines = [line for line in text.splitlines() if line.strip()]
    table_rows = _count_table_rows(text)
    code_m = _code_metrics(path, text, kind)
    data_m = _data_metrics(path, text, kind)
    citations = len(CITATION_RE.findall(text))
    refs_section = 1 if REFERENCE_SECTION_RE.search(text) else 0
    quantitative = len(QUANT_RE.findall(text))
    verification = len(VERIFICATION_RE.findall(text))
    strong_verification = len(STRONG_VERIFICATION_RE.findall(text))
    no_research = len(NO_RESEARCH_RE.findall(text))
    support = _supporting(task_dir)

    # Structured content can stand in for prose length for code/data outputs.
    structured_units = (
        code_m["code_lines"]
        + data_m["data_rows"]
        + table_rows
        + support["dataset_rows"]
    )
    evidence_units = (
        citations
        + refs_section
        + quantitative
        + table_rows
        + code_m["code_lines"]
        + data_m["data_rows"]
        + strong_verification
        + support["supporting_files"]
        + support["test_files"]
        + support["dataset_rows"]
    )
    has_enough_content = (
        words >= min_words
        or code_m["code_lines"] >= min_code
        or data_m["data_rows"] >= min_data
        or table_rows >= min_table
        or structured_units >= min_table
    )
    has_evidence = evidence_units >= min_evidence
    has_supporting = support["supporting_files"] >= min_support or min_support == 0

    reasons: List[str] = []
    if not has_enough_content:
        reasons.append(
            "artifact has %d words and no substantive structured content (minimum %d words)"
            % (words, min_words))
    if not has_evidence:
        reasons.append(
            "artifact has no concrete evidence unit (citation, quantitative result, table/data row, code/tests, or verification record)")
    if not has_supporting:
        reasons.append(
            "no supporting evidence/verification file was found in the task directory")
    if no_research and evidence_units == 0:
        reasons.append("artifact reports no research/result and carries no evidence")
    if no_research and not has_enough_content:
        reasons.append("artifact is a no-research/placeholder stub")
    # A pure prose sentence saying only "verified" is not substantive unless it
    # also clears the word/structure threshold and carries an evidence unit.

    metrics = {
        "kind": kind,
        "bytes": path.stat().st_size,
        "text": is_text,
        "words": words,
        "lines": len(lines),
        "citations": citations,
        "reference_section": refs_section,
        "quantitative_claims": quantitative,
        "table_rows": table_rows,
        "code_lines": code_m["code_lines"],
        "code_tokens": code_m["code_tokens"],
        "data_rows": data_m["data_rows"],
        "verification_markers": verification,
        "strong_verification_markers": strong_verification,
        "no_research_markers": no_research,
        "structured_units": structured_units,
        "evidence_units": evidence_units,
        "supporting_files": support["supporting_files"],
        "supporting_names": support["supporting_names"],
        "test_files": support["test_files"],
        "supporting_dataset_rows": support["dataset_rows"],
    }
    info["metrics"] = metrics
    if reasons:
        info["reasons"] = reasons
        return info
    info["status"] = "pass"
    info["ok"] = True
    return info


