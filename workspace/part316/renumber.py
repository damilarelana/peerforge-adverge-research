#!/usr/bin/env python3
"""Renumber the drafted Part from 315 to 316 and from the reserved identifier
ranges to the ranges that are actually free.

Why: PART 315 and INV-5401..5447 / CHK-647..680 are already occupied by the
normative draft blocks embedded in PART 314's absorbed plan rows
(§314.30.48–§314.30.71). Those blocks are a different feature set. Rather than
overwrite them, this Part moves up one number and takes the identifiers that
follow the true maximum.

    INV  5401..5432 -> 5448..5479   (offset +47)
    CHK   647..679  ->  681..713    (offset +34)
    T-3 15-nn       ->  T-316-nn
    PART 315, §315.x -> PART 316, §316.x
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent

DRY = __import__("sys").argv[1:] != ["--apply"]

INV_OFFSET = 47
CHK_OFFSET = 34

TARGETS = [
    HERE / "template.md",
    HERE / "build/test_rail_tiers.js",
    HERE / "build/test_hub.js",
    HERE / "build/test_render_titles.js",
    HERE / "build/hub.js",
    HERE / "build/rail-tiers.js",
    HERE / "build/sources-workspace.js",
    ROOT / "design/spec/audits/part316_refimpl/test_shelf.py",
]


def renumber(text: str) -> tuple[str, dict[str, int]]:
    counts: dict[str, int] = {}

    def bump_inv(match: re.Match[str]) -> str:
        value = int(match.group(1))
        counts["inv"] = counts.get("inv", 0) + 1
        return "INV-%d" % (value + INV_OFFSET)

    def bump_chk(match: re.Match[str]) -> str:
        value = int(match.group(1))
        counts["chk"] = counts.get("chk", 0) + 1
        return "CHK-%d" % (value + CHK_OFFSET)

    # Ranges first so `INV-5401..INV-5432` becomes `INV-5448..INV-5479`.
    text = re.sub(r"INV-(\d{4})", bump_inv, text)
    text = re.sub(r"CHK-(\d{3})", bump_chk, text)
    text = re.sub(r"T-315-", "T-316-", text, count=0)
    counts["t"] = text.count("T-316-")
    text = text.replace("§315.", "§316.")
    text = re.sub(r"^## 315\.", "## 316.", text, flags=re.M)
    text = text.replace("PART 315", "PART 316")
    text = text.replace("part315_refimpl", "part316_refimpl")
    text = text.replace("PART 316 §316.1 belongs", "PART 316 §316.1 belongs")
    counts["part"] = text.count("PART 316")
    return text, counts


def main() -> int:
    report = {}
    for path in TARGETS:
        if not path.exists():
            report[str(path)] = "missing"
            continue
        original = path.read_text(encoding="utf-8")
        updated, counts = renumber(original)
        report[str(path.relative_to(ROOT))] = counts
        if not DRY:
            path.write_text(updated, encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
