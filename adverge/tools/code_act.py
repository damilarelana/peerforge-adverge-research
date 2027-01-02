#!/usr/bin/env python3
# adverge/tools/code_act.py — v9.6 PART 291 (INV-5085..5088)
"""
CodeAct sandbox. Self-contained: executes one Python script in a restricted
subprocess inside the task workspace.
INV-5085: prefer single code_execute over sequential granular tool calls for
  multi-step data transformation (orchestrator policy, enforced by prompt text).
INV-5086: 30s timeout, no network, 50MB stdout/stderr truncation, temp file removed.
INV-5087: blocked imports (requests, urllib, socket, subprocess, os.system paths)
  rejected by static pre-scan plus AST denylist before execution (fail-closed).
INV-5088: return shape fixed {success, stdout, stderr}; stdout/stderr truncated
  to last 2000 chars to prevent context bloat.
"""
import ast
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, Optional

TIMEOUT_S = 30
TRUNCATE = 2000
BLOCKED_TOKENS = ("import requests", "import urllib", "import socket",
                  "import subprocess", "os.system", "os.popen", "__import__")


def _interpreter() -> str:
    """Resolve a Python interpreter: `python`, else `python3`, else `python` (caller reports sandbox error)."""
    return shutil.which("python") or shutil.which("python3") or "python"


# Denylist layer 2 (AST): dangerous imports, execution primitives, and
# sandbox-escape introspection. Anything else (numpy, stdlib, etc.) is allowed
# so legitimate agent scripts keep working.
BLOCKED_IMPORTS = {"os", "sys", "subprocess", "socket", "urllib", "requests",
                   "http", "importlib", "multiprocessing", "threading", "ctypes",
                   "pty", "tty", "signal", "resource", "gc"}
BLOCKED_CALLS = {"eval", "exec", "compile", "open", "__import__", "breakpoint",
                 "input", "help", "exit", "quit", "globals", "locals", "vars",
                 "dir", "getattr", "setattr", "delattr", "hasattr", "callable",
                 "memoryview", "bytearray"}
BLOCKED_ATTRS = {"__subclasses__", "__bases__", "__mro__", "__dict__",
                 "__class__", "__globals__", "__code__", "__closure__",
                 "__defaults__", "gi_frame", "f_locals", "f_globals"}


def _ast_scan(script: str) -> Optional[str]:
    """AST denylist scan. None if clean, else a violation string."""
    try:
        tree = ast.parse(script)
    except SyntaxError as exc:
        return f"unparseable script rejected: {exc}"
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in BLOCKED_IMPORTS:
                    return f"blocked import: {alias.name}"
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] in BLOCKED_IMPORTS:
                return f"blocked import: {node.module}"
        elif isinstance(node, ast.Call):
            func = node.func
            name = ""
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            if name in BLOCKED_CALLS:
                return f"blocked call: {name}"
        elif isinstance(node, ast.Attribute):
            if node.attr in BLOCKED_ATTRS:
                return f"blocked attribute: {node.attr}"
    return None

def _pre_scan(script: str) -> str | None:
    """Return violation string if blocked token present, else None."""
    for token in BLOCKED_TOKENS:
        if token in script:
            return f"blocked token: {token}"
    return None


def _execute_trusted(script: str, workspace: Path) -> Dict:
    """Sandbox execution WITHOUT content scans, for trusted harness-internal
    callers only (e.g., the grader validator's own runner). NEVER route
    agent-supplied scripts through this function. Same timeout, truncation,
    and temp-file discipline as execute_code_act."""
    if not script or not script.strip():
        return {"success": False, "stdout": "", "stderr": "empty script rejected"}
    workspace = Path(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py",
                                         dir=str(workspace), delete=False,
                                         encoding="utf-8") as handle:
            handle.write(script)
            tmp = handle.name
        result = subprocess.run([_interpreter(), tmp], cwd=str(workspace),
                                capture_output=True, text=True, timeout=TIMEOUT_S)
        return {"success": result.returncode == 0,
                "stdout": (result.stdout or "")[-TRUNCATE:],
                "stderr": (result.stderr or "")[-TRUNCATE:]}
    except subprocess.TimeoutExpired:
        return {"success": False, "stdout": "", "stderr": "Execution timed out after 30s"}
    except Exception as exc:
        return {"success": False, "stdout": "", "stderr": f"sandbox error: {exc}"}
    finally:
        try:
            if tmp:
                Path(tmp).unlink(missing_ok=True)
        except OSError:
            pass


def execute_code_act(script: str, workspace: Path) -> Dict:
    """Execute script in sandbox. Never raises; all failures in return dict."""
    if not script or not script.strip():
        return {"success": False, "stdout": "", "stderr": "empty script rejected"}
    violation = _pre_scan(script) or _ast_scan(script)
    if violation:
        return {"success": False, "stdout": "", "stderr": violation}
    workspace = Path(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py",
                                         dir=str(workspace), delete=False,
                                         encoding="utf-8") as handle:
            handle.write(script)
            tmp = handle.name
        result = subprocess.run([_interpreter(), tmp], cwd=str(workspace),
                                capture_output=True, text=True, timeout=TIMEOUT_S)
        return {"success": result.returncode == 0,
                "stdout": (result.stdout or "")[-TRUNCATE:],
                "stderr": (result.stderr or "")[-TRUNCATE:]}
    except subprocess.TimeoutExpired:
        return {"success": False, "stdout": "", "stderr": "Execution timed out after 30s"}
    except Exception as exc:
        return {"success": False, "stdout": "", "stderr": f"sandbox error: {exc}"}
    finally:
        try:
            if tmp:
                Path(tmp).unlink(missing_ok=True)
        except OSError:
            pass
