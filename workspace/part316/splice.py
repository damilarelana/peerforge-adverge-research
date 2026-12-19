#!/usr/bin/env python3
"""Splice PART 315 into the specification, reversibly.

Rules enforced here, each as an assertion rather than a comment:

  1. The base is the exact file whose sha256 was recorded before any edit.
  2. The only banner lines changed are the five named below; every other line
     before the appended block is byte-identical.
  3. The appended block is the assembled Part, verbatim, preceded by one rule.
  4. Reverse verification: removing the appended block and reverting the five
     lines reproduces the base byte-for-byte. That is the proof of "no feature
     breakage" — nothing else in 200,000 lines moved.

    python3 workspace/part316/splice.py --dry-run
    python3 workspace/part316/splice.py --apply
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "design/spec/adverge_research_creation_plan_v9.9-spec.md"
SPEC_REL = "design/spec/adverge_research_creation_plan_v9.9-spec.md"
BASE_BACKUP = ROOT / "workspace/part316/spec.pre315.md"


BASE_REF_FILE = ROOT / "workspace/part316/BASE"


def read_base() -> str:
    """The pre-Part base: local backup, then the recorded base commit, then HEAD.

    The 9.4 MB backup is deliberately untracked — it duplicates a tracked file —
    so a clone reads the base from the commit recorded in `BASE` (the revision
    the Part was appended to). `main()` verifies the sha256 unconditionally, so a
    wrong reference fails loudly instead of appending the Part a second time.
    """
    if BASE_BACKUP.exists():
        return BASE_BACKUP.read_text(encoding="utf-8")
    refs = []
    if BASE_REF_FILE.exists():
        refs.append(BASE_REF_FILE.read_text(encoding="utf-8").strip())
    refs.append("HEAD")
    for ref in refs:
        if not ref:
            continue
        proc = subprocess.run(["git", "show", "%s:%s" % (ref, SPEC_REL)],
                              cwd=ROOT, capture_output=True, text=True)
        if proc.returncode == 0:
            return proc.stdout
    raise SystemExit("cannot read the base from git; pass a ref in workspace/part316/BASE")
PART = ROOT / "workspace/part316/part316.md"
BASE_SHA = "cd3c3c3e301e049f12a71ed22176233fc79615e9c1a18ecf41cfc2ec420230d0"

BANNER = [
    (
        "# PEERFORGE ADVERGE v9.9.4 — CURRENT-STATE BUILD SPECIFICATION (PART 314 TERMINAL)",
        "# PEERFORGE ADVERGE v9.9.5 — CURRENT-STATE BUILD SPECIFICATION (PART 316 TERMINAL)",
    ),
    (
        "> **Precedence:** PART 314 > PART 313 > PART 312 > PART 311 > … on touched surfaces only.",
        "> **Precedence:** PART 316 > PART 315 > PART 314 > PART 313 > PART 312 > PART 311 > … on touched surfaces only.",
    ),
    (
        "> **Identifier allocation:** PART 314; no new invariant; no new check.",
        "> **Identifier allocation:** PART 316; INV-5448..5479 (32); CHK-681..713 (33). The ranges the previous banner called free (PART 315, INV-5401, CHK-647) are already defined in this file; §316.0.5 records the measurement.",
    ),
    (
        "> **Next free after this revision:** PART 315; INV-5401; CHK-647.",
        "> **Next free after this revision:** PART 317; INV-5480; CHK-714.",
    ),
    (
        "> **Nature:** evidence and disposition only. No archive byte is edited; no feature is added or removed; no module body is replaced. PART 314 converts the 430 non-parsing Python fences into four named dispositions and resolves the fifteen former `review` plan rows.",
        "> **Nature:** additive arrangement and one missing capability. PART 314's fence ledger stands unchanged. PART 316 fixes the arrangement of the surfaces that already exist (destination hubs, rail tiers, a density ramp, a tooltip gate), adds the curated-source shelf with its API, CLI, workspace and tests, and adds one panel (`sources`) with a two-line delta to `gui/frontend/nav.js`. No panel is deleted, no destination is added, no colour token changes.",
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

    base = read_base()
    part = PART.read_text(encoding="utf-8").rstrip("\n")
    report: dict[str, object] = {}

    report["base_sha256"] = sha(base)
    # Unconditional: a base that is not the recorded one would be patched twice.
    if sha(base) != BASE_SHA:
        print(json.dumps({
            "error": "base sha256 is not the recorded pre-Part base; refusing to append",
            "expected": BASE_SHA, "found": sha(base),
            "hint": "put the pre-PART-316 commit id in workspace/part316/BASE",
        }, indent=2))
        return 1

    # 1. The base must end with the PART 314 addendum.
    tail = "# END-SPEC ADDENDUM — PART 314\n\n> **Next free after PART 314:** PART 315; INV-5401; CHK-647."
    if not base.rstrip("\n").endswith(tail):
        print(json.dumps({"error": "base does not end with the PART 314 addendum",
                          "tail": base[-200:]}, indent=2))
        return 1

    # 2. Banner: each replacement must occur exactly once, in the first 12 lines.
    head, body = base.split("\n", 12)[0:12], base.split("\n", 12)[12]
    head_text = "\n".join(head)
    for old, new in BANNER:
        if head_text.count(old) != 1:
            print(json.dumps({"error": "banner anchor not unique", "anchor": old[:60],
                              "count": head_text.count(old)}, indent=2))
            return 1
        head_text = head_text.replace(old, new)

    patched = head_text + "\n" + body.rstrip("\n") + JOINER + part + "\n"
    report.update({
        "lines_before": base.count("\n") + 1,
        "lines_after": patched.count("\n") + 1,
        "added_lines": (patched.count("\n") + 1) - (base.count("\n") + 1),
        "bytes_before": len(base.encode()),
        "bytes_after": len(patched.encode()),
        "fences_before": base.count("\n```"),
        "fences_after": patched.count("\n```"),
    })

    # 3. Reverse verification: undo the splice and expect the base back.
    reversed_text = patched
    for old, new in BANNER:
        reversed_text = reversed_text.replace(new, old)
    marker = JOINER + part + "\n"
    if not reversed_text.endswith(marker):
        print(json.dumps({"error": "appended block not at EOF"}, indent=2))
        return 1
    reversed_text = reversed_text[: -len(marker)] + "\n"
    report["reverse_identical"] = reversed_text == base
    report["new_fence_parity_even"] = (report["fences_after"] - report["fences_before"]) % 2 == 0

    if not report["reverse_identical"]:
        print(json.dumps(report, indent=2))
        print("reverse verification failed", file=sys.stderr)
        return 1

    if args.apply:
        if not BASE_BACKUP.exists():
            BASE_BACKUP.write_text(base, encoding="utf-8")
        SPEC.write_text(patched, encoding="utf-8")
        report["written"] = str(SPEC)
        report["sha256_after"] = sha(patched)

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
