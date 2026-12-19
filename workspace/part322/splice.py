#!/usr/bin/env python3
"""Splice PART 320 into the specification, reversibly.

    python3 workspace/part320/splice.py --dry-run
    python3 workspace/part320/splice.py --apply
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "design/spec/adverge_research_creation_plan_v9.10-spec.md"
PART = ROOT / "workspace/part322/part322.md"
BASE_SHA = "9b76efdb9f9f92740aceac1240f33032aa72c177d3a9f9983fdf0936e390bb21"

BANNER = [
    (
        '# PEERFORGE ADVERGE v9.10 — CURRENT-STATE BUILD SPECIFICATION (PART 321 TERMINAL)',
        "# PEERFORGE ADVERGE v9.10 — CURRENT-STATE BUILD SPECIFICATION (PART 322 TERMINAL)",
    ),
    (
        '> **Precedence:** PART 321 > PART 320 > PART 319 > PART 318 > PART 317 > PART 316 > PART 315 > PART 314 > PART 313 > PART 312 > PART 311 > … on touched surfaces only.',
        "> **Precedence:** PART 322 > PART 321 > PART 320 > PART 319 > PART 318 > PART 317 > PART 316 > PART 315 > PART 314 > PART 313 > PART 312 > PART 311 > … on touched surfaces only.",
    ),
    (
        '> **Identifier allocation:** PART 321; INV-5563..5568 (6); CHK-824..831 (8). PART 320 remains the live measurement and the build-readiness record; this Part fixes the three defects that compiling exposed and allocates from the cursor PART 320 measured.',
        "> **Identifier allocation:** PART 322; INV-5569..5580 (12); CHK-832..844 (13). PART 321 remains the record of the first build; this Part closes the audit findings that survived measurement and publishes the register of those that did not.",
    ),
    (
        '> **Next free after this revision:** PART 322; INV-5569; CHK-832.',
        "> **Next free after this revision:** PART 323; INV-5581; CHK-845.",
    ),
    (
        '> **Nature:** correctness found by building. PART 321 records three defects that only a real compile exposed — icons named but absent (a macro panic), icons generated as RGB where RGBA is required (a second macro panic), and `custom-protocol` missing so a release binary silently depended on a development server (no error at all, a white window). It fixes all three, adds the stdlib icon generator, makes the self-contained build the default, and asserts the fixes. No predicate, threshold, weight, prompt text or UI surface changes.',
        "> **Nature:** audit closure, measured. PART 322 re-measured every reported defect before touching it: nine were real (reading instruction, hub pointer, two mode registries, random forecasts, an unbound name in readiness, an assumed `completed` status in two places, a non-parsing plugin sketch, a null CSP, placeholder wording) and three were not (the pipe-space count, the stacked-panel claim, the missing navigation). It fixes the nine, registers the 79 colliding invariant IDs instead of renumbering history, and states the two census rules it will keep. No predicate, threshold, weight or destination changes.",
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
        print(json.dumps({"error": "base sha256 is not the recorded pre-Part base",
                          "expected": BASE_SHA, "found": sha(base)}, indent=2))
        return 1

    tail = ("# END-SPEC ADDENDUM — PART 321\n\n"
            "> **Next free after PART 321:** PART 322; INV-5569; CHK-832.")
    if not base.rstrip("\n").endswith(tail):
        print(json.dumps({"error": "base does not end with the PART 321 addendum",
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
        print(json.dumps({"error": "reverse check failed"}, indent=2))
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
