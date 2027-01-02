#!/usr/bin/env python3
"""Prove the written specification contains the bytes that were executed.

For every embedded file this checks three things:

  1. the fenced block appears in the PART 317 region exactly once,
  2. it is byte-identical to the file on disk,
  3. the five suites that exercise those bytes pass.

A spec that embeds a retyped copy of a module is a spec whose code has never run.
This script is the only claim to the contrary that the repository accepts.

    python3 workspace/part317/verify_artifact.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "design/spec/adverge_research_creation_plan_v9.10-spec.md"
HERE = Path(__file__).resolve().parent

SOURCES = {
    "failure_codes.py": ("python", ROOT / "adverge/health/failure_codes.py"),
    "route_circuit.py": ("python", ROOT / "adverge/health/route_circuit.py"),
    "circuit_registry.py": ("python", ROOT / "adverge/health/circuit_registry.py"),
    "composite.py": ("python", ROOT / "adverge/health/composite.py"),
    "cells.py": ("python", ROOT / "adverge/matrix/cells.py"),
    "store.py": ("python", ROOT / "adverge/membership/store.py"),
    "policy.py": ("python", ROOT / "adverge/membership/policy.py"),
    "hook.py": ("python", ROOT / "adverge/membership/hook.py"),
    "membership_routes.py": ("python", ROOT / "gui/backend/membership_routes.py"),
    "agents-region.js": ("javascript", ROOT / "gui/frontend/agents-region.js"),
    "matrix-editor.js": ("javascript", ROOT / "gui/frontend/matrix-editor.js"),
    "test_matrix.py": ("python", ROOT / "design/spec/audits/part317_refimpl/test_matrix.py"),
    "test_health.py": ("python", ROOT / "design/spec/audits/part317_refimpl/test_health.py"),
    "test_membership.py": ("python",
                           ROOT / "design/spec/audits/part317_refimpl/test_membership.py"),
    "test_routes.py": ("python", ROOT / "design/spec/audits/part317_refimpl/test_routes.py"),
    "test_agents_region.js": ("javascript",
                              ROOT / "design/spec/audits/part317_refimpl/test_agents_region.js"),
}

#: Files this Part embedded that a later Part supersedes. Their authoritative copy
#: lives in that Part (precedence: highest number wins), so this checker reports
#: them as superseded rather than as drift. The superseding Part's own verifier
#: still compares them with the file on disk.
SUPERSEDED = {
    "cells.py": "PART 318 §318.3.1",
    "failure_codes.py": "PART 319 §319.6",
    "membership_routes.py": "PART 319 §319.4",
    "agents-region.js": "PART 319 §319.4",
    "matrix-editor.js": "PART 319 §319.4",
}

SUITES = [
    ("test_matrix.py", [sys.executable, "design/spec/audits/part317_refimpl/test_matrix.py"]),
    ("test_health.py", [sys.executable, "design/spec/audits/part317_refimpl/test_health.py"]),
    ("test_membership.py",
     [sys.executable, "design/spec/audits/part317_refimpl/test_membership.py"]),
    ("test_routes.py", [sys.executable, "design/spec/audits/part317_refimpl/test_routes.py"]),
    ("test_agents_region.js",
     ["node", "design/spec/audits/part317_refimpl/test_agents_region.js"]),
]


def region(text: str) -> str:
    start = text.find("# PART 317 —")
    if start < 0:
        raise SystemExit("PART 317 heading not found in the specification")
    return text[start:]


def main() -> int:
    text = region(SPEC.read_text(encoding="utf-8"))
    problems: list[str] = []
    matched = 0
    skipped: dict = {}
    for name, (language, path) in SOURCES.items():
        if name in SUPERSEDED:
            skipped[name] = SUPERSEDED[name]
            continue
        body = path.read_text(encoding="utf-8").rstrip("\n")
        block = "```%s\n%s\n```" % (language, body)
        count = text.count(block)
        if count == 1:
            matched += 1
        elif count == 0:
            problems.append("%s: block absent or not byte-identical" % name)
        else:
            problems.append("%s: block appears %d times" % (name, count))

    suites: dict[str, object] = {}
    for name, command in SUITES:
        proc = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True)
        summary: object = None
        for line in reversed(proc.stdout.splitlines()):
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                summary = json.loads(line)
            except ValueError:
                continue
            break
        if summary is None:
            for candidate in re.finditer(r"\{[^{}]*\}", proc.stdout, re.S):
                try:
                    parsed = json.loads(candidate.group(0))
                except ValueError:
                    continue
                if "failed" in parsed:
                    summary = parsed
        suites[name] = {"exit": proc.returncode,
                        "summary": summary,
                        "ok": proc.returncode == 0}
        if proc.returncode != 0:
            problems.append("%s exited %d" % (name, proc.returncode))

    report = {"blocks": len(SOURCES), "matched": matched,
              "superseded": skipped, "suites": suites,
              "problems": problems}
    print(json.dumps(report, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
