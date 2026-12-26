#!/usr/bin/env python3
"""Splice PART 319 into the specification, reversibly.

    python3 workspace/part319/splice.py --dry-run
    python3 workspace/part319/splice.py --apply
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "design/spec/adverge_research_creation_plan_v9.10-spec.md"
PART = ROOT / "workspace/part319/part319.md"
BASE_SHA = "5f6e142862eea5c1804c6184e34270af74dd0c1f554f5a9f9a9ca5eba332ce37"

BANNER = [
    (
        "# PEERFORGE ADVERGE v9.10 — CURRENT-STATE BUILD SPECIFICATION (PART 318 TERMINAL)",
        "# PEERFORGE ADVERGE v9.10 — CURRENT-STATE BUILD SPECIFICATION (PART 319 TERMINAL)",
    ),
    (
        "> **Precedence:** PART 318 > PART 317 > PART 316 > PART 315 > PART 314 > PART 313 > PART 312 > PART 311 > … on touched surfaces only.",
        "> **Precedence:** PART 319 > PART 318 > PART 317 > PART 316 > PART 315 > PART 314 > PART 313 > PART 312 > PART 311 > … on touched surfaces only.",
    ),
    (
        "> **Identifier allocation:** PART 318; INV-5520..5535 (16); CHK-770..789 (20). PART 317 remains the terminal statement of the activation model; this Part materialises the callers it lacked and allocates from the cursor PART 317 measured.",
        "> **Identifier allocation:** PART 319; INV-5536..5552 (17); CHK-790..811 (22). PART 318 remains the materialisation of the runner and CLI; this Part closes its four residual items and allocates from the cursor PART 318 measured.",
    ),
    (
        "> **Next free after this revision:** PART 319; INV-5536; CHK-790.",
        "> **Next free after this revision:** PART 320; INV-5553; CHK-812.",
    ),
    (
        "> **Nature:** materialisation, not redesign. PART 317 defined the activation model and stated four items open; PART 318 closes them by supplying the missing callers: a validated `agents.yaml` registry, a round engine that calls the loss hook once per round for every mode, five mode modules that delegate to it, a sixteen-action `peerforge agent` CLI over the existing routes, and a dependency-free native parity core whose navigation contract is generated from `nav.js` and validated by `cargo test`. One additive keyword reaches the process guard (`stdin_text`); no predicate, threshold, weight, destination or panel changes.",
        "> **Nature:** closure of the four items PART 318 §318.13 left open. PART 319 adds a panel-module registry the shell calls on select and mounts the two agent panels through it (14 → 16 containers, rail partition unchanged), gives a harness with no documented invocation a `command_env` + `h_no_command` declared-but-unavailable state instead of a guessed binary, replaces the prompt-quality caveat with a ten-criterion deterministic rubric plus an optional live probe, and builds the native path: a tested stdlib Tk window driven by the shared contract, and a separate Tauri window crate that is source-complete and needs only two system packages to compile. No predicate, threshold, weight, destination or rail id changes.",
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

    tail = ("# END-SPEC ADDENDUM — PART 318\n\n"
            "> **Next free after PART 318:** PART 319; INV-5536; CHK-790.")
    if not base.rstrip("\n").endswith(tail):
        print(json.dumps({"error": "base does not end with the PART 318 addendum",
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
