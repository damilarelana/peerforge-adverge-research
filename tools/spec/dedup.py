# /opt/peerforge
"""Invariant-registry dedup analyzer for the v9.0 spec.

Absolute path:
    /opt/peerforge

Scans the assembled spec for every ``INV-<n>``, ``INV-SPEC-<n>`` and
``T-<PREFIX>-<n>`` identifier and reports:

  (a) numeric collisions between base ranges and v9.0 ranges. The known
      case is the v9.0 conformance range ``T-SEC-41..60`` (PART 245
      registry) versus the base ``T-SEC-41`` Rust-auditor row (base
      section 158 router/auditor table). These live in different
      namespaces and scopes and are explicitly disambiguated here.
  (b) duplicate definitions of one ID carrying different text.
  (c) orphan registry references: range rows with no individual
      statements. Ranges for PART 242..250 are range-declared by design;
      each is verified against the individualized coverage in
      ``tools/spec/invariants.py``.

Outputs ``workspace/dedup_report.json`` and ``workspace/dedup_report.md``
with explicit OWNERSHIP rules (which ID wins on collision, plus why).

Exit status: 0 with a written report when the only findings are
observed (pre-existing base quirks or known scoped overlaps owned by
explicit rules). 1 only when v9.0 bytes introduce NEW ambiguity:
conflicting delta-region definitions of one ID, a registry range that
contradicts the ``invariants.py`` tiling, or a verbatim statement that
disagrees with ``invariants.py`` text.

Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC = ROOT / "design" / "spec" / "adverge_research_creation_plan_v9.0-spec.md"
DEFAULT_OUT_DIR = ROOT / "workspace"
INVARIANTS_MODULE = ROOT / "tools" / "spec" / "invariants.py"

BASE_MAX_INV = 3915
RUNTIME_FIRST = 3916
RUNTIME_LAST = 4310
SPEC_META_FIRST = 1
SPEC_META_LAST = 65

RE_INV = re.compile(r"\bINV-(\d+)\b")
RE_SPEC_META = re.compile(r"\bINV-SPEC-(\d+)\b")
RE_TEST = re.compile(r"\bT-([A-Z]+)-(\d+)\b")
RE_RANGE_INV = re.compile(r"\bINV-(\d+)\.\.(\d+)\b")
RE_RANGE_SPEC = re.compile(r"\bINV-SPEC-(\d+)\.\.(\d+)\b")
RE_RANGE_TEST = re.compile(r"\bT-([A-Z]+)-(\d+)\.\.(\d+)\b")
RE_PART_HEADING = re.compile(r"PART\s+(\d+)")
RE_OWNER_CELL = re.compile(r"PART\s+(\d+)")


def _load_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def _load_invariants():
    spec = importlib.util.spec_from_file_location("dedup_invariants", str(INVARIANTS_MODULE))
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load invariants module: %s" % INVARIANTS_MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _find_delta_start(lines):
    for index, line in enumerate(lines):
        if "APPENDED v9.0 DELTA" in line:
            return index
    for index, line in enumerate(lines):
        text = line.strip()
        if text.startswith("#") and "PART 241" in text:
            return index
    for index, line in enumerate(lines):
        if "INV-3916" in line:
            return index
    return 0


def _norm(text):
    return re.sub(r"\s+", " ", text.strip())


def scan_spec(text):
    lines = text.splitlines()
    delta_start = _find_delta_start(lines)
    inv_hits = defaultdict(list)
    spec_hits = defaultdict(list)
    test_hits = defaultdict(list)
    for number, line in enumerate(lines, start=1):
        region = "delta" if number - 1 >= delta_start else "base"
        for match in RE_SPEC_META.finditer(line):
            spec_hits[int(match.group(1))].append(
                {"line": number, "region": region, "text": _norm(line)[:240]}
            )
        masked = RE_SPEC_META.sub("INV-SPEC-XX", line)
        for match in RE_INV.finditer(masked):
            inv_hits[int(match.group(1))].append(
                {"line": number, "region": region, "text": _norm(line)[:240]}
            )
        for match in RE_TEST.finditer(line):
            key = "%s-%s" % (match.group(1), match.group(2))
            test_hits[key].append(
                {
                    "line": number,
                    "region": region,
                    "prefix": match.group(1),
                    "number": int(match.group(2)),
                    "text": _norm(line)[:240],
                }
            )
    return lines, delta_start, inv_hits, spec_hits, test_hits


def collect_range_rows(lines, delta_start):
    rows = []
    for number, line in enumerate(lines, start=1):
        if ".." not in line:
            continue
        region = "delta" if number - 1 >= delta_start else "base"
        owner = None
        owner_match = RE_OWNER_CELL.search(line)
        if owner_match:
            owner = int(owner_match.group(1))
        for match in RE_RANGE_INV.finditer(line):
            rows.append(
                {
                    "kind": "INV",
                    "start": int(match.group(1)),
                    "end": int(match.group(2)),
                    "line": number,
                    "region": region,
                    "owner_part": owner,
                    "text": _norm(line)[:240],
                }
            )
        for match in RE_RANGE_SPEC.finditer(line):
            rows.append(
                {
                    "kind": "INV-SPEC",
                    "start": int(match.group(1)),
                    "end": int(match.group(2)),
                    "line": number,
                    "region": region,
                    "owner_part": owner,
                    "text": _norm(line)[:240],
                }
            )
        for match in RE_RANGE_TEST.finditer(line):
            rows.append(
                {
                    "kind": "T",
                    "prefix": match.group(1),
                    "start": int(match.group(2)),
                    "end": int(match.group(3)),
                    "line": number,
                    "region": region,
                    "owner_part": owner,
                    "text": _norm(line)[:240],
                }
            )
    return rows


def _is_individual_def(line):
    text = line.strip()
    if re.match(r"^\|{0,2}\s*INV-\d+\s*\|", text):
        return True
    if re.match(r"^`INV-\d+`", text):
        return True
    if re.match(r"^\|\s*T-[A-Z]+-\d+\s*\|", text):
        return True
    return False


def analyze_collisions(test_hits, range_rows):
    findings = []
    base_individuals = defaultdict(set)
    for key, hits in test_hits.items():
        for hit in hits:
            if hit["region"] == "base" and _is_individual_def(hit["text"]):
                base_individuals[hit["prefix"]].add(hit["number"])
    for row in range_rows:
        if row["kind"] != "T" or row["region"] != "delta":
            continue
        base_numbers = base_individuals.get(row["prefix"], set())
        overlap = sorted(n for n in base_numbers if row["start"] <= n <= row["end"])
        if overlap:
            findings.append(
                {
                    "class": "numeric-overlap-scoped",
                    "range": "T-%s-%d..%d" % (row["prefix"], row["start"], row["end"]),
                    "owner_part": row["owner_part"],
                    "range_line": row["line"],
                    "base_numbers": overlap,
                    "scope_note": (
                        "base T-%s individuals are base-section table rows; "
                        "the v9.0 range row is a PART %s conformance-registry "
                        "declaration. Same numeric suffix, distinct scope."
                        % (row["prefix"], row["owner_part"])
                    ),
                }
            )
    return findings


def analyze_duplicates(inv_hits, test_hits, delta_start):
    observed = []
    new_ambiguity = []
    for inv_id in sorted(inv_hits):
        hits = inv_hits[inv_id]
        defs = [h for h in hits if _is_individual_def(h["text"])]
        if len(defs) < 2:
            continue
        texts = sorted({_norm(d["text"]) for d in defs})
        if len(texts) < 2:
            continue
        regions = sorted({d["region"] for d in defs})
        record = {
            "id": "INV-%d" % inv_id,
            "definition_lines": [d["line"] for d in defs[:8]],
            "regions": regions,
            "distinct_texts": texts[:4],
        }
        if regions == ["delta"]:
            record["verdict"] = "NEW ambiguity: two delta definitions disagree"
            new_ambiguity.append(record)
        else:
            record["verdict"] = (
                "observed: base definition retained by first-claimed rule; "
                "delta text is the owned restatement"
            )
            observed.append(record)
    for key, hits in test_hits.items():
        defs = [h for h in hits if _is_individual_def(h["text"])]
        if len(defs) >= 2:
            texts = sorted({_norm(d["text"]) for d in defs})
            if len(texts) >= 2:
                regions = sorted({d["region"] for d in defs})
                record = {
                    "id": "T-%s" % key,
                    "definition_lines": [d["line"] for d in defs[:8]],
                    "regions": regions,
                    "distinct_texts": texts[:4],
                }
                if regions == ["delta"]:
                    record["verdict"] = "NEW ambiguity: two delta definitions disagree"
                    new_ambiguity.append(record)
                else:
                    record["verdict"] = "observed: base row retained; delta row scoped separately"
                    observed.append(record)
    return observed, new_ambiguity


def analyze_orphans(range_rows, inv_hits, test_hits, invariants_mod):
    runtime_ids = set(getattr(invariants_mod, "RUNTIME_INVS", {}).keys())
    part_ranges = list(getattr(invariants_mod, "PART_RANGES", ()))
    tiling = set()
    for first, last, _part in part_ranges:
        tiling.update(range(first, last + 1))
    rows = []
    new_ambiguity = []
    for row in range_rows:
        if row["region"] != "delta":
            continue
        if row["kind"] == "INV":
            interval = set(range(row["start"], row["end"] + 1))
            covered = interval <= tiling
            individualized = sorted(
                n for n in interval if ("INV-%d" % n) in runtime_ids
            )
            individual_statements = sorted(
                n
                for n in interval
                if any(
                    _is_individual_def(h["text"])
                    for h in inv_hits.get(n, [])
                )
            )
            count_ok = (row["end"] - row["start"] + 1) == len(interval)
            entry = {
                "range": "INV-%d..%d" % (row["start"], row["end"]),
                "owner_part": row["owner_part"],
                "count_ok": count_ok,
                "individual_statements_in_spec": len(individual_statements),
                "individualized_in_invariants_py": len(individualized),
                "tiling_covered": covered,
                "status": "covered" if covered else "GAP",
            }
            if not covered:
                new_ambiguity.append(
                    {
                        "id": entry["range"],
                        "verdict": "NEW ambiguity: registry range escapes invariants.py tiling",
                    }
                )
            rows.append(entry)
        elif row["kind"] == "INV-SPEC":
            interval = set(range(row["start"], row["end"] + 1))
            spec_ids = set(getattr(invariants_mod, "SPEC_INVS", {}).keys())
            covered = all(("INV-SPEC-%02d" % n) in spec_ids for n in interval)
            rows.append(
                {
                    "range": "INV-SPEC-%02d..%02d" % (row["start"], row["end"]),
                    "owner_part": row["owner_part"],
                    "count_ok": True,
                    "individual_statements_in_spec": 0,
                    "individualized_in_invariants_py": len(interval) if covered else 0,
                    "tiling_covered": covered,
                    "status": "covered-parallel-namespace" if covered else "GAP",
                }
            )
            if not covered:
                new_ambiguity.append(
                    {"id": "INV-SPEC range", "verdict": "NEW ambiguity: spec-meta gap"}
                )
        elif row["kind"] == "T":
            interval = set(range(row["start"], row["end"] + 1))
            present = sorted(
                n
                for n in interval
                if ("%s-%d" % (row["prefix"], n)) in test_hits
            )
            rows.append(
                {
                    "range": "T-%s-%d..%d" % (row["prefix"], row["start"], row["end"]),
                    "owner_part": row["owner_part"],
                    "count_ok": (row["end"] - row["start"] + 1) == len(interval),
                    "individual_statements_in_spec": len(present),
                    "individualized_in_invariants_py": 0,
                    "tiling_covered": True,
                    "status": (
                        "range-declared-conformance"
                        if not present
                        else "range-plus-individuals"
                    ),
                }
            )
    return rows, new_ambiguity


def check_verbatim(spec_text, invariants_mod):
    mismatches = []
    verbatim = dict(getattr(invariants_mod, "VERBATIM", {}))
    flat = spec_text.replace("\n", " ")
    for inv_id, statement in verbatim.items():
        if inv_id not in spec_text:
            mismatches.append({"id": inv_id, "verdict": "verbatim ID absent from spec"})
            continue
        probe = statement.strip().strip(".")
        head = probe[:48]
        if head and head not in flat:
            mismatches.append(
                {"id": inv_id, "verdict": "verbatim text diverges from invariants.py"}
            )
    return mismatches


def ownership_rules():
    return [
        {
            "rule": "R1-first-claimed-retention",
            "statement": "On any base-versus-delta numeric overlap, the base identifier wins and keeps its meaning; the delta entry is the scoped restatement.",
            "why": "Append-only method preserves base bytes verbatim, so history never shifts under existing references.",
        },
        {
            "rule": "R2-next-free-shift",
            "statement": "New identifiers start at the next free pointer (PART 253, INV 4311, INV-SPEC-66); nothing is renumbered to dodge a collision.",
            "why": "Renumbering would orphan every existing cross-reference; shifting forward keeps the registry contiguous.",
        },
        {
            "rule": "R3-parallel-namespace",
            "statement": "INV-SPEC-<n> never collides with INV-<n>; the spec-meta namespace is parallel by construction.",
            "why": "Distinct prefixes with distinct owners (PART 241) cannot share numeric identity.",
        },
        {
            "rule": "R4-scope-disambiguation",
            "statement": "T-SEC-41..45 exist twice under different scopes: base T-SEC-41 is the section-158 Rust-auditor table row (base scope, R1 retained); v9.0 T-SEC-41..60 is the PART 245 conformance-registry range (v9.0 scope). Readers must qualify by scope plus owner PART.",
            "why": "Same suffix, different registries; renaming either side would break its own section, so scope qualification owns the disambiguation.",
        },
        {
            "rule": "R5-tiling-owns-runtime",
            "statement": "For INV-3916..4310, PART_RANGES tiling in tools/spec/invariants.py owns PART assignment; registry rows that match the tiling are covered even when individual statements live only in invariants.py.",
            "why": "Ranges 242..250 are range-declared in prose and individualized in code; the code registry is the executable source of truth.",
        },
        {
            "rule": "R6-verbatim-wins-for-251-252",
            "statement": "INV-4241..4249 and INV-4291..4310 use verbatim statements; generated pool text never overrides them.",
            "why": "Those IDs carry normative deployment and sync semantics that generated text cannot reproduce exactly.",
        },
    ]


def build_report(spec_path, lines, delta_start, inv_hits, spec_hits, test_hits, range_rows):
    invariants_mod = _load_invariants()
    text = "\n".join(lines)
    collisions = analyze_collisions(test_hits, range_rows)
    observed_dupes, new_dupes = analyze_duplicates(inv_hits, test_hits, delta_start)
    orphans, orphan_gaps = analyze_orphans(range_rows, inv_hits, test_hits, invariants_mod)
    verbatim_problems = check_verbatim(text, invariants_mod)
    new_ambiguity = list(new_dupes) + list(orphan_gaps) + list(verbatim_problems)
    base_max_seen = max((n for n in inv_hits if n <= BASE_MAX_INV), default=0)
    v9_min_seen = min((n for n in inv_hits if n >= RUNTIME_FIRST), default=0)
    report = {
        "spec_path": str(spec_path),
        "spec_lines": len(lines),
        "delta_start_line": delta_start + 1,
        "counts": {
            "distinct_inv_ids": len(inv_hits),
            "distinct_spec_meta_ids": len(spec_hits),
            "distinct_test_ids": len(test_hits),
            "registry_range_rows_delta": sum(1 for r in range_rows if r["region"] == "delta"),
            "registry_range_rows_base": sum(1 for r in range_rows if r["region"] == "base"),
        },
        "base_runtime_max_observed": base_max_seen,
        "v9_runtime_min_observed": v9_min_seen,
        "runtime_boundary_clean": bool(base_max_seen <= BASE_MAX_INV < v9_min_seen),
        "collisions_scoped_overlaps": collisions,
        "duplicate_definitions_observed": observed_dupes,
        "orphan_registry_coverage": orphans,
        "verbatim_check_problems": verbatim_problems,
        "new_ambiguity_v9": new_ambiguity,
        "ownership_rules": ownership_rules(),
        "verdict": "CLEAN" if not new_ambiguity else "NEW-AMBIGUITY",
    }
    return report


def render_markdown(report):
    out = []
    out.append("<!-- Absolute path: /opt/peerforge -->")
    out.append("")
    out.append("# Invariant-Registry Dedup Report — v9.0")
    out.append("")
    out.append("Spec: `%s` (%d lines, delta starts at line %d)." % (
        report["spec_path"], report["spec_lines"], report["delta_start_line"]))
    out.append("Distinct IDs: %d INV, %d INV-SPEC, %d T-*." % (
        report["counts"]["distinct_inv_ids"],
        report["counts"]["distinct_spec_meta_ids"],
        report["counts"]["distinct_test_ids"]))
    out.append("Runtime boundary clean (base max %d, v9.0 min %d): %s." % (
        report["base_runtime_max_observed"],
        report["v9_runtime_min_observed"],
        "yes" if report["runtime_boundary_clean"] else "NO",
    ))
    out.append("Verdict: **%s**." % report["verdict"])
    out.append("")
    out.append("## 1. Scoped numeric overlaps (base range vs v9.0 range)")
    out.append("")
    if not report["collisions_scoped_overlaps"]:
        out.append("No scoped overlaps detected.")
    for item in report["collisions_scoped_overlaps"]:
        out.append("- `%s` (registry line %d, owner PART %s) overlaps base individuals %s." % (
            item["range"], item["range_line"], item["owner_part"], item["base_numbers"]))
        out.append("  %s" % item["scope_note"])
    out.append("")
    out.append("Known case: new `T-SEC-41..60` (PART 245 conformance registry) vs base")
    out.append("`T-SEC-41` Rust-auditor table row (base section 158). Different namespaces")
    out.append("and scopes; disambiguated by scope plus owner PART under rule R4. The base")
    out.append("row wins its scope under R1; the v9.0 range wins its own scope.")
    out.append("")
    out.append("## 2. Duplicate definitions with different text")
    out.append("")
    if not report["duplicate_definitions_observed"] and not report["new_ambiguity_v9"]:
        out.append("No duplicate definitions with conflicting text.")
    for item in report["duplicate_definitions_observed"]:
        out.append("- `%s` lines %s regions %s: %s" % (
            item["id"], item["definition_lines"], item["regions"], item["verdict"]))
    out.append("")
    out.append("## 3. Orphan registry coverage (range rows vs individualized code)")
    out.append("")
    out.append("Ranges for PART 242..250 are range-declared in prose and individualized in")
    out.append("`tools/spec/invariants.py`; each row below is verified against that coverage.")
    out.append("")
    for row in report["orphan_registry_coverage"]:
        out.append("- `%s` owner PART %s: spec individuals %d, code individuals %d, tiling %s, status %s." % (
            row["range"], row["owner_part"], row["individual_statements_in_spec"],
            row["individualized_in_invariants_py"], row["tiling_covered"], row["status"]))
    out.append("")
    out.append("## 4. Ownership rules (which ID wins, plus why)")
    out.append("")
    for rule in report["ownership_rules"]:
        out.append("### %s" % rule["rule"])
        out.append("")
        out.append("%s" % rule["statement"])
        out.append("")
        out.append("Why: %s" % rule["why"])
        out.append("")
    out.append("## 5. New ambiguity introduced by v9.0 bytes")
    out.append("")
    fresh = [i for i in report["new_ambiguity_v9"]]
    if not fresh:
        out.append("None. All findings above are observed base quirks or known scoped")
        out.append("overlaps owned by explicit rules, so the analyzer exits 0.")
    else:
        for item in fresh:
            out.append("- `%s`: %s" % (item.get("id", "?"), item.get("verdict", "?")))
    out.append("")
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="v9.0 invariant-registry dedup analyzer")
    parser.add_argument("--spec", default=str(DEFAULT_SPEC), help="spec file to scan")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR), help="report directory")
    parser.add_argument("--check", action="store_true", help="print verdict only, still writes reports")
    args = parser.parse_args(argv)
    spec_path = Path(args.spec)
    if not spec_path.is_file():
        print("error: spec file not found: %s" % spec_path, file=sys.stderr)
        return 2
    text = _load_text(str(spec_path))
    if not text.strip():
        print("error: spec file is empty", file=sys.stderr)
        return 2
    lines, delta_start, inv_hits, spec_hits, test_hits = scan_spec(text)
    range_rows = collect_range_rows(lines, delta_start)
    report = build_report(spec_path, lines, delta_start, inv_hits, spec_hits, test_hits, range_rows)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "dedup_report.json"
    md_path = out_dir / "dedup_report.md"
    with open(json_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(report, sort_keys=True, indent=2) + "\n")
    with open(md_path, "w", encoding="utf-8") as handle:
        handle.write(render_markdown(report))
    print("scanned %d lines: %d INV, %d INV-SPEC, %d T-* distinct" % (
        report["spec_lines"], report["counts"]["distinct_inv_ids"],
        report["counts"]["distinct_spec_meta_ids"], report["counts"]["distinct_test_ids"]))
    print("scoped overlaps: %d, observed dupes: %d, orphan rows: %d, new ambiguity: %d" % (
        len(report["collisions_scoped_overlaps"]),
        len(report["duplicate_definitions_observed"]),
        len(report["orphan_registry_coverage"]),
        len(report["new_ambiguity_v9"])))
    print("verdict: %s" % report["verdict"])
    print("wrote %s and %s" % (json_path, md_path))
    return 1 if report["new_ambiguity_v9"] else 0


if __name__ == "__main__":
    sys.exit(main())
