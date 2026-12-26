#!/usr/bin/env python3
# tools/spec/exemptions.py — default-off inventory scanner (R-08).
# Reports every `enabled: false` / "disabled by default" occurrence with
# location and region (historical vs v9.6-new). New-region shipped defaults
# must be clean; historical entries need exemption records (owner decision).

from __future__ import annotations

import json
import re
from pathlib import Path


def scan(spec_path, new_at: int = 153048) -> dict:
    lines = Path(spec_path).read_text(encoding="utf-8").splitlines()
    off, disabled = [], []
    for i, line in enumerate(lines, 1):
        if re.search(r"enabled.{0,3}:\s*false", line):
            off.append((i, line.strip()[:110]))
        if re.search(r"disabled by default", line, re.I):
            disabled.append((i, line.strip()[:110]))
    new_off = [(i, l) for i, l in off if i >= new_at and "kill-switch" not in l.lower()
               and "can be disabled" not in l.lower()]
    return {"enabled_false_total": len(off), "disabled_by_default_total": len(disabled),
            "new_region_off": new_off,
            "historical_off": len(off) - len(new_off)}


if __name__ == "__main__":
    import sys
    print(json.dumps(scan(sys.argv[1] if len(sys.argv) > 1 else
                          "design/spec/adverge_research_creation_plan_v9.6-spec.md"),
                     indent=2))
