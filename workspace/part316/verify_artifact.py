#!/usr/bin/env python3
"""Artifact verification for PART 316.

Extracts every embedded module and test from the *written specification* and
compares it byte-for-byte with the file on disk, then re-runs the executable
suites from the extracted copies. A green report on a stale working copy means
nothing; the bytes a builder will materialise are the ones this checks.

    python3 workspace/part316/verify_artifact.py
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "design/spec/adverge_research_creation_plan_v9.9-spec.md"

# Signature (first non-empty line fragment) -> path on disk. Extraction is by
# signature, never by ordinal, so re-ordering the Part cannot silently pair a
# block with the wrong file.
SIGNATURES = [
    ("/* PeerForge Adverge — rail tiering", "gui/frontend/rail-tiers.js"),
    ("/* PeerForge Adverge — destination hub", "gui/frontend/hub.js"),
    ("/* PeerForge Adverge — density contract", "gui/frontend/density.css"),
    ("/* PeerForge Adverge — curated sources workspace", "gui/frontend/sources-workspace.js"),
    ("\"\"\"Tooltip gate for the PeerForge Adverge GUI", "scripts/gui/audit_tooltips.py"),
    ("\"\"\"Curated sources — the user's own reference material", "adverge/references/curated.py"),
    ("\"\"\"Link fetching for the curated-source shelf", "adverge/references/linkfetch.py"),
    ("\"\"\"Curated-source API", "gui/backend/references_routes.py"),
    ("\"\"\"`adverge refs", "adverge/references/cli.py"),
    ("/* T-316-01..08", "design/spec/audits/part316_refimpl/test_rail_tiers.js"),
    ("/* T-316-09..16", "design/spec/audits/part316_refimpl/test_hub.js"),
    ("/* T-316-28..30", "design/spec/audits/part316_refimpl/test_render_titles.js"),
    ("curated-source shelf and link fetch", "design/spec/audits/part316_refimpl/test_shelf.py"),
    ("PeerForge Adverge — five-destination shell", "gui/frontend/shell.js"),
    ("PeerForge Adverge — page bootstrap", "gui/frontend/boot.js"),
    ("<!DOCTYPE html>\n<!-- /peerforge-adverge-research/gui/frontend/index.html -->",
     "gui/frontend/index.html"),
    ("stdlib references API", "design/spec/audits/part316_refimpl/test_api.py"),
    ("the shell contract", "design/spec/audits/part316_refimpl/test_shell.py"),
]

FENCE = re.compile(r"```([a-z]*)\n(.*?)\n```", re.S)


def part_text(text: str) -> str:
    start = text.index("\n# PART 316 — ")
    return text[start:]


def main() -> int:
    text = SPEC.read_text(encoding="utf-8")
    part = part_text(text)
    blocks = FENCE.findall(part)
    problems: list[str] = []
    found: dict[str, str] = {}

    for language, body in blocks:
        head = body.lstrip()[:400]
        for signature, relative in SIGNATURES:
            if signature in head:
                found[relative] = body
                break

    for signature, relative in SIGNATURES:
        if relative not in found:
            problems.append("block not found in the specification: %s" % relative)
            continue
        on_disk = (ROOT / relative).read_text(encoding="utf-8").rstrip("\n")
        if found[relative].rstrip("\n") != on_disk:
            problems.append("spec block differs from disk: %s" % relative)

    # Re-run the executable suites from the extracted copies.
    with tempfile.TemporaryDirectory(prefix="part316-artifact-") as tmp:
        tmpdir = Path(tmp)
        for relative, body in found.items():
            target = tmpdir / Path(relative).name
            target.write_text(body + "\n", encoding="utf-8")
            if target.suffix == ".py":
                try:
                    ast.parse(body)
                except SyntaxError as exc:
                    problems.append("extracted python does not parse: %s (%s)" % (relative, exc))
            elif target.suffix == ".js":
                proc = subprocess.run(["node", "--check", str(target)], capture_output=True)
                if proc.returncode:
                    problems.append("extracted javascript does not parse: %s" % relative)

        # The two pure modules plus the shell model are copied in so the tests
        # run against the extracted bytes, not the checkout.
        for source in ("gui/frontend/nav.js", "adverge/references/__init__.py"):
            (tmpdir / Path(source).name).write_text(
                (ROOT / source).read_text(encoding="utf-8"), encoding="utf-8")

        for script in ("test_rail_tiers.js", "test_hub.js", "test_render_titles.js"):
            proc = subprocess.run(["node", str(tmpdir / script)], capture_output=True, cwd=tmpdir)
            if proc.returncode:
                problems.append("%s failed from the extracted copy: %s" %
                                (script, (proc.stderr or proc.stdout).decode()[:300]))

    report = {"blocks": len(blocks), "matched": len(found), "problems": problems}
    print(json.dumps(report, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
