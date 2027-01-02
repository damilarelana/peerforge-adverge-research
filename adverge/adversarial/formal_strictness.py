"""Deterministic formal/math strictness integrated into the adversarial gate.

The regular adversarial lane set is prose/critic based.  This module adds the
mechanical checks from OpenStriker's release gates *inside the same gate
receipt* rather than running a parallel review pipeline:

* non-math work is a no-op (``status="not_applicable"``);
* math-shaped work gets comment/string-aware Lean 4 escape-hatch scanning,
  Python exact-arithmetic (zero-float) AST auditing for verifier files, and
  LaTeX manuscript hygiene checks where a formal source exists.

It never executes generated code or a Lean kernel build; those remain explicit
residual trust.  Adapted from OpenStriker's MIT-licensed ``gates/`` scripts.
"""
from __future__ import annotations

import ast
import hashlib
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

SCHEMA = "adverge.formal_strictness/1"
MAX_FILES = 200
MAX_FILE_BYTES = 2 * 1024 * 1024
SKIP_DIRS = {".git", ".lake", "__pycache__", "node_modules", ".venv", "venv"}

# Lean 4 escape hatches (comment/string-aware scan).
LEAN_TOKEN_RE = re.compile(
    r"\b(?:sorry|sorryAx|admit|native_decide|bv_decide|unsafe|axiom|"
    r"ofReduceBool|ofReduceNat|trustCompiler)\b"
    r"|implemented_by|debug\.skipKernelTC|\+native\b|\bnative\s*:=\s*true\b"
)
RAW_STRING_RE = re.compile(r'r(#*)"')

# Python zero-float audit.
DEFAULT_BANNED_MODULES = {
    "math", "cmath", "numpy", "scipy", "mpmath", "statistics",
}
ALLOWED_MATH_EXACT = {"isqrt", "gcd", "lcm", "comb", "perm", "factorial", "prod"}
TRUE_DIVISION_NAMES = {
    "truediv", "itruediv", "__truediv__", "__rtruediv__", "__itruediv__",
}
VERIFIER_NAME_RE = re.compile(
    r"(?:^|[._-])(?:verify|verifier|check|certificate|cert|proof|exact|audit)(?:[._-]|$)",
    re.I,
)
VERIFIER_CONTENT_RE = re.compile(
    r"from\s+fractions\s+import\s+Fraction|\bFraction\s*\(|\bisqrt\s*\(|"
    r"\braise\s+SystemExit\b|#\s*exact(?:[- ]arithmetic)?\b",
)

# LaTeX manuscript checks.
TEX_MATH_ENV_RE = re.compile(
    r"\\begin\{(?:theorem|proposition|lemma|corollary|proof|equation|align|"
    r"gather|definition|remark)\}|\\documentclass\b"
)
TEX_MACRO_TYPOS = [
    (r"[A-Za-z0-9]\\begin\{(?:proof|theorem|lemma|proposition|corollary|remark)\}",
     "missing space/newline before \\begin{...}"),
]
TEX_LOG_ERRORS = [
    (r"Overfull \\hbox", "Overfull \\hbox warning"),
    (r"Undefined control sequence", "Undefined control sequence"),
    (r"LaTeX Warning: Reference .* undefined", "Undefined cross-reference"),
    (r"LaTeX Warning: Citation .* undefined", "Undefined citation"),
    (r"Emergency stop", "LaTeX emergency stop"),
]
TEX_PROSE_EMDASH = re.compile(r"(?<!-)---(?!-)")
TEX_ALLOW_DASH_LINE = re.compile(r"\\hline|\\midrule|\\toprule")
TEX_HOUSE_PATTERNS = [
    (r"\\definecolor\b", "custom \\definecolor forbidden"),
    (r"\\usepackage(?:\[[^\]]*\])?\{[^}]*\btitlesec\b", "titlesec forbidden"),
    (r"\\usepackage(?:\[[^\]]*\])?\{[^}]*\bfancyhdr\b", "fancyhdr forbidden"),
    (r"\\sffamily\b|\\textsf\{", "sans-serif text forbidden"),
    (r"\\textcolor\{|\\color\{", "inline colored text forbidden"),
]

