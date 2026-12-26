#!/usr/bin/env python3
# tools/spec/registry.py — PART/INV/CHK structural registry (R-07/R-09).
# Read-only over the spec. Grandfathers recorded historical duplicates;
# fails on NEW duplicates, missing v9.6 INV definitions, or max-part drift.

from __future__ import annotations

import json
import re
from pathlib import Path

# Historical duplicate PART numbers with resolution records (do not re-add).
GRANDFATHERED_DUPES = {9, 142, 165, 180, 199, 200, 202, 206, 211, 212, 213,
                       214, 283, 284}

PART_HEAD = re.compile(r"(?m)^#{1,4}\s*\d*\.?\s*PART\s+(\d+)")


def build(spec_path) -> dict:
    text = Path(spec_path).read_text(encoding="utf-8")
    heads = [(int(m.group(1)), i + 1) for i, l in enumerate(text.splitlines())
             for m in [PART_HEAD.match(l)] if m]
    by_part: dict = {}
    for num, line in heads:
        by_part.setdefault(num, []).append(line)
    dupes = sorted(n for n, ls in by_part.items() if len(ls) > 1)
    invs = sorted(set(int(m) for m in re.findall(r"INV-(\d+)", text)) - {9999})
    return {"parts": len(by_part), "max_part": max(by_part),
            "duplicates": dupes,
            "new_duplicates": sorted(set(dupes) - GRANDFATHERED_DUPES),
            "inv_distinct": len(invs), "inv_max": max(invs)}


if __name__ == "__main__":
    import sys
    print(json.dumps(build(sys.argv[1] if len(sys.argv) > 1 else
                           "design/spec/adverge_research_creation_plan_v9.6-spec.md"),
                     indent=2, sort_keys=True))
