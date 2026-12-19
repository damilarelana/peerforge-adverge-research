#!/usr/bin/env python3
"""Assemble PART 315 from the template and the tested source files.

The specification must contain the bytes that were executed, not a retyped copy
of them. This script substitutes each `<<<FILE:name>>>` placeholder with a
fenced block read from disk, then re-extracts every block from the assembled
markdown and asserts byte equality with the source file.

Usage:
    python3 workspace/part316/assemble.py            # dry run: verify only
    python3 workspace/part316/assemble.py --write    # write part316.md
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent

SOURCES = {
    # Single source of truth: the file a builder will materialise, not a copy in
    # the work directory. A stale copy is how a spec embeds code that no longer
    # exists (the FastAPI router that this tree never had).
    "hub.js": ("javascript", ROOT / "gui/frontend/hub.js"),
    "rail-tiers.js": ("javascript", ROOT / "gui/frontend/rail-tiers.js"),
    "density.css": ("css", ROOT / "gui/frontend/density.css"),
    "shell.js": ("javascript", ROOT / "gui/frontend/shell.js"),
    "boot.js": ("javascript", ROOT / "gui/frontend/boot.js"),
    "index.html": ("html", ROOT / "gui/frontend/index.html"),
    "sources-workspace.js": ("javascript", ROOT / "gui/frontend/sources-workspace.js"),
    "audit_tooltips.py": ("python", ROOT / "scripts/gui/audit_tooltips.py"),
    "curated.py": ("python", ROOT / "adverge/references/curated.py"),
    "linkfetch.py": ("python", ROOT / "adverge/references/linkfetch.py"),
    "references_routes.py": ("python", ROOT / "gui/backend/references_routes.py"),
    "refs_cli.py": ("python", ROOT / "adverge/references/cli.py"),
    "test_rail_tiers.js": ("javascript", ROOT / "design/spec/audits/part316_refimpl/test_rail_tiers.js"),
    "test_hub.js": ("javascript", ROOT / "design/spec/audits/part316_refimpl/test_hub.js"),
    "test_render_titles.js": ("javascript", ROOT / "design/spec/audits/part316_refimpl/test_render_titles.js"),
    "test_shelf.py": ("python", ROOT / "design/spec/audits/part316_refimpl/test_shelf.py"),
    "test_api.py": ("python", ROOT / "design/spec/audits/part316_refimpl/test_api.py"),
    "test_shell.py": ("python", ROOT / "design/spec/audits/part316_refimpl/test_shell.py"),
}

PLACEHOLDER = re.compile(r"<<<FILE:([A-Za-z0-9_.-]+)>>>")
BLOCK = re.compile(r"```([a-z]*)\n(.*?)\n```", re.S)


def assemble() -> tuple[str, list[str]]:
    template = (HERE / "template.md").read_text(encoding="utf-8")
    problems: list[str] = []
    used: list[str] = []

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in SOURCES:
            problems.append("unknown placeholder: %s" % name)
            return match.group(0)
        language, path = SOURCES[name]
        used.append(name)
        body = path.read_text(encoding="utf-8").rstrip("\n")
        if "```" in body:
            problems.append("%s contains a fence; it cannot be embedded verbatim" % name)
        return "```%s\n%s\n```" % (language, body)

    text = PLACEHOLDER.sub(replace, template)
    missing = [name for name in SOURCES if name not in used]
    if missing:
        problems.append("sources never embedded: %s" % ", ".join(missing))
    if text.count("\n```") % 2:
        problems.append("assembled fence count is odd")

    # Round-trip: every embedded block must be byte-identical to its file.
    for name, (language, path) in SOURCES.items():
        want = path.read_text(encoding="utf-8").rstrip("\n")
        body = "```%s\n%s\n```" % (language, want)
        if body not in text:
            problems.append("round-trip mismatch for %s" % name)

    # Headings in this Part must be version-neutral.
    in_fence = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence and re.match(r"^#{1,6}\s", line) and re.search(r"\bv\d+\.\d+", line):
            problems.append("heading carries a version label at line %d: %s" % (number, line[:80]))
    return text, problems


def compile_blocks(text: str) -> list[str]:
    """Extract fenced blocks and check the two languages that can be checked."""
    problems: list[str] = []
    for index, match in enumerate(BLOCK.finditer(text), 1):
        language, body = match.group(1), match.group(2)
        if language == "python":
            try:
                ast.parse(body)
            except SyntaxError as exc:
                problems.append("python block %d: %s" % (index, exc))
        elif language == "javascript":
            proc = subprocess.run(["node", "--check", "-"], input=body.encode(),
                                  capture_output=True)
            if proc.returncode:
                problems.append("javascript block %d: %s" %
                                (index, proc.stderr.decode()[:200]))
    return problems


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    text, problems = assemble()
    problems.extend(compile_blocks(text))
    report = {
        "bytes": len(text.encode()),
        "lines": text.count("\n") + 1,
        "fences": len(BLOCK.findall(text)),
        "problems": problems,
    }
    if args.write and not problems:
        target = HERE / "part316.md"
        target.write_text(text + "\n", encoding="utf-8")
        report["written"] = str(target)
    print(json.dumps(report, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
