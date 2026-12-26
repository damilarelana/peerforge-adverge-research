#!/usr/bin/env python3
"""Prove PART 322's blocks are the bytes that were executed."""
from __future__ import annotations

import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "design/spec/adverge_research_creation_plan_v9.10-spec.md"

SOURCES = {
    "hub.js": ("javascript", ROOT / "gui/frontend/hub.js"),
    "make_icons.py": ("python", ROOT / "scripts/make_icons.py"),
    "window_conf": ("json", ROOT / "native-gui/window/tauri.conf.json"),
    "test_spec_defects.py": ("python",
                             ROOT / "design/spec/audits/part322_refimpl/test_spec_defects.py"),
    "test_window_ready.py": ("python",
                             ROOT / "design/spec/audits/part320_refimpl/test_window_ready.py"),
}

SUITES = [
    ("test_spec_defects.py",
     [sys.executable, "design/spec/audits/part322_refimpl/test_spec_defects.py"]),
    ("test_hub.js", ["node", "design/spec/audits/part316_refimpl/test_hub.js"]),
]


def main() -> int:
    text = SPEC.read_text(encoding="utf-8")
    start = text.find("# PART 322 —")
    if start < 0:
        raise SystemExit("PART 322 heading not found")
    region = text[start:]

    problems, matched = [], 0
    for name, (language, path) in SOURCES.items():
        body = path.read_text(encoding="utf-8").rstrip("\n")
        block = "```%s\n%s\n```" % (language, body)
        count = region.count(block)
        if count == 1:
            matched += 1
        else:
            problems.append("%s: block appears %d times" % (name, count))

    suites = {}
    for name, command in SUITES:
        proc = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True)
        summary = None
        lines = proc.stdout.splitlines()
        for index in range(len(lines) - 1, -1, -1):
            if lines[index].strip() != "{":
                continue
            try:
                summary = json.loads("\n".join(lines[index:]))
            except ValueError:
                continue
            break
        suites[name] = {"exit": proc.returncode, "summary": summary,
                        "ok": proc.returncode == 0}
        if proc.returncode != 0:
            problems.append("%s exited %d" % (name, proc.returncode))

    report = {"blocks": len(SOURCES), "matched": matched, "suites": suites,
              "problems": problems}
    print(json.dumps(report, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
