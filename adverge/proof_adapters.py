# adverge/proof_adapters.py
"""Proof/refutation tool adapters (C4).

No solver is installed by default. This module detects Lean/Z3/cvc5, runs a
bounded command only when present, and returns a typed status; an absent tool is
``unavailable``, never a proof. It never calls a cloud proof service.
"""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

TOOLS = ("lean", "z3", "cvc5")
STATUS_VERIFIED = "verified"
STATUS_REJECTED = "rejected"
STATUS_UNAVAILABLE = "unavailable"
STATUS_TIMEOUT = "timeout"
STATUS_ERROR = "error"


@dataclass(frozen=True)
class Tool:
    id: str
    command: str
    args: tuple


def discover() -> Dict[str, bool]:
    return {tool: bool(shutil.which(tool)) for tool in TOOLS}


def run_checker(tool: str, source: str, timeout: int = 30,
                extra_args: Sequence[str] = ()) -> Dict[str, Any]:
    """Run one local checker on a proof/query file, with a strict timeout.

    Callers supply source text; it is written to a temporary file, not executed
    as a shell string. The command's own result is the only proof claim.
    """
    import tempfile
    from pathlib import Path

    if tool not in TOOLS:
        return {"tool": tool, "status": STATUS_ERROR, "reason": "unknown_tool"}
    exe = shutil.which(tool)
    if not exe:
        return {"tool": tool, "status": STATUS_UNAVAILABLE,
                "reason": "not_installed"}
    suffix = {"lean": ".lean", "z3": ".smt2", "cvc5": ".smt2"}[tool]
    with tempfile.TemporaryDirectory(prefix="peerforge-proof-") as tmp:
        path = Path(tmp) / ("input" + suffix)
        path.write_text(str(source), encoding="utf-8")
        cmd = [exe]
        if tool == "lean":
            cmd.append(str(path))
        else:
            cmd += [str(path)]
        cmd += list(extra_args)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True,
                                  timeout=max(1, int(timeout)))
        except subprocess.TimeoutExpired:
            return {"tool": tool, "status": STATUS_TIMEOUT, "reason": "timeout"}
        except OSError as exc:
            return {"tool": tool, "status": STATUS_ERROR,
                    "reason": type(exc).__name__}
        stdout = (proc.stdout or "")[-2000:]
        stderr = (proc.stderr or "")[-2000:]
        return {"tool": tool,
                "status": STATUS_VERIFIED if proc.returncode == 0 else STATUS_REJECTED,
                "returncode": proc.returncode,
                "stdout": stdout, "stderr": stderr,
                "reason": "" if proc.returncode == 0 else "checker_rejected"}
