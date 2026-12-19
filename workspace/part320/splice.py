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
PART = ROOT / "workspace/part320/part320.md"
BASE_SHA = "9ca259110d328e3a72a1032780f5bad6452479c921fe27215b50ab55fb9dfe1e"

BANNER = [
    (
        "# PEERFORGE ADVERGE v9.10 — CURRENT-STATE BUILD SPECIFICATION (PART 319 TERMINAL)",
        "# PEERFORGE ADVERGE v9.10 — CURRENT-STATE BUILD SPECIFICATION (PART 320 TERMINAL)",
    ),
    (
        "> **Precedence:** PART 319 > PART 318 > PART 317 > PART 316 > PART 315 > PART 314 > PART 313 > PART 312 > PART 311 > … on touched surfaces only.",
        "> **Precedence:** PART 320 > PART 319 > PART 318 > PART 317 > PART 316 > PART 315 > PART 314 > PART 313 > PART 312 > PART 311 > … on touched surfaces only.",
    ),
    (
        "> **Identifier allocation:** PART 319; INV-5536..5552 (17); CHK-790..811 (22). PART 318 remains the materialisation of the runner and CLI; this Part closes its four residual items and allocates from the cursor PART 318 measured.",
        "> **Identifier allocation:** PART 320; INV-5553..5562 (10); CHK-812..823 (12). PART 319 remains the closure of the four residual items; this Part records the live prompt measurement and the window crate's build readiness, and allocates from the cursor PART 319 measured.",
    ),
    (
        "> **Next free after this revision:** PART 320; INV-5553; CHK-812.",
        "> **Next free after this revision:** PART 321; INV-5563; CHK-824.",
    ),
    (
        "> **Nature:** closure of the four items PART 318 §318.13 left open. PART 319 adds a panel-module registry the shell calls on select and mounts the two agent panels through it (14 → 16 containers, rail partition unchanged), gives a harness with no documented invocation a `command_env` + `h_no_command` declared-but-unavailable state instead of a guessed binary, replaces the prompt-quality caveat with a ten-criterion deterministic rubric plus an optional live probe, and builds the native path: a tested stdlib Tk window driven by the shared contract, and a separate Tauri window crate that is source-complete and needs only two system packages to compile. No predicate, threshold, weight, destination or rail id changes.",
        "> **Nature:** measurement, not new capability. PART 320 records the live prompt run (three tasks × three phases through a real harness adapter: nine well-formed outputs, objection counts 2/3/2), corrects the Tauri window crate from a v1-shaped configuration to the v2 shape the dependency actually parses, adds `build.rs` + `tauri-build`, commits the 407-crate lockfile so resolution is provable offline, and quotes the single `pkg-config` failure that remains (`gdk-3.0.pc`). No predicate, threshold, weight, prompt text or UI surface changes.",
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

    tail = ("# END-SPEC ADDENDUM — PART 319\n\n"
            "> **Next free after PART 319:** PART 320; INV-5553; CHK-812.")
    if not base.rstrip("\n").endswith(tail):
        print(json.dumps({"error": "base does not end with the PART 319 addendum",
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
