#!/usr/bin/env python3
"""Assemble PART 319 from the template and the tested source files.

    python3 workspace/part319/assemble.py            # dry run
    python3 workspace/part319/assemble.py --write    # write part319.md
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
    "panel-modules.js": ("javascript", ROOT / "gui/frontend/panel-modules.js"),
    "agents-panels.js": ("javascript", ROOT / "gui/frontend/agents-panels.js"),
    "agents-region.js": ("javascript", ROOT / "gui/frontend/agents-region.js"),
    "matrix-editor.js": ("javascript", ROOT / "gui/frontend/matrix-editor.js"),
    "membership_routes.py": ("python", ROOT / "gui/backend/membership_routes.py"),
    "registry.py": ("python", ROOT / "adverge/agents/registry.py"),
    "failure_codes.py": ("python", ROOT / "adverge/health/failure_codes.py"),
    "prompts.py": ("python", ROOT / "adverge/runner/prompts.py"),
    "engine.py": ("python", ROOT / "adverge/runner/engine.py"),
    "prompt_quality.py": ("python", ROOT / "adverge/runner/prompt_quality.py"),
    "eval_prompts.py": ("python", ROOT / "scripts/eval_prompts.py"),
    "native_shell.py": ("python", ROOT / "native-gui/native_shell.py"),
    "window_cargo": ("toml", ROOT / "native-gui/window/Cargo.toml"),
    "window_main": ("rust", ROOT / "native-gui/window/src/main.rs"),
    "window_conf": ("json", ROOT / "native-gui/window/tauri.conf.json"),
    "native_deps": ("sh", ROOT / "scripts/native_deps.sh"),
    "agents_example": ("yaml", ROOT / "adverge/agents.yaml.example"),
    "test_panel_modules.js": ("javascript",
                              ROOT / "design/spec/audits/part319_refimpl/test_panel_modules.js"),
    "test_registry.py": ("python",
                         ROOT / "design/spec/audits/part319_refimpl/test_registry.py"),
    "test_prompt_quality.py": ("python",
                               ROOT / "design/spec/audits/part319_refimpl/test_prompt_quality.py"),
    "test_native_shell.py": ("python",
                             ROOT / "design/spec/audits/part319_refimpl/test_native_shell.py"),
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
        target = HERE / "part319.md"
        target.write_text(text + "\n", encoding="utf-8")
        report["written"] = str(target)
    print(json.dumps(report, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
