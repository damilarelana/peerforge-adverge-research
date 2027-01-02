#!/usr/bin/env python3
# adverge/verification/grader_validator.py — v9.6 PART 292 (INV-5111..5117)
"""
Grader mutation gate. Self-contained: validates an agent-proposed grader.py
by running it against the valid solution (must pass) and a mutated solution
(must fail), inside the CodeAct sandbox limits.
INV-5111: every agent-proposed solution carries a grader.py.
INV-5112: grader must pass on valid solution AND fail on mutated solution.
INV-5113: 30s timeout + 50MB-equivalent truncation inherited from CodeAct.
INV-5114: trivial graders (always-pass) rejected with reason.
INV-5115: verdict shape fixed {status, reason, grader_hash}.
INV-5116: never modifies the solution; works on temp copies only.
INV-5117: deterministic mutation (fixed operator set, fixed seed position).
"""
import hashlib
import tempfile
from pathlib import Path
from typing import Dict

from adverge.tools.code_act import _execute_trusted


def _mutate(solution_code: str) -> str:
    """Deterministic breakage: flip first assert/return into a falsehood."""
    lines = solution_code.splitlines()
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("assert "):
            indent = line[:len(line) - len(line.lstrip())]
            lines[i] = indent + "assert False, 'mutation probe'"
            break
        if stripped.startswith("return True"):
            indent = line[:len(line) - len(line.lstrip())]
            lines[i] = indent + "return False"
            break
    else:
        lines.append("assert False, 'mutation probe'")
    return "\n".join(lines)


def _run_grader(solution_code: str, grader_code: str, workspace: Path) -> Dict:
    """Write solution+grader to temp dir, run grader. Returns {passed}."""
    workspace = Path(workspace)
    workdir = workspace / ".grader_probe"
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "solution.py").write_text(solution_code, encoding="utf-8")
    (workdir / "grader.py").write_text(grader_code, encoding="utf-8")
    runner = "import sys; sys.path.insert(0, '.');\nimport grader\nprint('GRADER_PASS' if grader.main() else 'GRADER_FAIL')"
    result = _execute_trusted(runner, workdir)
    passed = result.get("success") and "GRADER_PASS" in (result.get("stdout") or "")
    return {"passed": bool(passed), "detail": result}


def validate_grader(solution_code: str, grader_code: str, workspace: Path) -> Dict:
    """Full mutation gate. Never raises; verdict in return dict."""
    if not solution_code or not grader_code:
        return {"status": "REJECTED", "reason": "empty solution or grader", "grader_hash": ""}
    grader_hash = hashlib.sha256(grader_code.encode("utf-8")).hexdigest()[:16]
    valid = _run_grader(solution_code, grader_code, workspace)
    if not valid["passed"]:
        return {"status": "REJECTED", "reason": "grader fails on valid solution", "grader_hash": grader_hash}
    mutated = _run_grader(_mutate(solution_code), grader_code, workspace)
    if mutated["passed"]:
        return {"status": "REJECTED", "reason": "grader passes on broken solution (trivial test)", "grader_hash": grader_hash}
    return {"status": "VALIDATED", "reason": "", "grader_hash": grader_hash}
