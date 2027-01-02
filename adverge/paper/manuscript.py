#!/usr/bin/env python3
"""Evidence-backed manuscript compiler for research paper variants.

The everyday report export (`latex.render_latex`) renders one grounded research
report as a short article. This module is the stricter path for papers that
carry their own experimental/systems/benchmark/theory artifacts. It does not
invent prose or evidence: the paper is compiled from an explicit JSON bundle
(`paper_artifacts.json` beside a task) and every claim, number, citation,
table, figure, author, licence and ethics statement must be recorded.

Supported paper types:

    method     method + experiments + baselines + ablations + limits
    benchmark  benchmark/dataset specification + model runs + metric audit +
               human evaluation + leaderboard + limits
    systems    protocol/architecture + empirical study + controlled tests
    theory     recorded theorems/proofs + optional empirical validation
    review     citation-grounded related-work/review article
    prose      minimal recorded article

The compiler returns a complete article LaTeX source, a BibTeX file, a
deterministic verification report and a release manifest. Missing evidence is
a named blocker, never a fabricated sentence, number, citation or plot.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .latex import escape_latex
from . import figures as _figures

ARTIFACT_FILE = "paper_artifacts.json"
SCHEMA_VERSION = 1
PAPER_TYPES = ("method", "benchmark", "systems", "theory", "review", "prose")

SECTION_TITLES = {
    "abstract": "Abstract",
    "introduction": "Introduction",
    "related_work": "Related Work",
    "method": "Method",
    "experiments": "Experiments",
    "ablations": "Ablations and Controls",
    "scaling": "Scaling",
    "benchmark": "Benchmark",
    "dataset_curation": "Dataset Curation",
    "evaluation": "Evaluation",
    "metric_audit": "Metric Audit",
    "leaderboard": "Leaderboard and Analysis",
    "human_eval": "Human Evaluation",
    "protocol": "Protocol",
    "architecture": "Architecture and Runtime",
    "empirical_study": "Empirical Study",
    "results": "Results",
    "preliminaries": "Preliminaries",
    "theory": "Theory and Proofs",
    "analysis": "Analysis",
    "discussion": "Discussion",
    "limitations": "Limitations",
    "conclusion": "Conclusion",
    "reproducibility": "Reproducibility",
    "figures": "Figures",
    "other": "Additional Recorded Material",
}

REQUIRED_SECTIONS = {
    "method": ("abstract", "introduction", "related_work", "method",
               "experiments", "ablations", "limitations", "conclusion",
               "reproducibility"),
    "benchmark": ("abstract", "introduction", "related_work", "benchmark",
                  "dataset_curation", "evaluation", "metric_audit",
                  "leaderboard", "human_eval", "limitations", "conclusion",
                  "reproducibility"),
    "systems": ("abstract", "introduction", "related_work", "protocol",
                "architecture", "empirical_study", "results", "limitations",
                "conclusion", "reproducibility"),
    "theory": ("abstract", "introduction", "related_work", "preliminaries",
               "theory", "experiments", "limitations", "conclusion",
               "reproducibility"),
    "review": ("abstract", "introduction", "related_work", "analysis",
               "discussion", "limitations", "conclusion"),
    "prose": (),
}

REQUIRED_EVIDENCE = {
    "method": ("experiments", "baselines", "ablations", "citations"),
    "benchmark": ("datasets", "model_runs", "metric_audit", "human_eval",
                  "citations"),
    "systems": ("protocol", "experiments", "ablations", "citations"),
    "theory": ("theorems", "citations"),
    "review": ("citations",),
    "prose": (),
}

# Terms that claim more than a finite evidence bundle can establish. Their use
# is not forbidden; it must be bounded by a recorded limitations statement.
OVERCLAIM_TERMS = (
    "all you need", "unified", "universal", "general-purpose", "first ever",
    "state-of-the-art", "sota", "proves", "guarantees", "always", "never",
)

EFFECT_RE = re.compile(
    r"\b(improves?|outperforms?|reduces?|increases?|decreases?|gains?|"
    r"lowers?|raises?|drops?|beats?|better than|worse than)\b", re.I)
_NUM_RE = re.compile(r"(?<![\w.])(-?\d+(?:[.,]\d+)?)\s*%?")
#: Fields that are identifiers/prose, not numeric evidence, when walking nested
#: experiment/dataset records for the numeric provenance ledger.
_NO_NUMBER_KEYS = frozenset({
    "id", "name", "title", "text", "description", "notes", "summary",
    "commit", "environment", "dataset", "model", "variant", "setting",
    "license", "protocol", "evaluator", "url", "doi", "arxiv", "venue",
    "authors", "author", "sha256", "hash", "path", "status", "source",
    "caption", "label", "kind", "section", "evidence", "citations",
     "method", "project", "code", "data", "checkpoint", "leaderboard",
     "asset", "colormap", "colors", "x_labels", "y_labels", "width", "height",
})
_BIBKEY_RE = re.compile(r"[^A-Za-z0-9_.:-]+")


def load_artifacts(task_dir: Path | str) -> Optional[Dict[str, Any]]:
    """Read `paper_artifacts.json` from a task directory, or None."""
    try:
        data = json.loads((Path(task_dir) / ARTIFACT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def classify(report: Mapping[str, Any], bundle: Mapping[str, Any]) -> Tuple[str, str]:
    """Choose a paper type from the explicit field, else recorded artifacts."""
    declared = str(bundle.get("paper_type") or "").strip().lower()
    if declared in PAPER_TYPES:
        return declared, "declared"
    if bundle.get("theorems"):
        return "theory", "theorems_present"
    if any(bundle.get(key) for key in ("model_runs", "metric_audit", "human_eval",
                                        "benchmark")):
        return "benchmark", "benchmark_artifacts"
    if (bundle.get("protocol") or bundle.get("system")
            or bundle.get("architecture")):
        return "systems", "protocol_artifacts"
    if bundle.get("experiments") or bundle.get("ablations"):
        return "method", "experiment_artifacts"
    if bundle.get("citations"):
        return "review", "citation_artifacts"
    return "prose", "default"


def _mapping_rows(value: Any) -> List[Mapping[str, Any]]:
    return [row for row in (value or []) if isinstance(row, Mapping)]


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "").rstrip("%")
    if re.fullmatch(r"-?\d+(?:\.\d+)?", text):
        try:
            return float(text)
        except ValueError:
            return None
    return None


def _walk_numbers(value: Any, out: List[float], *, skip: set = frozenset()) -> None:
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        out.append(float(value))
        return
    if isinstance(value, str):
        if value.strip().endswith("%") or re.fullmatch(r"-?\d+(?:\.\d+)?", value.strip().replace(",", "")):
            parsed = _number(value)
            if parsed is not None:
                out.append(parsed)
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if str(key).lower() in skip or str(key).lower() in _NO_NUMBER_KEYS:
                continue
            _walk_numbers(item, out, skip=skip)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _walk_numbers(item, out, skip=skip)


def _ledger(bundle: Mapping[str, Any], report: Mapping[str, Any]) -> Tuple[set, List[float]]:
    """Every numeric value the manuscript may state, from recorded evidence."""
    values: List[float] = []
    for key in ("experiments", "model_runs", "baselines", "ablations",
                "scaling", "metric_audit", "human_eval", "benchmark",
                "datasets"):
        rows = bundle.get(key)
        if isinstance(rows, Mapping):
            rows = [rows]
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, Mapping):
                _walk_numbers({k: v for k, v in row.items()
                               if k not in ("splits", "size", "stats", "metrics",
                                            "std", "seeds", "compute", "params",
                                            "config", "delta", "values")},
                              values)
                for key2 in ("metrics", "std", "seeds", "compute", "params",
                             "config", "delta", "values", "splits", "size",
                             "stats"):
                    if key2 in row:
                        _walk_numbers(row.get(key2), values)
            else:
                _walk_numbers(row, values)
    for key in ("method", "protocol", "system"):
        if isinstance(bundle.get(key), Mapping):
            _walk_numbers(bundle.get(key), values)
    for table in _mapping_rows(bundle.get("tables")):
        _walk_numbers(table.get("rows") or [], values)
    for figure in _mapping_rows(bundle.get("figures")):
        _walk_numbers(figure, values)
    for citation in _mapping_rows(bundle.get("citations")):
        if citation.get("year") is not None:
            _walk_numbers(citation.get("year"), values)
    # A report's claim map is already source-grounded by the retrieval loop;
    # its numbers are evidence for a manuscript built on the report.
    for claim in _mapping_rows(report.get("claim_source_map")):
        for token in _NUM_RE.findall(str(claim.get("text") or "")):
            parsed = _number(token)
            if parsed is not None:
                values.append(parsed)
    rounded = {round(item, 9) for item in values}
    return rounded, values


def _numbers_in(text: Any) -> List[str]:
    return _NUM_RE.findall(str(text or ""))


def _section_map(bundle: Mapping[str, Any]) -> List[Dict[str, Any]]:
    raw = bundle.get("sections")
    sections: List[Dict[str, Any]] = []
    if isinstance(raw, Mapping):
        iterable = [{"id": key, "claims": value} for key, value in raw.items()]
    elif isinstance(raw, list):
        iterable = raw
    else:
        iterable = []
    for item in iterable:
        if not isinstance(item, Mapping):
            continue
        ident = str(item.get("id") or "").strip().lower()
        if not ident:
            continue
        claims = item.get("claims") if isinstance(item.get("claims"), list) else []
        cleaned: List[Dict[str, Any]] = []
        for index, claim in enumerate(claims):
            if isinstance(claim, Mapping):
                row = dict(claim)
            else:
                row = {"text": str(claim or ""), "evidence": []}
            row.setdefault("id", "%s-c%d" % (ident, index + 1))
            row.setdefault("evidence", [])
            row.setdefault("citations", [])
            cleaned.append(row)
        sections.append({"id": ident,
                         "title": str(item.get("title") or SECTION_TITLES.get(ident, ident.replace("_", " ").title())),
                         "claims": cleaned, "tables": [], "figures": [],
                         "theorems": []})
    return sections


def _citation_key(value: str) -> str:
    key = _BIBKEY_RE.sub("-", str(value or "").strip()).strip("-")
    return key or "ref"


def _resolve_index(bundle: Mapping[str, Any]) -> Dict[str, Any]:
    idx: Dict[str, Any] = {}
    def add(kind: str, rows: Any) -> None:
        for row in _mapping_rows(rows):
            ident = row.get("id")
            if ident:
                idx[str(ident)] = row
                idx.setdefault(kind + ":" + str(ident), row)
    add("exp", bundle.get("experiments"))
    add("dataset", bundle.get("datasets"))
    add("run", bundle.get("model_runs"))
    add("baseline", bundle.get("baselines"))
    add("ablation", bundle.get("ablations"))
    add("scaling", bundle.get("scaling"))
    add("theorem", bundle.get("theorems"))
    add("table", bundle.get("tables"))
    add("figure", bundle.get("figures"))
    for key in ("method", "benchmark", "protocol", "system", "human_eval",
                "metric_audit", "human_agreement"):
        value = bundle.get(key)
        if value:
            idx[key] = value
            idx.setdefault("evidence:" + key, value)
    for citation in _mapping_rows(bundle.get("citations")):
        key = str(citation.get("key") or "").strip()
        if key:
            idx[key] = citation
            idx.setdefault("cite:" + key, citation)
    for row in _mapping_rows(bundle.get("tables")):
        if row.get("id"):
            idx.setdefault("tab:" + str(row.get("id")), row)
    for row in _mapping_rows(bundle.get("figures")):
        if row.get("id"):
            idx.setdefault("fig:" + str(row.get("id")), row)
    return idx


def _cell(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return ("%.6g" % value)
    if value is None:
        return ""
    return str(value)


def _metric_columns(rows: Sequence[Mapping[str, Any]]) -> List[str]:
    columns: List[str] = []
    for row in rows:
        metrics = row.get("metrics")
        if isinstance(metrics, Mapping):
            for key in metrics:
                if str(key) not in columns:
                    columns.append(str(key))
    return columns


def _auto_tables(bundle: Mapping[str, Any]) -> List[Dict[str, Any]]:
    tables: List[Dict[str, Any]] = []
    experiments = _mapping_rows(bundle.get("experiments"))
    if experiments:
        cols = _metric_columns(experiments)
        if cols:
            rows = []
            for exp in experiments:
                metrics = exp.get("metrics") if isinstance(exp.get("metrics"), Mapping) else {}
                std = exp.get("std") if isinstance(exp.get("std"), Mapping) else {}
                values = []
                for col in cols:
                    value = _cell(metrics.get(col, ""))
                    if col in std and str(std.get(col, "")).strip():
                        value = value + " \u00b1 " + _cell(std.get(col))
                    values.append(value)
                rows.append([_cell(exp.get("name") or exp.get("id"))] + values)
            tables.append({"id": "auto:experiments", "section": "experiments",
                           "caption": "Experimental results recorded in the evidence bundle.",
                           "label": "tab:experiments", "columns": ["Experiment"] + cols,
                           "rows": rows, "source": [str(e.get("id")) for e in experiments if e.get("id")],
                           "auto": True})
    runs = _mapping_rows(bundle.get("model_runs"))
    if runs:
        cols = _metric_columns(runs)
        if cols:
            rows = [[_cell(r.get("model") or r.get("name") or r.get("id"))] +
                    [_cell((r.get("metrics") or {}).get(col, "")) for col in cols]
                    for r in runs]
            tables.append({"id": "auto:leaderboard", "section": "leaderboard",
                           "caption": "Model runs recorded in the evidence bundle.",
                           "label": "tab:leaderboard", "columns": ["Model"] + cols,
                           "rows": rows, "source": [str(r.get("id")) for r in runs if r.get("id")],
                           "auto": True})
    baselines = _mapping_rows(bundle.get("baselines"))
    if baselines:
        cols = _metric_columns(baselines)
        if cols:
            rows = [[_cell(b.get("name") or b.get("id"))] +
                    [_cell((b.get("metrics") or {}).get(col, "")) for col in cols]
                    for b in baselines]
            tables.append({"id": "auto:baselines", "section": "experiments",
                           "caption": "Baseline results recorded in the evidence bundle.",
                           "label": "tab:baselines", "columns": ["Baseline"] + cols,
                           "rows": rows,
                           "source": [str(b.get("id")) for b in baselines if b.get("id")],
                           "auto": True})
    ablations = _mapping_rows(bundle.get("ablations"))
    if ablations:
        cols = _metric_columns(ablations)
        if not cols:
            cols = ["value"] if any("value" in a for a in ablations) else []
        rows = []
        for item in ablations:
            metrics = item.get("metrics") if isinstance(item.get("metrics"), Mapping) else {}
            cells = [_cell(item.get("name") or item.get("id")),
                     _cell(item.get("setting") or "")]
            for col in cols:
                cells.append(_cell(metrics.get(col, item.get(col, ""))))
            if item.get("delta") is not None:
                cells.append(_cell(item.get("delta")))
            rows.append(cells)
        columns = ["Ablation", "Setting"] + cols + (["Delta"] if any(a.get("delta") is not None for a in ablations) else [])
        tables.append({"id": "auto:ablations", "section": "ablations",
                       "caption": "Ablation and control results recorded in the evidence bundle.",
                       "label": "tab:ablations", "columns": columns, "rows": rows,
                       "source": [str(a.get("id")) for a in ablations if a.get("id")],
                       "auto": True})
    scaling = _mapping_rows(bundle.get("scaling"))
    if scaling:
        cols = _metric_columns(scaling)
        rows = [[_cell(s.get("model") or s.get("name") or s.get("id")),
                 _cell(s.get("params", ""))] +
                [_cell((s.get("metrics") or {}).get(col, "")) for col in cols]
                for s in scaling]
        tables.append({"id": "auto:scaling", "section": "scaling",
                       "caption": "Scaling results recorded in the evidence bundle.",
                       "label": "tab:scaling", "columns": ["Model", "Params"] + cols,
                       "rows": rows, "source": [str(s.get("id")) for s in scaling if s.get("id")],
                       "auto": True})
    datasets = _mapping_rows(bundle.get("datasets"))
    if datasets:
        rows = [[_cell(d.get("id")), _cell(d.get("name")),
                 _cell(d.get("splits", "")), _cell(d.get("license", "")),
                 _cell(d.get("protocol", ""))] for d in datasets]
        tables.append({"id": "auto:datasets", "section": "dataset_curation",
                       "caption": "Dataset and evaluation protocols recorded in the evidence bundle.",
                       "label": "tab:datasets", "columns": ["ID", "Name", "Splits", "License", "Protocol"],
                       "rows": rows, "source": [str(d.get("id")) for d in datasets if d.get("id")],
                       "auto": True})
    audit = _mapping_rows(bundle.get("metric_audit"))
    if audit:
        rows = []
        for item in audit:
            rows.append([_cell(item.get("metric") or item.get("name") or item.get("id")),
                         _cell(item.get("discriminative", "")),
                         _cell(item.get("robustness", "")),
                         _cell(item.get("redundancy", "")),
                         _cell(item.get("human_agreement", "")),
                         _cell(item.get("decision", ""))])
        tables.append({"id": "auto:metric_audit", "section": "metric_audit",
                       "caption": "Metric audit recorded in the evidence bundle.",
                       "label": "tab:metric_audit",
                       "columns": ["Metric", "Discriminative", "Robustness", "Redundancy",
                                   "Human agreement", "Decision"],
                       "rows": rows, "source": ["metric_audit"], "auto": True})
    benchmark = bundle.get("benchmark")
    if isinstance(benchmark, Mapping):
        numeric_rows = [[str(k), _cell(v)] for k, v in sorted(benchmark.items())
                        if _number(v) is not None or isinstance(v, (str, bool))]
        if numeric_rows:
            tables.append({"id": "auto:benchmark", "section": "benchmark",
                           "caption": "Benchmark specification recorded in the evidence bundle.",
                           "label": "tab:benchmark", "columns": ["Field", "Value"],
                           "rows": numeric_rows, "source": ["benchmark"], "auto": True})
    human = bundle.get("human_eval")
    if isinstance(human, Mapping):
        rows = [[str(k), _cell(v)] for k, v in sorted(human.items())]
        if rows:
            tables.append({"id": "auto:human_eval", "section": "human_eval",
                           "caption": "Human-evaluation record in the evidence bundle.",
                           "label": "tab:human_eval", "columns": ["Field", "Value"],
                           "rows": rows, "source": ["human_eval"], "auto": True})
    return tables


def _auto_figures(bundle: Mapping[str, Any]) -> List[Dict[str, Any]]:
    figures: List[Dict[str, Any]] = []
    experiments = _mapping_rows(bundle.get("experiments"))
    cols = _metric_columns(experiments)
    if experiments and cols:
        values = []
        for exp in experiments:
            value = (exp.get("metrics") or {}).get(cols[0])
            if _number(value) is not None:
                values.append(_number(value))
            else:
                values = []
                break
        if values:
            figures.append({"id": "auto:experiments", "section": "experiments",
                            "caption": "Recorded experimental metric %s by configuration." % cols[0],
                            "label": "fig:experiments", "kind": "bar",
                            "labels": [str(e.get("name") or e.get("id")) for e in experiments],
                            "series": [{"name": cols[0], "values": values}],
                            "source": [str(e.get("id")) for e in experiments if e.get("id")],
                            "auto": True})
    runs = _mapping_rows(bundle.get("model_runs"))
    run_cols = _metric_columns(runs)
    if runs and run_cols:
        values = []
        for run in runs:
            value = (run.get("metrics") or {}).get(run_cols[0])
            if _number(value) is not None:
                values.append(_number(value))
            else:
                values = []
                break
        if values:
            figures.append({"id": "auto:leaderboard", "section": "leaderboard",
                            "caption": "Recorded leaderboard metric %s by model." % run_cols[0],
                            "label": "fig:leaderboard", "kind": "bar",
                            "labels": [str(r.get("model") or r.get("name") or r.get("id")) for r in runs],
                            "series": [{"name": run_cols[0], "values": values}],
                            "source": [str(r.get("id")) for r in runs if r.get("id")],
                            "auto": True})
    return figures


def _json_key_order(data: Mapping[str, Any]) -> str:
    return json.dumps(data, sort_keys=True, ensure_ascii=False)


def _render_table(table: Mapping[str, Any], blockers: List[str]) -> str:
    columns = [str(col) for col in (table.get("columns") or [])]
    rows = [list(row) for row in (table.get("rows") or []) if isinstance(row, (list, tuple))]
    if not columns or not rows:
        blockers.append("empty_table:%s" % table.get("id"))
        return ""
    label = str(table.get("label") or "tab:" + _BIBKEY_RE.sub("-", str(table.get("id") or "table")))
    caption = escape_latex(table.get("caption") or "Recorded result table.")
    spec = "l" * max(1, len(columns))
    body = ["\\begin{table}[htbp]", "\\centering", "\\begin{tabular}{%s}" % spec, "\\hline"]
    body.append(" & ".join(escape_latex(col) for col in columns) + " \\\\")
    body.append("\\hline")
    for row in rows:
        cells = [escape_latex(_cell(cell)) for cell in row[:len(columns)]]
        if len(cells) < len(columns):
            cells.extend([""] * (len(columns) - len(cells)))
        body.append(" & ".join(cells) + " \\\\")
    body.extend(["\\hline", "\\end{tabular}", "\\caption{%s}" % caption,
                 "\\label{%s}" % label, "\\end{table}", ""])
    return "\n".join(body)


def _render_figure(figure: Mapping[str, Any], blockers: List[str], *,
                   task_dir: Optional[Path | str] = None,
                   records: Optional[List[Dict[str, Any]]] = None) -> str:
    return _figures.render_figure(figure, task_dir=task_dir,
                                  blockers=blockers, records=records)


def _claim_number_validation(sections: Sequence[Mapping[str, Any]], ledger: set,
                             bundle: Mapping[str, Any], blockers: List[str]) -> List[Dict[str, Any]]:
    checked: List[Dict[str, Any]] = []
    prose = [("title", bundle.get("title") or ""),
             ("abstract", bundle.get("abstract") or "")]
    for section in sections:
        for claim in section.get("claims") or []:
            prose.append((str(section.get("id")), str(claim.get("text") or "")))
    for label, text in prose:
        for token in _numbers_in(text):
            value = _number(token)
            ok = value is not None and round(value, 9) in ledger
            checked.append({"field": label, "token": token, "ok": ok})
            if not ok:
                blockers.append("unverified_number:%s:%s" % (label, token))
    return checked


def render_manuscript(report: Mapping[str, Any],
                      artifacts: Mapping[str, Any], *,
                      paper_type: Optional[str] = None,
                      task_dir: Optional[Path | str] = None) -> Dict[str, Any]:
    """Compile one evidence bundle into a verified LaTeX manuscript."""
    report = report if isinstance(report, Mapping) else {}
    bundle = dict(artifacts) if isinstance(artifacts, Mapping) else {}
    selected_type, type_reason = classify(report, bundle)
    if paper_type:
        selected_type = str(paper_type).strip().lower()
    if selected_type not in PAPER_TYPES:
        selected_type = "prose"
    blockers: List[str] = []
    warnings: List[str] = []
    evidence_index = _resolve_index(bundle)
    claims_rows: List[Dict[str, Any]] = []
    sections = _section_map(bundle)
    # Number ledger is built from recorded evidence only, never from the prose
    # being checked. A sentence cannot justify its own number.
    ledger, _ = _ledger(bundle, report)
    citations = _mapping_rows(bundle.get("citations"))
    verified_citations: Dict[str, Mapping[str, Any]] = {}
    bibkeys: Dict[str, str] = {}
    used_clean: Dict[str, str] = {}
    for citation in citations:
        key = str(citation.get("key") or "").strip()
        if not key:
            blockers.append("citation_without_key")
            continue
        clean = _citation_key(key)
        if key in bibkeys or clean in used_clean:
            blockers.append("duplicate_citation_key:%s" % key)
            continue
        bibkeys[key] = clean
        used_clean[clean] = key
        identifier = any(str(citation.get(part) or "").strip()
                         for part in ("doi", "arxiv", "url"))
        if citation.get("verified") is not True or not identifier or not str(citation.get("title") or "").strip():
            blockers.append("citation_unverified:%s" % key)
            continue
        verified_citations[key] = citation

    tables = list(_auto_tables(bundle))
    explicit_tables = _mapping_rows(bundle.get("tables"))
    for table in explicit_tables:
        if not table.get("source"):
            blockers.append("table_without_source:%s" % (table.get("id") or "table"))
        tables.append(table)
    figures = list(_auto_figures(bundle))
    explicit_figures = _mapping_rows(bundle.get("figures"))
    for figure in explicit_figures:
        if not figure.get("source"):
            blockers.append("figure_without_source:%s" % (figure.get("id") or "figure"))
        figures.append(figure)
    # Every table/figure source must resolve to a recorded artifact.
    for row in tables + figures:
        for ref in row.get("source") or []:
            if str(ref) not in evidence_index:
                blockers.append("unknown_evidence:%s:%s" % (row.get("id") or "table/figure", ref))

    def section_for(ident: str) -> Dict[str, Any]:
        ident = str(ident or "other").strip().lower() or "other"
        for section in sections:
            if section["id"] == ident:
                return section
        item = {"id": ident, "title": SECTION_TITLES.get(ident, ident.replace("_", " ").title()),
                "claims": [], "tables": [], "figures": [], "theorems": []}
        sections.append(item)
        return item

    for table in tables:
        section_for(table.get("section") or ("leaderboard" if selected_type == "benchmark" else "experiments"))["tables"].append(table)
    for figure in figures:
        section_for(figure.get("section") or "figures")["figures"].append(figure)
    for theorem in _mapping_rows(bundle.get("theorems")):
        theorem_section = section_for("theory")
        theorem_section.setdefault("theorems", []).append(theorem)
        if not str(theorem.get("statement") or "").strip():
            blockers.append("theorem_missing_statement:%s" % (theorem.get("id") or "theorem"))
        if not str(theorem.get("proof") or "").strip():
            blockers.append("theorem_missing_proof:%s" % (theorem.get("id") or "theorem"))
        elif theorem.get("formal_verified") is not True:
            warnings.append("theorem_proof_not_formally_verified:%s" % (theorem.get("id") or "theorem"))

    for section in sections:
        for claim in section.get("claims") or []:
            cid = str(claim.get("id") or "claim")
            text = str(claim.get("text") or "").strip()
            if not text:
                blockers.append("empty_claim:%s" % cid)
            refs = [str(ref) for ref in (claim.get("evidence") or [])]
            if not refs:
                blockers.append("claim_without_evidence:%s" % cid)
            for ref in refs:
                if ref not in evidence_index:
                    blockers.append("unknown_evidence:%s:%s" % (cid, ref))
            cite_keys = [str(key) for key in (claim.get("citations") or [])]
            for key in cite_keys:
                if key not in verified_citations:
                    blockers.append("claim_citation_unverified:%s:%s" % (cid, key))
            claims_rows.append({"id": cid, "section": section["id"], "text": text,
                                "evidence": refs, "citations": cite_keys})
            if EFFECT_RE.search(text) and not any(
                    _number(item) is not None for item in _numbers_in(text)):
                # Effect wording without a number can still be a claim; it is
                # only warned unless the bundle also claims a quantitative delta.
                pass

    number_check = _claim_number_validation(sections, ledger, bundle, blockers)

    if selected_type == "prose":
        if not (claims_rows or tables or figures or
                next((t for t in _mapping_rows(bundle.get("theorems"))), None)
                or str(bundle.get("abstract") or "").strip()):
            blockers.append("empty_manuscript")

    # Required sections and required evidence for the selected paper type.
    required_sections = REQUIRED_SECTIONS.get(selected_type, ())
    for ident in required_sections:
        if ident == "abstract":
            has = bool(str(bundle.get("abstract") or "").strip()) or any(
                s["id"] == "abstract" and (s.get("claims") or []) for s in sections)
        else:
            has = any(s["id"] == ident and (s.get("claims") or s.get("tables") or s.get("figures") or s.get("theorems"))
                      for s in sections)
        if not has:
            blockers.append("missing_section:%s" % ident)
    evidence_counts = {
        "experiments": len(_mapping_rows(bundle.get("experiments"))),
        "baselines": len(_mapping_rows(bundle.get("baselines"))),
        "ablations": len(_mapping_rows(bundle.get("ablations"))),
        "datasets": len(_mapping_rows(bundle.get("datasets"))),
        "model_runs": len(_mapping_rows(bundle.get("model_runs"))),
        "metric_audit": len(_mapping_rows(bundle.get("metric_audit"))),
        "human_eval": 1 if bundle.get("human_eval") else 0,
        "protocol": 1 if bundle.get("protocol") else 0,
        "theorems": len(_mapping_rows(bundle.get("theorems"))),
        "citations": len(verified_citations),
        "authors": len(_mapping_rows(bundle.get("authors"))),
    }
    for key in REQUIRED_EVIDENCE.get(selected_type, ()):
        if not evidence_counts.get(key, 0):
            blockers.append("missing_evidence:%s" % key)
    if selected_type != "prose":
        for key in ("authors", "limitations", "license", "ethics"):
            if key in ("limitations",):
                present = bool(bundle.get("limitations")) or any(
                    s["id"] == "limitations" and (s.get("claims") or []) for s in sections)
            elif key == "authors":
                present = bool(_mapping_rows(bundle.get("authors")))
            else:
                present = bool(str(bundle.get(key) or "").strip())
            if not present:
                blockers.append("missing_evidence:%s" % key)

    # Reproduction evidence: every experiment must state how it can be rerun.
    experiments = _mapping_rows(bundle.get("experiments"))
    for exp in experiments:
        ident = str(exp.get("id") or "experiment")
        for field in ("config", "commit", "environment", "seeds", "dataset", "metrics"):
            value = exp.get(field)
            if value is None or (isinstance(value, (str, list, dict)) and not value):
                blockers.append("reproducibility_missing:%s:%s" % (ident, field))
        if not isinstance(exp.get("metrics"), Mapping) or not exp.get("metrics"):
            blockers.append("experiment_missing_metrics:%s" % ident)
    datasets = _mapping_rows(bundle.get("datasets"))
    for dataset in datasets:
        ident = str(dataset.get("id") or "dataset")
        for field in ("splits", "license", "protocol", "evaluator"):
            if not dataset.get(field):
                blockers.append("dataset_missing_%s:%s" % (field, ident))
    if selected_type in ("method", "benchmark", "systems"):
        if experiments and any(
                claim["text"] and EFFECT_RE.search(claim["text"])
                for claim in claims_rows):
            if not any(exp.get("seeds") for exp in experiments):
                blockers.append("statistics_missing_seeds")
            if not any(exp.get("std") or exp.get("ci") or exp.get("uncertainty")
                       for exp in experiments):
                blockers.append("statistics_missing_uncertainty")

    # Overclaim/red-team check: strong wording must be bounded by limits.
    overclaim_hits = []
    scan_text = " ".join([str(bundle.get("title") or ""),
                          str(bundle.get("abstract") or "")] +
                         [str(claim.get("text") or "") for claim in claims_rows]).lower()
    for term in OVERCLAIM_TERMS:
        if re.search(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])",
                     scan_text, re.I):
            overclaim_hits.append(term)
    limits_present = ("missing_evidence:limitations" not in blockers)
    if overclaim_hits and not limits_present:
        blockers.append("overclaim_unbounded:" + ",".join(overclaim_hits))

    # Citation integrity: every used citation key is verified and defined.
    used_keys = sorted({key for claim in claims_rows for key in claim["citations"]})
    for key in used_keys:
        if key not in verified_citations:
            blockers.append("citation_used_unverified:%s" % key)

    # Reviewer-style simulation: deterministic checklist with named missing
    # evidence, never a fabricated acceptance.
    def reviewer(name: str, ok: bool, needs: str) -> Dict[str, Any]:
        return {"category": name, "status": "addressed" if ok else "missing",
                "needs": "" if ok else needs}
    reviewer_rows = [
        reviewer("novelty_and_related_work",
                 bool(verified_citations) and any(s["id"] == "related_work" and s.get("claims") for s in sections),
                 "verified citations and a related-work section"),
        reviewer("baselines",
                 bool(evidence_counts["baselines"] or evidence_counts["model_runs"] > 1 or evidence_counts["experiments"] > 1),
                 "recorded baselines or comparative runs"),
        reviewer("ablations_and_controls",
                 bool(evidence_counts["ablations"] or evidence_counts["metric_audit"] or (selected_type == "theory" and evidence_counts["theorems"])),
                 "recorded ablations/controls or metric audit"),
        reviewer("statistics",
                 (all(exp.get("seeds") for exp in experiments) if experiments else
                  (all(r.get("seeds") for r in _mapping_rows(bundle.get("model_runs")))
                   if selected_type == "benchmark" and _mapping_rows(bundle.get("model_runs"))
                   else selected_type in ("review", "theory"))),
                 "seeds and uncertainty for quantitative claims"),
        reviewer("reproducibility",
                 not any("reproducibility_missing" in item for item in blockers) and
                 not any("dataset_missing" in item for item in blockers),
                 "config, commit, environment, seeds, dataset, metrics and dataset protocol"),
        reviewer("ethics_license",
                 all([bool(str(bundle.get("ethics") or "").strip()),
                      bool(str(bundle.get("license") or "").strip())]),
                 "recorded ethics and license statements"),
        reviewer("human_evaluation",
                 bool(bundle.get("human_eval")) if selected_type == "benchmark" else True,
                 "human-eval/agreement record" if selected_type == "benchmark" else ""),
        reviewer("proofs",
                 bool(evidence_counts["theorems"]) and all(
                     str(t.get("proof") or "").strip() for t in _mapping_rows(bundle.get("theorems")))
                 if selected_type == "theory" else True,
                 "recorded theorem statements and proofs" if selected_type == "theory" else ""),
    ]

    checks = {
        "status": "pass" if not blockers else "fail",
        "paper_ready": not blockers,
        "blockers": sorted(set(blockers)),
        "warnings": sorted(set(warnings)),
        "claim_evidence": {"ok": not any("claim_without_evidence" in b or "unknown_evidence" in b for b in blockers),
                           "claims": len(claims_rows),
                           "evidence_refs": sum(len(row["evidence"]) for row in claims_rows)},
        "numeric_provenance": {"ok": not any("unverified_number" in b for b in blockers),
                               "checked": len(number_check),
                               "unverified": [row for row in number_check if not row["ok"]]},
        "citation_integrity": {"ok": not any("citation" in b for b in blockers),
                               "verified": len(verified_citations),
                               "unverified": [str(c.get("key") or "") for c in citations
                                              if str(c.get("key") or "") not in verified_citations]},
        "table_provenance": {"ok": not any("table_" in b or "unknown_evidence" in b for b in blockers),
                             "tables": len(tables)},
        "figure_provenance": {"ok": not any("figure" in b for b in blockers),
                              "figures": len(figures)},
        "reproducibility": {"ok": not any("reproducibility" in b or "dataset_missing" in b for b in blockers),
                            "experiments": len(experiments), "datasets": len(datasets)},
        "statistics": {"ok": not any("statistics" in b for b in blockers)},
        "overclaim": {"ok": not any("overclaim" in b for b in blockers),
                      "terms": overclaim_hits, "bounded_by_limitations": limits_present},
        "section_requirements": {"ok": not any("missing_section" in b for b in blockers),
                                 "paper_type": selected_type,
                                 "required": list(required_sections)},
        "reviewer_simulation": {"ok": all(row["status"] == "addressed" for row in reviewer_rows),
                                "categories": reviewer_rows},
        "consistency": {"ok": not any("duplicate" in b for b in blockers)},
        "compile": {"status": "not_run"},
    }

    # ---- LaTeX rendering ---------------------------------------------------
    title = escape_latex(bundle.get("title") or report.get("question") or "Untitled manuscript")
    author_rows = _mapping_rows(bundle.get("authors"))
    author_text = " \\\\\n".join(
        escape_latex("%s%s" % (str(row.get("name") or ""),
                               ((" (" + str(row.get("affiliation") or "") + ")")
                                if row.get("affiliation") else "")))
        for row in author_rows)
    needs_pgfplots = any(_figures.uses_pgfplots(row) for row in figures)
    needs_graphicx = any(_figures.uses_graphicx(row) for row in figures)
    lines: List[str] = [
        "\\documentclass[11pt]{article}",
        "\\usepackage[utf8]{inputenc}",
        "\\usepackage[T1]{fontenc}",
    ]
    if needs_pgfplots:
        lines.extend(["\\usepackage{xcolor}", "\\usepackage{pgfplots}",
                      "\\pgfplotsset{compat=1.18}"])
    if needs_graphicx:
        lines.append("\\usepackage{graphicx}")
    lines.extend([
        "\\newtheorem{theorem}{Theorem}",
        "\\title{%s}" % title,
        "\\author{%s}" % author_text,
        "\\date{}",
        "\\begin{document}",
        "\\maketitle",
        "",
    ])
    abstract_section = next((s for s in sections if s["id"] == "abstract"), None)
    abstract_text = str(bundle.get("abstract") or "").strip()
    abstract_claims = (abstract_section.get("claims") or []) if abstract_section else []
    abstract_claim_texts = {
        str(claim.get("text") or "").strip().casefold() for claim in abstract_claims
    }
    show_top_abstract = bool(abstract_text) and abstract_text.casefold() not in abstract_claim_texts
    if show_top_abstract or abstract_claims:
        lines.append("\\begin{abstract}")
        if show_top_abstract:
            lines.extend([escape_latex(abstract_text), ""])
        for claim in abstract_claims:
            text = escape_latex(claim.get("text") or "")
            cite = [key for key in claim.get("citations") or [] if key in verified_citations]
            if cite:
                text += " \\cite{%s}" % ",".join(bibkeys[key] for key in cite)
            lines.extend([text, ""])
        lines.extend(["\\end{abstract}", ""])

    rendered_sections = []
    figure_records: List[Dict[str, Any]] = []
    for section in sections:
        ident = section["id"]
        if ident == "abstract" and (abstract_text or section.get("claims")):
            continue
        content: List[str] = []
        for claim in section.get("claims") or []:
            text = escape_latex(claim.get("text") or "")
            cite = [key for key in claim.get("citations") or []
                    if key in verified_citations]
            if cite:
                text += " \\cite{%s}" % ",".join(bibkeys[key] for key in cite)
            if text:
                content.extend([text, ""])
        for table in section.get("tables") or []:
            rendered = _render_table(table, blockers)
            if rendered:
                content.append(rendered)
        for figure in section.get("figures") or []:
            rendered = _render_figure(figure, blockers, task_dir=task_dir,
                                      records=figure_records)
            if rendered:
                content.append(rendered)
        for theorem in section.get("theorems") or []:
            tid = str(theorem.get("id") or "theorem")
            content.append("\\begin{theorem}\\label{thm:%s} %s\\end{theorem}" % (
                _BIBKEY_RE.sub("-", tid), escape_latex(theorem.get("statement") or "")))
            content.append("\\paragraph{Proof.} %s \\hfill\\rule{0.5em}{0.5em}" % escape_latex(theorem.get("proof") or ""))
            content.append("")
        if content:
            rendered_sections.append((ident, section.get("title") or SECTION_TITLES.get(ident, ident), content))
    for ident, label, content in rendered_sections:
        lines.append("\\section{%s}" % escape_latex(label))
        lines.extend(content)
    ethics = str(bundle.get("ethics") or "").strip()
    license_text = str(bundle.get("license") or "").strip()
    if ethics or license_text:
        lines.append("\\section*{Ethics and License}")
        if ethics:
            lines.extend([escape_latex(ethics), ""])
        if license_text:
            lines.extend([escape_latex("License: " + license_text), ""])
    if verified_citations:
        lines.extend(["\\begin{thebibliography}{99}", ""])
        for key in sorted(verified_citations):
            citation = verified_citations[key]
            authors = ", ".join(str(name) for name in (citation.get("authors") or [])
                                if str(name).strip())
            parts = [escape_latex(citation.get("title") or "")]
            if authors:
                parts.insert(0, escape_latex(authors))
            details = []
            if citation.get("venue"):
                details.append(escape_latex(citation.get("venue")))
            if citation.get("year"):
                details.append(escape_latex(citation.get("year")))
            if citation.get("doi"):
                details.append(escape_latex("doi:" + str(citation.get("doi"))))
            if citation.get("arxiv"):
                details.append(escape_latex("arXiv:" + str(citation.get("arxiv"))))
            if citation.get("url"):
                details.append(escape_latex(str(citation.get("url"))))
            if details:
                parts.append(", ".join(details))
            lines.append("\\bibitem{%s} %s." % (bibkeys[key], ". ".join(parts)))
        lines.extend(["", "\\end{thebibliography}", ""])
    lines.extend(["\\end{document}", ""])
    tex = "\n".join(lines)
    if not tex.isascii():
        # escape_latex already folds input text; keep the final source portable.
        tex = "".join(ch if ord(ch) < 128 else "[U+%04X]" % ord(ch) for ch in tex)

    # Rendering can add a blocker for a malformed table/figure; fold those
    # back into the verification report before returning it.
    final_blockers = sorted(set(blockers))
    final_warnings = sorted(set(warnings))
    checks["blockers"] = final_blockers
    checks["warnings"] = final_warnings
    checks["status"] = "pass" if not final_blockers else "fail"
    checks["paper_ready"] = not final_blockers
    checks["table_provenance"]["ok"] = not any(
        "table" in item or "unknown_evidence" in item for item in final_blockers)
    checks["figure_provenance"]["ok"] = not any(
        "figure" in item for item in final_blockers)
    checks["figure_provenance"]["rendered"] = figure_records

    bib_lines: List[str] = []
    for key in sorted(verified_citations):
        c = verified_citations[key]
        fields = [("title", c.get("title")),
                  ("author", " and ".join(str(a) for a in (c.get("authors") or []))),
                  ("year", c.get("year")), ("journal", c.get("venue")),
                  ("doi", c.get("doi")), ("eprint", c.get("arxiv")),
                  ("url", c.get("url"))]
        body = ",\n".join("  %s = {%s}" % (name, str(value).replace("{", "").replace("}", "").replace("\n", " "))
                          for name, value in fields if value)
        bib_lines.append("@article{%s,\n%s\n}" % (bibkeys[key], body))
    bib = "\n\n".join(bib_lines) + ("\n" if bib_lines else "")

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "task_id": str(report.get("task_id") or ""),
        "paper_type": selected_type,
        "paper_type_reason": type_reason,
        "title": str(bundle.get("title") or report.get("question") or ""),
        "release": bundle.get("release") if isinstance(bundle.get("release"), Mapping) else {},
        "inputs": {"artifact_sha256": hashlib.sha256(
            _json_key_order(bundle).encode("utf-8")).hexdigest()},
        "counts": {"claims": len(claims_rows), "experiments": evidence_counts["experiments"],
                   "datasets": evidence_counts["datasets"], "tables": len(tables),
                   "figures": len(figures), "citations": len(verified_citations),
                   "verified_citations": len(verified_citations)},
        "checks": checks,
        "blockers": checks["blockers"],
        "warnings": checks["warnings"],
        "release_checklist": {
            "authors": evidence_counts["authors"] > 0,
            "affiliations": any(row.get("affiliation") for row in author_rows),
            "ethics": bool(ethics),
            "license": bool(license_text),
            "reproducibility": checks["reproducibility"]["ok"],
            "artifact_manifest": bool(bundle.get("release")),
            "human_approval": "required_before_release",
        },
    }
    return {"tex": tex, "bib": bib, "manifest": manifest,
            "checks": checks, "paper_type": selected_type,
            "blockers": final_blockers, "warnings": final_warnings,
            "sections": [row[0] for row in rendered_sections],
            "tables": len(tables), "figures": len(figures)}


def render_for_task(task_dir: Path | str,
                    report: Mapping[str, Any]) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """Return `(tex, manuscript_result)` when the task has an artifact bundle."""
    root = Path(task_dir)
    if not (root / ARTIFACT_FILE).is_file():
        return None, None
    artifacts = load_artifacts(root)
    if artifacts is None:
        blocker = "invalid_paper_artifacts"
        checks = {"status": "fail", "paper_ready": False,
                  "blockers": [blocker], "warnings": [],
                  "compile": {"status": "not_run"}}
        manifest = {"schema_version": SCHEMA_VERSION,
                    "task_id": str((report or {}).get("task_id") or ""),
                    "paper_type": "unknown", "title": "",
                    "checks": checks, "blockers": [blocker],
                    "warnings": [], "release_checklist": {}}
        return None, {"tex": "", "bib": "", "manifest": manifest,
                      "checks": checks, "paper_type": "unknown",
                      "blockers": [blocker], "warnings": [],
                      "sections": [], "tables": 0, "figures": 0}
    built = render_manuscript(report, artifacts, task_dir=root)
    return built["tex"], built


def write_sidecars(task_dir: Path | str,
                   built: Mapping[str, Any]) -> Dict[str, Any]:
    """Write the verified BibTeX and manuscript manifest as one generation."""
    root = Path(task_dir)
    bib_path = root / "references.bib"
    manifest_path = root / "manuscript_manifest.json"
    manifest = built.get("manifest") if isinstance(built.get("manifest"), dict) else {}
    from adverge.storage import generations as _generations

    _generations.commit_generation(
        root,
        {
            "references.bib": str(built.get("bib") or ""),
            "manuscript_manifest.json": json.dumps(
                manifest, indent=2, sort_keys=True) + "\n",
        },
        kind="manuscript",
        task_id=str(manifest.get("task_id") or root.name),
        extra={"paper_type": str(built.get("paper_type") or ""),
               "paper_ready": bool((built.get("checks") or {}).get("paper_ready"))},
    )
    return {"bib": str(bib_path), "manifest": str(manifest_path),
            "paper_type": str(built.get("paper_type") or ""),
            "paper_ready": bool((built.get("checks") or {}).get("paper_ready")),
            "blockers": list(built.get("blockers") or [])}


def record_compile(task_dir: Path | str, built: Mapping[str, Any],
                   result: Mapping[str, Any]) -> None:
    """Record a local TeX->PDF attempt in the check report and sidecar."""
    status = str(result.get("status") or "failed")
    entry = {"status": status, "reason": str(result.get("reason") or ""),
             "compiler": str(result.get("compiler") or "pdflatex"),
             "bytes": int(result.get("bytes") or 0)}
    checks = built.get("checks")
    if isinstance(checks, dict):
        checks["compile"] = entry
    manifest = built.get("manifest")
    if isinstance(manifest, dict):
        manifest_checks = manifest.get("checks")
        if isinstance(manifest_checks, dict):
            manifest_checks["compile"] = entry
        root = Path(task_dir)
        try:
            from adverge.storage import generations as _generations
            try:
                bib_bytes = _generations.read_file(
                    root, "references.bib", kind="manuscript")
            except OSError:
                bib_path = root / "references.bib"
                bib_bytes = bib_path.read_bytes() if bib_path.is_file() else b""
            files = {
                "manuscript_manifest.json": json.dumps(
                    manifest, indent=2, sort_keys=True) + "\n",
            }
            if bib_bytes or (root / "references.bib").is_file():
                files["references.bib"] = bib_bytes
            _generations.commit_generation(
                root, files, kind="manuscript",
                task_id=str(manifest.get("task_id") or root.name),
                extra={"compile": entry})
        except Exception:
            from adverge.storage import atomic as _storage_atomic
            try:
                _storage_atomic.atomic_write_json(
                    root / "manuscript_manifest.json", manifest)
            except OSError:
                pass


__all__ = ["ARTIFACT_FILE", "PAPER_TYPES", "classify", "load_artifacts",
           "record_compile", "render_for_task", "render_manuscript",
           "write_sidecars"]
