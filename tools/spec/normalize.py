#!/usr/bin/env python3
# tools/spec/normalize.py — spec materialization operators (normative sources:
# PART 202 splice rule, §210.12 pipeline step 4, INV-3030/INV-3034).
#
# Doctrine (spec-mandated): frozen history is NEVER rewritten. Materializers
# consume fenced blocks through these operators and verify the OUTPUT.
#   JS/TS/bash:  (?<![|])\| +\|(?![|]) -> ||   (exact §210.12 operator)
#   Python:      fences are consumed as-is; flattened historical fences are
#                reported for human triage (mechanical re-indent would risk
#                silent semantic drift — see F-01 analysis).
#
# Block classes: parseable | pipe-only (parses after JS operator) |
# mixed-fragment (prose/nested fences/class-fragment: needs host context).

from __future__ import annotations

import ast
import json
import re
import subprocess
import tempfile
from pathlib import Path

JS_PIPE = re.compile(r"(?<![|])\| +\|(?![|])")


def extract_fenced(path) -> list:
    """Line-based fence extraction. Returns [(lang, open_line, body_lines)]."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    blocks = []
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("```"):
            lang = s[3:].strip().split()[0] if len(s) > 3 else ""
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            if j < len(lines):
                blocks.append((lang, i + 1, lines[i + 1:j]))
                i = j + 1
                continue
            break
        i += 1
    return blocks


def normalize_js(text: str) -> str:
    """Apply the §210.12 operator inside JS/TS/bash text ONLY."""
    return JS_PIPE.sub("||", text)


def node_check(text: str) -> tuple:
    """(ok, error_first_line). Uses node --check on a temp file."""
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as handle:
        handle.write(text)
        tmp = handle.name
    try:
        proc = subprocess.run(["node", "--check", tmp], capture_output=True, text=True)
        if proc.returncode == 0:
            return True, ""
        err = (proc.stderr.strip().splitlines() or ["?"])
        first = err[0] if not err[0].startswith("Node.js") else (err[1] if len(err) > 1 else "?")
        return False, first[:160]
    finally:
        Path(tmp).unlink(missing_ok=True)


def classify_js(body: list) -> tuple:
    """(class, detail). Classes: parseable | pipe-only | mixed-fragment."""
    text = "\n".join(body)
    ok, _ = node_check(text)
    if ok:
        return "parseable", ""
    normalized = normalize_js(text)
    if normalized != text:
        ok2, _ = node_check(normalized)
        if ok2:
            return "pipe-only", "parses after §210.12 operator"
    nested = sum(1 for ln in body if ln.strip().startswith("```"))
    prose = sum(1 for ln in body if ln.strip() and not ln.strip().startswith(
        ("//", "*", "{", "}", "(", ")", "const ", "let ", "var ", "function ",
         "return", "if ", "for ", "while ", "import ", "export ", "case ",
         "break", "switch", "class ", "this.", "await ", "`", "<", "$", ".",
         "!", "++", "--", "=>", "[", "]", "\"", "'", "0", "1", "2", "3", "4",
         "5", "6", "7", "8", "9", ")", ";", "+=", "-=", "&&", "||")))
    if nested or "Add to " in text or "Add new " in text:
        return "mixed-fragment", "instruction block with prose/nested fences"
    stripped = text.strip()
    if re.match(r"^(async\s+)?[A-Za-z_$][\w$]*\s*\(", stripped) and not stripped.startswith("function"):
        return "mixed-fragment", "bare method needing host class"
    if re.search(r"(?m)^\s*return\b", text) and "function" not in text:
        return "mixed-fragment", "continuation fragment"
    ok3, err = node_check(normalized)
    return "genuine-defect", err


def parse_jsonc(text: str):
    """JSON with // comments and trailing commas tolerated (jsonc)."""
    cleaned = re.sub(r"(?m)//[^\n]*$", "", text)
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    return json.loads(cleaned)


def report(path) -> dict:
    """Full materialization-readiness report over one spec file."""
    blocks = extract_fenced(path)
    out = {"file": str(path), "blocks": len(blocks), "js": {}, "python": {},
           "json": {}, "yaml": {}}
    js_classes: dict = {}
    for lang, ln, body in blocks:
        if lang == "javascript":
            cls, _ = classify_js(body)
            js_classes[cls] = js_classes.get(cls, 0) + 1
            if cls == "genuine-defect":
                out.setdefault("js_defects", []).append(ln)
    out["js"] = js_classes
    py_ok = py_fail = 0
    py_fail_lines = []
    for lang, ln, body in blocks:
        if lang == "python":
            try:
                ast.parse("\n".join(body))
                py_ok += 1
            except SyntaxError:
                py_fail += 1
                py_fail_lines.append(ln)
    out["python"] = {"parseable": py_ok, "fail": py_fail, "fail_lines": py_fail_lines[:10]}
    for lang in ("json", "jsonc", "jsonl", "yaml"):
        items = [b for l, _, b in blocks if l == lang]
        ok = 0
        for b in items:
            txt = "\n".join(b)
            try:
                if lang == "json":
                    json.loads(txt)
                elif lang == "jsonc":
                    parse_jsonc(txt)
                elif lang == "jsonl":
                    for ln in txt.splitlines():
                        if ln.strip():
                            json.loads(ln)
                else:
                    __import__("yaml").safe_load(txt)
                ok += 1
            except Exception:
                pass
        out[lang] = {"parse": ok, "total": len(items)}
    return out


if __name__ == "__main__":
    import sys
    rep = report(sys.argv[1] if len(sys.argv) > 1 else
                 "design/spec/adverge_research_creation_plan_v9.6-spec.md")
    print(json.dumps(rep, indent=2, sort_keys=True))
