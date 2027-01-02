#!/usr/bin/env python3
"""Assemble PART 318 from the template and the tested source files.

Same contract as the PART 317 assembler: the specification must contain the bytes
that were executed. Every `<<<FILE:name>>>` placeholder is replaced with a fenced
block read from the file's real location, then re-extracted and compared.

Usage:
    python3 workspace/part318/assemble.py            # dry run: verify only
    python3 workspace/part318/assemble.py --write    # write part318.md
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
    "registry.py": ("python", ROOT / "adverge/agents/registry.py"),
    "cells.py": ("python", ROOT / "adverge/matrix/cells.py"),
    "process_guard.py": ("python", ROOT / "adverge/subsystems/process_guard.py"),
    "prompts.py": ("python", ROOT / "adverge/runner/prompts.py"),
    "engine.py": ("python", ROOT / "adverge/runner/engine.py"),
    "modes_init.py": ("python", ROOT / "adverge/modes/__init__.py"),
    "swarm_convergence.py": ("python", ROOT / "adverge/modes/swarm_convergence.py"),
    "swarm_solo.py": ("python", ROOT / "adverge/modes/swarm_solo.py"),
    "swarm_relay.py": ("python", ROOT / "adverge/modes/swarm_relay.py"),
    "swarm_sidekick.py": ("python", ROOT / "adverge/modes/swarm_sidekick.py"),
    "swarm_verifier.py": ("python", ROOT / "adverge/modes/swarm_verifier.py"),
    "agent_cli.py": ("python", ROOT / "peerforge/agent_cli.py"),
    "export_nav_contract.py": ("python", ROOT / "scripts/gui/export_nav_contract.py"),
    "nav_contract.tsv": ("text", ROOT / "native-gui/nav_contract.tsv"),
    "cargo_toml": ("toml", ROOT / "native-gui/src-tauri/Cargo.toml"),
    "lib.rs": ("rust", ROOT / "native-gui/src-tauri/src/lib.rs"),
    "main.rs": ("rust", ROOT / "native-gui/src-tauri/src/main.rs"),
    "agents_example": ("yaml", ROOT / "adverge/agents.yaml.example"),
    "test_engine.py": ("python", ROOT / "design/specs/audits/part318_refimpl/test_engine.py"),
    "test_cli.py": ("python", ROOT / "design/specs/audits/part318_refimpl/test_cli.py"),
    "test_native.py": ("python", ROOT / "design/specs/audits/part318_refimpl/test_native.py"),
}

PLACEHOLDER = re.compile(r"<<<FILE:([A-Za-z0-9_.-]+)>>>")
BLOCK = re.compile(r"```([a-z]*)\n(.*?)\n```", re.S)


def assemble() -> tuple[str, list[str]]:
    chunks = sorted(HERE.glob("template_*.md"))
    template = "\n".join(path.read_text(encoding="utf-8").rstrip("\n") for path in chunks)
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

    for name, (language, path) in SOURCES.items():
        want = path.read_text(encoding="utf-8").rstrip("\n")
        body = "```%s\n%s\n```" % (language, want)
        if body not in text:
            problems.append("round-trip mismatch for %s" % name)

    in_fence = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence and re.match(r"^#{1,6}\s", line) and re.search(r"\bv\d+\.\d+", line):
            problems.append("heading carries a version label at line %d: %s"
                            % (number, line[:80]))
    return text, problems


def compile_blocks(text: str) -> list[str]:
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
        target = HERE / "part318.md"
        target.write_text(text + "\n", encoding="utf-8")
        report["written"] = str(target)
    print(json.dumps(report, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