FONT_STRICTNESS = "formal_strictness"
RESIDUAL_TRUST = (
    "No Lean kernel build or exact-verifier replay is executed by this gate; "
    "the scan is static and does not prove mathematical truth.",
)


def _config_block(config: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    block = (config or {}).get("formal_strictness") if isinstance(config, Mapping) else None
    return block if isinstance(block, Mapping) else {}


def _digest(*parts: Any) -> str:
    payload = "|".join(str(part) for part in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _violation(*, category: str, title: str, file: str = "", line: int = 0,
               clause: str = "", impact: str = "", remediation: str = "",
               evidence: str = "", severity: str = "high",
               source: str = "formal_strictness") -> Dict[str, Any]:
    material = "%s|%s|%s|%s|%s" % (category, title, clause, file, line)
    return {
        "id": "form-%s" % _digest(material)[:12],
        "severity": severity,
        "category": category,
        "title": title,
        "file": file,
        "line": int(line or 0),
        "contract": clause,
        "impact": impact,
        "remediation": remediation,
        "test_requirement": "Re-run the adversarial gate after correcting the formal artifact.",
        "evidence": str(evidence or "")[:400],
        "lane": FONT_STRICTNESS,
        "deterministic": True,
        "sources": [FONT_STRICTNESS, source],
    }


def _iter_task_files(task_dir: Path) -> Iterable[Path]:
    if not task_dir.is_dir():
        return
    count = 0
    for root, dirs, files in os.walk(task_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            path = Path(root) / name
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            count += 1
            if count > MAX_FILES:
                return
            yield path


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def strip_lean_comments_and_strings(source: str) -> str:
    """Replace Lean comments/strings with spaces while preserving line numbers."""
    out: List[str] = []
    n = len(source)
    i = 0
    block_depth = 0
    in_line = False
    in_string = False
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if in_line:
            if ch == "\n":
                in_line = False
                out.append("\n")
            else:
                out.append(" ")
            i += 1
            continue
        if block_depth > 0:
            if ch == "/" and nxt == "-":
                block_depth += 1
                out.append("  ")
                i += 2
            elif ch == "-" and nxt == "/":
                block_depth -= 1
                out.append("  ")
                i += 2
            elif ch == "\n":
                out.append("\n")
                i += 1
            else:
                out.append(" ")
                i += 1
            continue
        if in_string:
            if ch == "\\" and i + 1 < n:
                out.append(" " if nxt != "\n" else " \n")
                i += 2
            elif ch == '"':
                in_string = False
                out.append(" ")
                i += 1
            elif ch == "\n":
                out.append("\n")
                i += 1
            else:
                out.append(" ")
                i += 1
            continue
        if ch == "/" and nxt == "-":
            block_depth = 1
            out.append("  ")
            i += 2
        elif ch == "-" and nxt == "-":
            in_line = True
            out.append("  ")
            i += 2
        elif ch == '"':
            in_string = True
            out.append(" ")
            i += 1
        elif ch == "'" and source.startswith(("'\"'", "'\\\"'"), i):
            width = 3 if source.startswith("'\"'", i) else 4
            out.append(" " * width)
            i += width
        elif (ch == "r" and not (i and (source[i - 1].isalnum() or source[i - 1] in "_'."))
              and RAW_STRING_RE.match(source, i)):
            opener = RAW_STRING_RE.match(source, i)
            closer = '"' + opener.group(1)
            end = source.find(closer, opener.end())
            end = n if end < 0 else end + len(closer)
            out.append("".join("\n" if c == "\n" else " " for c in source[i:end]))
            i = end
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def scan_lean_text(source: str, rel_path: str = "<memory>") -> List[Dict[str, Any]]:
    cleaned = strip_lean_comments_and_strings(source)
    original = source.splitlines()
    hits: List[Dict[str, Any]] = []
    for lineno, line in enumerate(cleaned.splitlines(), start=1):
        for token in LEAN_TOKEN_RE.findall(line):
            hits.append({
                "file": rel_path,
                "line": lineno,
                "token": token,
                "text": original[lineno - 1].strip() if lineno <= len(original) else "",
            })
    return hits


def _is_negative_constant(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value < 0
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        operand = node.operand
        return (isinstance(operand, ast.Constant)
                and isinstance(operand.value, (int, float))
                and not isinstance(operand.value, bool)
                and operand.value > 0)
    return False


def audit_python_exact(path: Path, source: str) -> List[str]:
    """Static AST zero-float audit for a Python exact verifier."""
    errors: List[str] = []
    try:
        tree = ast.parse(source, filename=str(path))
    except (SyntaxError, ValueError) as exc:
        return ["%s: cannot parse: %s" % (path.name, exc)]
    banned = set(DEFAULT_BANNED_MODULES) | {"decimal"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, (float, complex)):
            errors.append("%s:%d: float literal forbidden (%r)" % (path.name, node.lineno, node.value))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            errors.append("%s:%d: true division '/' forbidden; use Fraction or integer arithmetic" % (path.name, node.lineno))
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Div):
            errors.append("%s:%d: augmented true division '/=' forbidden" % (path.name, node.lineno))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow) and _is_negative_constant(node.right):
            errors.append("%s:%d: negative exponent '**' produces float" % (path.name, node.lineno))
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Pow) and _is_negative_constant(node.value):
            errors.append("%s:%d: negative augmented exponent '**=' produces float" % (path.name, node.lineno))
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
              and node.func.id == "pow" and len(node.args) == 2 and not node.keywords
              and _is_negative_constant(node.args[1])):
            errors.append("%s:%d: two-argument pow() with negative exponent produces float" % (path.name, node.lineno))
        elif isinstance(node, ast.Name) and node.id in {"float", "complex"}:
            errors.append("%s:%d: reference to '%s' forbidden in exact verifier" % (path.name, node.lineno, node.id))
        elif isinstance(node, ast.Attribute) and node.attr in TRUE_DIVISION_NAMES:
            errors.append("%s:%d: true division through '%s' forbidden" % (path.name, node.lineno, node.attr))
        elif isinstance(node, ast.Assert):
            errors.append("%s:%d: bare assert forbidden (skipped under python3 -O)" % (path.name, node.lineno))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in banned:
                    errors.append("%s:%d: banned floating-point import '%s'" % (path.name, node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".")[0]
            for alias in node.names:
                if alias.name in TRUE_DIVISION_NAMES:
                    errors.append("%s:%d: 'from %s import %s' forbidden" % (path.name, node.lineno, node.module, alias.name))
            if root == "math":
                for alias in node.names:
                    if alias.name not in ALLOWED_MATH_EXACT:
                        errors.append("%s:%d: non-integer math import '%s' forbidden" % (path.name, node.lineno, alias.name))
            elif root in banned:
                errors.append("%s:%d: banned floating-point import from '%s'" % (path.name, node.lineno, node.module))
    return errors


def lint_tex_text(path: Path, text: str, *, house_style: bool = False) -> List[str]:
    errors: List[str] = []
    lines = []
    for index, raw in enumerate(text.splitlines(), 1):
        cleaned = re.sub(r"(?<!\\)%.*$", "", raw)
        lines.append((index, cleaned))
    uncommented = "\n".join(line for _, line in lines)
    if not uncommented.strip():
        return ["%s: file is empty or comments only" % path.name]
    for lineno, line in lines:
        if "\u2014" in line:
            errors.append("%s:%d: Unicode em dash found" % (path.name, lineno))
        if TEX_PROSE_EMDASH.search(line) and not TEX_ALLOW_DASH_LINE.search(line):
            errors.append("%s:%d: LaTeX em dash '---' found" % (path.name, lineno))
        for pattern, desc in TEX_MACRO_TYPOS:
            if re.search(pattern, line):
                errors.append("%s:%d: %s" % (path.name, lineno, desc))
        if house_style:
            for pattern, desc in TEX_HOUSE_PATTERNS:
                if re.search(pattern, line):
                    errors.append("%s:%d: STYLE: %s" % (path.name, lineno, desc))
    log_path = path.with_suffix(".log")
    if log_path.is_file():
        log_text = _read_text(log_path)
        for pattern, desc in TEX_LOG_ERRORS:
            hits = re.findall(pattern, log_text)
            if hits:
                errors.append("%s: %dx %s" % (log_path.name, len(hits), desc))
    return errors


def _is_verifier_python(path: Path, text: str) -> bool:
    return bool(VERIFIER_NAME_RE.search(path.stem) or VERIFIER_CONTENT_RE.search(text))


def _signals_from_text(text: str) -> List[str]:
    signals: List[str] = []
    if not text:
        return signals
    if TEX_MATH_ENV_RE.search(text):
        signals.append("latex_math_environment")
    if re.search(r"```lean\b|(?:^|\n)\s*(?:theorem|lemma|def)\s+\S+.*:=", text):
        signals.append("lean_fence_or_theorem")
    return signals


def detect_formal_scope(artifact_text: str = "", task_dir: Optional[Path] = None,
                        task_description: str = "") -> Dict[str, Any]:
    sources: List[Dict[str, str]] = []
    signals = _signals_from_text(artifact_text or "")
    signals.extend(s for s in _signals_from_text(task_description or "") if s not in signals)
    if task_dir is not None:
        for path in _iter_task_files(Path(task_dir)):
            suffix = path.suffix.lower()
            try:
                rel = path.relative_to(task_dir).as_posix()
            except ValueError:
                rel = path.name
            if suffix == ".lean":
                sources.append({"kind": "lean", "path": str(path), "rel": rel})
                signals.append("lean_file")
            elif suffix == ".tex":
                text = _read_text(path)
                if TEX_MATH_ENV_RE.search(text):
                    sources.append({"kind": "tex", "path": str(path), "rel": rel})
                    signals.append("tex_math_file")
            elif suffix == ".py":
                text = _read_text(path)
                if _is_verifier_python(path, text):
                    sources.append({"kind": "python", "path": str(path), "rel": rel,
                                    "text": text})
                    signals.append("python_verifier")
    signals = sorted(set(signals))
    applicable = bool(signals or sources)
    return {"applicable": applicable, "sources": sources, "signals": signals}


def evaluate_formal_strictness(*, artifact_text: str = "",
                               task_dir: Optional[Path] = None,
                               config: Optional[Mapping[str, Any]] = None,
                               task_description: str = "") -> Dict[str, Any]:
    """Run formal checks only when the work is math-shaped; otherwise pass through."""
    block = _config_block(config)
    if block.get("enabled") is False:
        return {
            "schema": SCHEMA,
            "applicable": False,
            "status": "disabled",
            "blocked": False,
            "violations": [],
            "checks": [],
            "sources": [],
            "signals": [],
            "residual_trust": [],
        }
    scope = detect_formal_scope(artifact_text, task_dir, task_description)
    if not scope["applicable"]:
        return {
            "schema": SCHEMA,
            "applicable": False,
            "status": "not_applicable",
            "blocked": False,
            "violations": [],
            "checks": [],
            "sources": [],
            "signals": [],
            "residual_trust": [],
        }

    house_style = bool(block.get("house_style"))
    checks: List[Dict[str, Any]] = []
    violations: List[Dict[str, Any]] = []
    lean_files = [s for s in scope["sources"] if s["kind"] == "lean"]
    tex_files = [s for s in scope["sources"] if s["kind"] == "tex"]
    py_files = [s for s in scope["sources"] if s["kind"] == "python"]

    # Lean escape-hatch scan.
    if lean_files:
        lean_hits = 0
        for source in lean_files:
            text = _read_text(Path(source["path"]))
            for hit in scan_lean_text(text, source["rel"]):
                lean_hits += 1
                violations.append(_violation(
                    category="formal_lean_escape",
                    title="Lean forbidden token '%s'" % hit["token"],
                    file=hit["file"], line=hit["line"],
                    clause="Lean proofs must not use sorry/admit/native evaluation/axioms/unsafe/implemented_by",
                    impact="A kernel-bypass token lets an unproved claim pass as a proof.",
                    remediation="Replace the escape hatch with a complete kernel-checkable proof or report the gap.",
                    evidence=hit["text"],
                    source="lean4/scan_lean_bans.py",
                ))
        checks.append({"name": "lean_escape_scan", "status": "findings" if lean_hits else "passed",
                       "files": [s["rel"] for s in lean_files], "findings": lean_hits})
    else:
        checks.append({"name": "lean_escape_scan", "status": "not_applicable", "files": [], "findings": 0})

    # Python exact-arithmetic static audit.
    if py_files and block.get("python_exact_checks", True) is not False:
        py_findings = 0
        for source in py_files:
            text = source.get("text") or _read_text(Path(source["path"]))
            errors = audit_python_exact(Path(source["path"]), text)
            for error in errors:
                py_findings += 1
                file_name, _, rest = error.partition(":")
                line_text, _, message = rest.partition(":")
                try:
                    line_no = int(line_text)
                except ValueError:
                    line_no, message = 0, rest
                violations.append(_violation(
                    category="formal_zero_float",
                    title=message.strip() or error,
                    file=file_name, line=line_no,
                    clause="Exact verifiers must avoid floats, true division and assert-dependent checks",
                    impact="Floating-point or -O-sensitive verification can accept a false certificate.",
                    remediation="Use fractions.Fraction/integer arithmetic and explicit SystemExit errors.",
                    evidence=error,
                    source="zero_float_audit.py",
                ))
        checks.append({"name": "python_exact_audit", "status": "findings" if py_findings else "passed",
                       "files": [s["rel"] for s in py_files], "findings": py_findings})
    else:
        checks.append({"name": "python_exact_audit", "status": "not_applicable", "files": [], "findings": 0})

    # LaTeX manuscript checks.
    if tex_files:
        tex_findings = 0
        for source in tex_files:
            text = _read_text(Path(source["path"]))
            errors = lint_tex_text(Path(source["path"]), text, house_style=house_style)
            for error in errors:
                tex_findings += 1
                parts = error.split(":", 2)
                file_name = parts[0]
                try:
                    line_no = int(parts[1]) if len(parts) > 2 else 0
                except ValueError:
                    line_no = 0
                message = parts[-1].strip()
                violations.append(_violation(
                    category="formal_latex_hygiene",
                    title=message or error,
                    file=file_name, line=line_no,
                    clause="Math manuscripts must avoid em-dash/prose-style defects and unresolved LaTeX errors",
                    impact="A manuscript-level defect escapes prose review and weakens publication evidence.",
                    remediation="Fix the LaTeX source/log issue and re-run the gate.",
                    evidence=error,
                    source="manuscript_lint.py",
                ))
        checks.append({"name": "latex_hygiene", "status": "findings" if tex_findings else "passed",
                       "files": [s["rel"] for s in tex_files], "findings": tex_findings})
    else:
        checks.append({"name": "latex_hygiene", "status": "not_applicable", "files": [], "findings": 0})

    # Prose-only math signal: report that no machine-checkable source was present.
    if not lean_files and not tex_files and not py_files:
        checks.append({"name": "machine_checkable_sources", "status": "not_applicable",
                       "files": [], "findings": 0})
        residual = [
            RESIDUAL_TRUST,
            "Math context was detected only in prose; no .lean/.tex/verifier file was found.",
        ]
    else:
        residual = [RESIDUAL_TRUST]

    violations.sort(key=lambda row: (str(row.get("file") or ""), int(row.get("line") or 0),
                                     str(row.get("title") or "")))
    return {
        "schema": SCHEMA,
        "applicable": True,
        "status": "findings" if violations else "passed",
        "blocked": bool(violations),
        "violations": violations,
        "checks": checks,
        "sources": [{"kind": s["kind"], "rel": s.get("rel", "")} for s in scope["sources"]],
        "signals": scope["signals"],
        "residual_trust": residual,
    }
