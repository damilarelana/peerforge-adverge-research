#!/usr/bin/env python3
"""Assemble PART 320 from the template and the tested source files."""
from __future__ import annotations

import argparse, ast, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent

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

PLACEHOLDER = re.compile(r"<<<FILE:([A-Za-z0-9_.-]+)>>>")
BLOCK = re.compile(r"```([a-z]*)\n(.*?)\n```", re.S)


def assemble():
    chunks = sorted(HERE.glob("template_*.md"))
    template = "\n".join(p.read_text(encoding="utf-8").rstrip("\n") for p in chunks)
    problems, used = [], []

    def replace(match):
        name = match.group(1)
        if name not in SOURCES:
            problems.append("unknown placeholder: %s" % name)
            return match.group(0)
        language, path = SOURCES[name]
        used.append(name)
        body = path.read_text(encoding="utf-8").rstrip("\n")
        if "```" in body:
            problems.append("%s contains a fence" % name)
        return "```%s\n%s\n```" % (language, body)

    text = PLACEHOLDER.sub(replace, template)
    missing = [n for n in SOURCES if n not in used]
    if missing:
        problems.append("sources never embedded: %s" % ", ".join(missing))
    if text.count("\n```") % 2:
        problems.append("assembled fence count is odd")
    for name, (language, path) in SOURCES.items():
        want = path.read_text(encoding="utf-8").rstrip("\n")
        if "```%s\n%s\n```" % (language, want) not in text:
            problems.append("round-trip mismatch for %s" % name)
    in_fence = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence and re.match(r"^#{1,6}\s", line) and re.search(r"\bv\d+\.\d+", line):
            problems.append("heading carries a version label at %d" % number)
    return text, problems


def compile_blocks(text):
    problems = []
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
                problems.append("javascript block %d: %s" % (index, proc.stderr.decode()[:160]))
    return problems


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    text, problems = assemble()
    problems.extend(compile_blocks(text))
    report = {"bytes": len(text.encode()), "lines": text.count("\n") + 1,
              "fences": len(BLOCK.findall(text)), "problems": problems}
    if args.write and not problems:
        target = HERE / "part320.md"
        target.write_text(text + "\n", encoding="utf-8")
        report["written"] = str(target)
    print(json.dumps(report, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
