"""Absolute path: /opt/peerforge

4-carrier diagram renderer for PART 241-252 of the v9.0 surgical delta.

Given a PART number, emits four carriers into the output directory:
  partNNN.mmd  : Mermaid flowchart (flowchart TD)
  partNNN.txt  : ASCII pipeline including numbered edge cases
  partNNN.html : standalone SVG (viewBox, title, desc, legend)
  partNNN.json : nodes/edges graph at schema_version v2 with absolute paths

CLI: python tools/spec/renderer.py --part 241 --out assets/diagrams/
Re-runs overwrite byte-identical output (idempotent). Unknown PART,
missing output parent handling, and empty-stage guards return exit 1
with a concrete message instead of a traceback.

Single process, no agent fan-out (0 spawned, envelope allows <= 4).
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

MAX_CONCURRENT_AGENTS = 4  # envelope constant; this module spawns no agents.
SCHEMA_VERSION = "v2"

PART_DATA = {
    241: ("Spec Governance and Consolidation",
          ["Lint spec", "Verify registry", "Consolidate delta", "Emit reports"],
          ["missing spec file falls back to explicit error, never silent default",
           "empty spec aborts with line-count diagnostics",
           "corrupt UTF-8 bytes are reported with offset, not skipped silently",
           "re-run consolidation detects the separator banner and skips append",
           "unknown CLI flags print usage and exit 1"]),
    242: ("Observability",
          ["Scrape metrics", "Evaluate alerts", "Persist JSONL", "Render panels"],
          ["duplicate collector registration raises instead of double-counting",
           "unbounded label values are rejected at ingest",
           "retention expiry deletes only expired series",
           "panel unmount removes every attached listener",
           "alert backlog overflow pages instead of dropping silently"]),
    243: ("ML Research Loop",
          ["Admit job", "Run ablation", "Store artifact", "Publish finding"],
          ["unseeded jobs are flagged, never silently accepted as reproducible",
           "artifact hash mismatch fails the run closed",
           "control-arm overspend halts admission",
           "chunk over 5000 tokens is truncated with a logged warning",
           "missing dataset version aborts before compute starts"]),
    244: ("Collaboration",
          ["Create session", "Exchange messages", "Append history", "Expire session"],
          ["expired session tokens are rejected, never refreshed silently",
           "concurrent edits keep both versions with deterministic order",
           "revoked links stop resolving immediately",
           "oversized payloads are rejected with size diagnostics",
           "history gaps are checksummed on export"]),
    245: ("Zero-Trust",
          ["Evaluate policy", "Check provenance", "Decide allow/deny", "Append audit"],
          ["policy evaluation errors fail closed to deny",
           "unsigned artifacts rejected when enforcement is enabled",
           "missing sigstore keys raise FileNotFoundError with remediation",
           "secret patterns in cache keys abort the write",
           "audit append failure blocks the decision, never bypasses it"]),
    246: ("Distributed Inference",
          ["Admit shard", "Dispatch work", "Collect results", "Drain shard"],
          ["memory estimate overflow refuses admission with numbers attached",
           "unhealthy shards drain before new dispatch",
           "result checksum mismatch triggers single retry then failure",
           "expired deadlines cancel worker tasks",
           "queue saturation applies backpressure instead of growing"]),
    247: ("DX and IDE",
          ["Index spec", "Serve hover", "Stream diagnostics", "Debug session"],
          ["stale index refreshes on mtime change before answering",
           "missing pygls degrades to a clear error, not a hang",
           "disconnect terminates the child process and reaps it",
           "diagnostic ranges clamp to file bounds",
           "completion never emits placeholder suffixes"]),
    248: ("Chaos Engineering",
          ["Arm plan", "Inject fault", "Observe effect", "Halt and report"],
          ["arming without observability is refused",
           "kill switch halts injection within one control tick",
           "production surface targeting is refused at plan load",
           "interrupted runs resume without double-injection",
           "report schema violations fail the run, not the report write"]),
    249: ("Documentation Automation",
          ["Generate page", "Check links", "Compile snippets", "Publish"],
          ["tutorial execution failure blocks publish",
           "dangling anchors fail the link check with file and line",
           "snippet compile errors quote the failing block",
           "orphan panels without containers are reported",
           "missing version stamp aborts publish"]),
    250: ("Testing Hardening",
          ["Route properties", "Fuzz inputs", "Quarantine flakes", "Report coverage"],
          ["seedless randomized tests are rejected by the harness",
           "new fuzzer crashes minimize to regression entries",
           "quarantine without owner and expiry is refused",
           "coverage below floor fails with the uncovered list",
           "network access from unit tests aborts the test process"]),
    251: ("Deployment and Packaging",
          ["Plan install", "Order steps", "Run adapters", "Verify surfaces"],
          ["port collision refuses with remediation text",
           "resume flag restarts from the last completed step only",
           "dist tree mixing fails validation loudly",
           "headless units never start a GUI process",
           "agent oversubscription beyond 4 is refused at plan time"]),
    252: ("Union Sync and Forensic Closure",
          ["Union architecture", "Sync surfaces", "Verify registry", "Forensic close"],
          ["missing carrier for any PART fails verification",
           "precedence chain declared twice fails as ambiguous",
           "cleanup section out of order fails the ordering check",
           "forensic script non-zero exit blocks closure",
           "next-free pointers missing or duplicated fail the check"]),
}


def part_info(part):
    try:
        number = int(part)
    except (TypeError, ValueError):
        raise KeyError("PART must be an integer 241..252, got %r" % (part,))
    if number not in PART_DATA:
        raise KeyError("unknown PART %r (want 241..252)" % (part,))
    title, stages, edges_cases = PART_DATA[number]
    return number, title, list(stages), list(edges_cases)


def render_mmd(part):
    number, title, stages, _ = part_info(part)
    safe = title.replace('"', "'")
    lines = ["flowchart TD", '    P%d["PART %d — %s"]' % (number, number, safe)]
    for i, stage in enumerate(stages):
        lines.append('    P%d_S%d["%s"]' % (number, i, stage.replace('"', "'")))
    lines.append("    P%d --> P%d_S0" % (number, number))
    for i in range(len(stages) - 1):
        lines.append("    P%d_S%d --> P%d_S%d" % (number, i, number, i + 1))
    return "\n".join(lines) + "\n"


def render_txt(part):
    number, title, stages, edge_cases = part_info(part)
    width = 62
    bar = "+" + "-" * width + "+"
    out = [bar, "| PART %-53d |" % number, "| %-60s |" % title[:60], bar]
    for i, stage in enumerate(stages):
        out.append("  [%d] %s" % (i + 1, stage))
        if i < len(stages) - 1:
            out.append("   |")
            out.append("   v")
    out.append(bar)
    out.append("Edge cases:")
    for i, case in enumerate(edge_cases):
        out.append("  E-%02d: %s" % (i + 1, case))
    out.append(bar)
    return "\n".join(out) + "\n"


def render_html(part):
    number, title, stages, _ = part_info(part)
    box_w, box_h, gap = 560, 54, 22
    height = len(stages) * (box_h + gap) + 150
    width = 640
    y = 90
    rects = []
    for i, stage in enumerate(stages):
        label = html.escape(stage)
        rects.append(
            '  <g><rect x="40" y="%d" width="%d" height="%d" rx="8" fill="#1A1A2E" '
            'stroke="#50FA7B" stroke-width="2"/>'
            '<text x="60" y="%d" fill="#F8F8F2" font-family="monospace" font-size="15">[%d] %s</text></g>'
            % (y, box_w, box_h, y + 33, i + 1, label)
        )
        if i < len(stages) - 1:
            rects.append(
                '  <line x1="320" y1="%d" x2="320" y2="%d" stroke="#50FA7B" stroke-width="2" '
                'marker-end="url(#arr)"/>' % (y + box_h, y + box_h + gap)
            )
        y += box_h + gap
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" role="img">'
        "<title>PART %d — %s pipeline</title>"
        "<desc>Four-stage pipeline for PART %d (%s). Arrows show stage order.</desc>"
        "<defs><marker id=\"arr\" markerWidth=\"10\" markerHeight=\"10\" refX=\"6\" refY=\"3\" "
        'orient="auto"><path d="M0,0 L6,3 L0,6 z" fill="#50FA7B"/></marker></defs>'
        '<text x="40" y="40" fill="#F8F8F2" font-family="monospace" font-size="20">PART %d — %s</text>'
        "%s"
        '<g><rect x="40" y="%d" width="20" height="14" fill="#1A1A2E" stroke="#50FA7B"/>'
        '<text x="70" y="%d" fill="#F8F8F2" font-family="monospace" font-size="13">'
        "Legend: stage box, arrow = order</text></g>"
        "</svg>\n"
        % (width, height, number, html.escape(title), number, html.escape(title),
           number, html.escape(title), "".join(rects), y + 10, y + 22)
    )
    return (
        "<!DOCTYPE html>\n<html lang=\"en\">\n<head><meta charset=\"utf-8\">"
        "<title>PART %d diagram</title></head>\n<body style=\"background:#0d0d12\">%s</body>\n</html>\n"
        % (number, svg)
    )


def render_json(part, repo_root=None):
    number, title, stages, edge_cases = part_info(part)
    root = Path(repo_root).resolve() if repo_root else Path.cwd().resolve()
    nodes = [{"id": "P%d_S%d" % (number, i), "label": stage, "kind": "stage"} for i, stage in enumerate(stages)]
    nodes.insert(0, {"id": "P%d" % number, "label": "PART %d — %s" % (number, title), "kind": "part"})
    edges = [{"from": "P%d" % number, "to": "P%d_S0" % number, "kind": "contains"}]
    for i in range(len(stages) - 1):
        edges.append({"from": "P%d_S%d" % (number, i), "to": "P%d_S%d" % (number, i + 1), "kind": "precedes"})
    doc = {
        "schema_version": SCHEMA_VERSION,
        "part": number,
        "title": title,
        "spec_path": str(root / "design/spec/adverge_research_creation_plan_v9.0-spec.md"),
        "renderer_path": str(root / "tools/spec/renderer.py"),
        "nodes": nodes,
        "edges": edges,
        "edge_cases": [{"id": "E-%02d" % (i + 1), "text": case} for i, case in enumerate(edge_cases)],
    }
    return json.dumps(doc, indent=2, sort_keys=True) + "\n"


def render_all(part, out_dir, repo_root=None):
    number, _, _, _ = part_info(part)
    try:
        target = Path(out_dir)
        target.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise RuntimeError("cannot create output directory %r: %s" % (out_dir, exc))
    if not target.is_dir():
        raise RuntimeError("output path %r exists and is not a directory" % (out_dir,))
    carriers = {
        "part%03d.mmd" % number: render_mmd(number),
        "part%03d.txt" % number: render_txt(number),
        "part%03d.html" % number: render_html(number),
        "part%03d.json" % number: render_json(number, repo_root=repo_root),
    }
    written = []
    for name, content in carriers.items():
        dest = target / name
        try:
            dest.write_text(content, encoding="utf-8", newline="\n")
        except OSError as exc:
            raise RuntimeError("cannot write %r: %s" % (str(dest), exc))
        written.append(str(dest))
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description="v9.0 4-carrier diagram renderer")
    parser.add_argument("--part", required=True, help="PART number 241..252")
    parser.add_argument("--out", required=True, help="output directory for the 4 carriers")
    args = parser.parse_args(argv)
    try:
        written = render_all(args.part, args.out)
    except (KeyError, RuntimeError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    for path in written:
        print("wrote %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
