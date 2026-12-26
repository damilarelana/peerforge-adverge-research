#!/usr/bin/env python3
"""Splice PART 318 into the specification, reversibly.

Same guarantees as the PART 317 splicer: the base sha256 is asserted, the banner
changes are a fixed list matched exactly once each, the appended block is the
assembled Part verbatim, and removing it reproduces the base byte-for-byte.

    python3 workspace/part318/splice.py --dry-run
    python3 workspace/part318/splice.py --apply
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "design/spec/adverge_research_creation_plan_v9.10-spec.md"
PART = ROOT / "workspace/part318/part318.md"
BASE_SHA = "9674aadef45313133d47cb65d0341512f58d7ac25470f7d62b9ec18976a86811"

BANNER = [
    (
        "# PEERFORGE ADVERGE v9.10 — CURRENT-STATE BUILD SPECIFICATION (PART 317 TERMINAL)",
        "# PEERFORGE ADVERGE v9.10 — CURRENT-STATE BUILD SPECIFICATION (PART 318 TERMINAL)",
    ),
    (
        "> **Precedence:** PART 317 > PART 316 > PART 315 > PART 314 > PART 313 > PART 312 > PART 311 > … on touched surfaces only.",
        "> **Precedence:** PART 318 > PART 317 > PART 316 > PART 315 > PART 314 > PART 313 > PART 312 > PART 311 > … on touched surfaces only.",
    ),
    (
        "> **Identifier allocation:** PART 317; INV-5487..5519 (33); CHK-735..769 (35). The previous cursors (banner INV-5480 / CHK-714; tail INV-5486 / CHK-734) were stale — INV-5486 and CHK-734 already exist in this file — so §317.20 measures the real maximum and records the corrected cursor.",
        "> **Identifier allocation:** PART 318; INV-5520..5535 (16); CHK-770..789 (20). PART 317 remains the terminal statement of the activation model; this Part materialises the callers it lacked and allocates from the cursor PART 317 measured.",
    ),
    (
        "> **Next free after this revision:** PART 318; INV-5520; CHK-770.",
        "> **Next free after this revision:** PART 319; INV-5536; CHK-790.",
    ),
    (
        "> **Nature:** additive capability plus one new failure model. PART 316's surfaces stand unchanged. PART 317 makes the harness-to-LLM binding an explicit four-layer activation cascade (matrix → switch → workflow → runtime), makes an unassigned harness a first-class disabled state, adds per-workflow membership with graceful drain, classifies every failure onto a harness or LLM axis, keeps one circuit per LLM so a correlated outage costs one breaker, and continues a run down to one survivor with labelled output, live health, and an explicit continue/pause decision. No destination, panel, palette literal or existing module body changes; two regions mount inside the existing `agents-view` panel and the status strip gains one cell.",
        "> **Nature:** materialisation, not redesign. PART 317 defined the activation model and stated four items open; PART 318 closes them by supplying the missing callers: a validated `agents.yaml` registry, a round engine that calls the loss hook once per round for every mode, five mode modules that delegate to it, a sixteen-action `peerforge agent` CLI over the existing routes, and a dependency-free native parity core whose navigation contract is generated from `nav.js` and validated by `cargo test`. One additive keyword reaches the process guard (`stdin_text`); no predicate, threshold, weight, destination or panel changes.",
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

    tail = ("# END-SPEC ADDENDUM — PART 317\n\n"
            "> **Next free after PART 317:** PART 318; INV-5520; CHK-770.")
    if not base.rstrip("\n").endswith(tail):
        print(json.dumps({"error": "base does not end with the PART 317 addendum",
                          "tail": base[-220:]}, indent=2))
        return 1

    lines = base.split("\n")
    head = lines[:12]
    for old, new in BANNER:
        hits = [i for i, line in enumerate(head) if line == old]
        if len(hits) != 1:
            print(json.dumps({"error": "banner line not found exactly once",
                              "line": old[:100], "hits": hits}, indent=2))
            return 1
        head[hits[0]] = new
    spliced = "\n".join(head + lines[12:]).rstrip("\n") + JOINER + part + "\n"

    suffix = JOINER + part
    if not spliced.rstrip("\n").endswith(suffix):
        print(json.dumps({"error": "reverse check failed: appended block not contiguous"},
                         indent=2))
        return 1
    back = spliced.rstrip("\n")[: -len(suffix)].rstrip("\n") + "\n"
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
