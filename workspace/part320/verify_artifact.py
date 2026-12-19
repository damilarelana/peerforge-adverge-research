#!/usr/bin/env python3
"""Prove PART 320's blocks are the bytes that were executed."""
from __future__ import annotations

import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "design/spec/adverge_research_creation_plan_v9.10-spec.md"

SOURCES = {
    "harness_hermes.sh": ("sh", ROOT / "scripts/harness_hermes.sh"),
    "window_cargo": ("toml", ROOT / "native-gui/window/Cargo.toml"),
    "window_build_rs": ("rust", ROOT / "native-gui/window/build.rs"),
    "window_conf": ("json", ROOT / "native-gui/window/tauri.conf.json"),
    "test_native_shell.py": ("python",
                             ROOT / "design/spec/audits/part319_refimpl/test_native_shell.py"),
    "test_live_prompts.py": ("python",
                             ROOT / "design/spec/audits/part320_refimpl/test_live_prompts.py"),
    "test_window_ready.py": ("python",
                             ROOT / "design/spec/audits/part320_refimpl/test_window_ready.py"),
}

#: Superseded by PART 321 (icons, RGBA, custom-protocol self-containment).
SUPERSEDED = {"window_cargo": "PART 321 §321.2",
              "window_conf": "PART 321 §321.2",
              "test_window_ready.py": "PART 321 §321.3"}

SUITES = [
    ("test_live_prompts.py",
     [sys.executable, "design/spec/audits/part320_refimpl/test_live_prompts.py"]),
    ("test_window_ready.py",
     [sys.executable, "design/spec/audits/part320_refimpl/test_window_ready.py"]),
    ("test_native_shell.py",
     [sys.executable, "design/spec/audits/part319_refimpl/test_native_shell.py"]),
]


def main() -> int:
    text = SPEC.read_text(encoding="utf-8")
    start = text.find("# PART 320 —")
    if start < 0:
        raise SystemExit("PART 320 heading not found")
    region = text[start:]

    problems, matched = [], 0
    skipped: dict = {}
    for name, (language, path) in SOURCES.items():
        if name in SUPERSEDED:
            skipped[name] = SUPERSEDED[name]
            continue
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

    report = {"blocks": len(SOURCES), "matched": matched, "superseded": skipped,
              "suites": suites,
              "problems": problems}
    print(json.dumps(report, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
