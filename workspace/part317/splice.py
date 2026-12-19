#!/usr/bin/env python3
"""Splice PART 317 into the specification, reversibly.

Rules enforced here, each as an assertion rather than a comment:

  1. The base is the exact file whose sha256 is recorded below.
  2. The only banner lines changed are the five named; every other line before the
     appended block is byte-identical.
  3. The appended block is the assembled Part, verbatim, preceded by one rule.
  4. Reverse verification: removing the appended block and reverting the five
     lines reproduces the base byte-for-byte. That is the proof of "no feature
     breakage" — nothing else in 208,197 lines moved.

    python3 workspace/part317/splice.py --dry-run
    python3 workspace/part317/splice.py --apply
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "design/spec/adverge_research_creation_plan_v9.10-spec.md"
PART = ROOT / "workspace/part317/part317.md"
BASE_SHA = "95d7558ebeceadd9b4e2f00770eadb7f5e19aef0e4a9fb7ca9ebcceb3ed065a8"

BANNER = [
    (
        "> **Document:** `design/spec/adverge_research_creation_plan_v9.9-spec.md` (clean current-state build spec)",
        "> **Document:** `design/spec/adverge_research_creation_plan_v9.10-spec.md` (clean current-state build spec)",
    ),
    (
        "> **Provenance:** historical banners in `design/spec/audits/version_banners_provenance.md`; plan audit in `design/spec/audits/plan_audit_provenance.md`; byte-verbatim v9.9.4 archive in `design/spec/archive/adverge_research_creation_plan_v9.9-provenance.md`",
        "> **Provenance:** historical banners in `design/spec/audits/version_banners_provenance.md`; plan audit in `design/spec/audits/plan_audit_provenance.md`; byte-verbatim v9.9.4 archive in `design/spec/archive/adverge_research_creation_plan_v9.9-provenance.md`; byte-verbatim archive of this document in `design/spec/archive/adverge_research_creation_plan_v9.10-spec.md`",
    ),
    (
        "# PEERFORGE ADVERGE v9.9.5 — CURRENT-STATE BUILD SPECIFICATION (PART 316 TERMINAL)",
        "# PEERFORGE ADVERGE v9.10 — CURRENT-STATE BUILD SPECIFICATION (PART 317 TERMINAL)",
    ),
    (
        "> **Precedence:** PART 316 > PART 315 > PART 314 > PART 313 > PART 312 > PART 311 > … on touched surfaces only.",
        "> **Precedence:** PART 317 > PART 316 > PART 315 > PART 314 > PART 313 > PART 312 > PART 311 > … on touched surfaces only.",
    ),
    (
        "> **Identifier allocation:** PART 316; INV-5448..5479 (32); CHK-681..713 (33). The ranges the previous banner called free (PART 315, INV-5401, CHK-647) are already defined in this file; §316.0.5 records the measurement.",
        "> **Identifier allocation:** PART 317; INV-5487..5519 (33); CHK-735..769 (35). The previous cursors (banner INV-5480 / CHK-714; tail INV-5486 / CHK-734) were stale — INV-5486 and CHK-734 already exist in this file — so §317.20 measures the real maximum and records the corrected cursor.",
    ),
    (
        "> **Next free after this revision:** PART 317; INV-5480; CHK-714.",
        "> **Next free after this revision:** PART 318; INV-5520; CHK-770.",
    ),
    (
        "> **Nature:** additive arrangement and one missing capability. PART 314's fence ledger stands unchanged. PART 316 fixes the arrangement of the surfaces that already exist (destination hubs, rail tiers, a density ramp, a tooltip gate), adds the curated-source shelf with its API, CLI, workspace and tests, and adds one panel (`sources`) with a two-line delta to `gui/frontend/nav.js`. No panel is deleted, no destination is added, no colour token changes.",
        "> **Nature:** additive capability plus one new failure model. PART 316's surfaces stand unchanged. PART 317 makes the harness-to-LLM binding an explicit four-layer activation cascade (matrix → switch → workflow → runtime), makes an unassigned harness a first-class disabled state, adds per-workflow membership with graceful drain, classifies every failure onto a harness or LLM axis, keeps one circuit per LLM so a correlated outage costs one breaker, and continues a run down to one survivor with labelled output, live health, and an explicit continue/pause decision. No destination, panel, palette literal or existing module body changes; two regions mount inside the existing `agents-view` panel and the status strip gains one cell.",
    ),
]

JOINER = "\n\n---\n\n"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true")
    group.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)

    base = SPEC.read_text(encoding="utf-8")
    part = PART.read_text(encoding="utf-8").rstrip("\n")
    report: dict[str, object] = {"base_sha256": sha(base), "part_sha256": sha(part)}

    if sha(base) != BASE_SHA:
        print(json.dumps({
            "error": "base sha256 is not the recorded pre-Part base; refusing to append",
            "expected": BASE_SHA, "found": sha(base),
        }, indent=2))
        return 1

    tail = ("# END-SPEC ADDENDUM — PART 316\n\n"
            "> **Next free after PART 316:** PART 317; INV-5486; CHK-734.")
    if not base.rstrip("\n").endswith(tail):
        print(json.dumps({"error": "base does not end with the PART 316 addendum",
                          "tail": base[-220:]}, indent=2))
        return 1

    lines = base.split("\n")
    head = lines[:12]
    applied = []
    for old, new in BANNER:
        hits = [i for i, line in enumerate(head) if line == old]
        if len(hits) != 1:
            print(json.dumps({"error": "banner line not found exactly once",
                              "line": old[:90], "hits": hits}, indent=2))
            return 1
        head[hits[0]] = new
        applied.append(hits[0])
    spliced = "\n".join(head + lines[12:]).rstrip("\n") + JOINER + part + "\n"

    # Reverse verification: the splice must be exactly the base plus the block.
    recovered = spliced.rstrip("\n")
    suffix = JOINER + part
    if not recovered.endswith(suffix):
        print(json.dumps({"error": "reverse check failed: appended block not contiguous"},
                         indent=2))
        return 1
    back = recovered[: -len(suffix)].rstrip("\n") + "\n"
    for old, new in BANNER:
        back = back.replace(new, old, 1)
    report["reversible"] = sha(back) == BASE_SHA
    report["added_bytes"] = len(spliced.encode()) - len(base.encode())
    report["lines_before"] = base.count("\n") + 1
    report["lines_after"] = spliced.count("\n") + 1
    if not report["reversible"]:
        print(json.dumps({"error": "reverse verification failed", **report}, indent=2))
        return 1

    if args.apply:
        SPEC.write_text(spliced, encoding="utf-8")
        report["written"] = str(SPEC)
        report["sha256_after"] = sha(spliced)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
