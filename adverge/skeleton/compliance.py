"""Compare a Python draft AST to a skeleton; deterministic and fail-closed."""
from __future__ import annotations

import ast
from typing import Any, Dict, List

from .parser import Skeleton

BANNED = {"eval", "exec", "compile", "__import__"}


def _draft_functions(source: str) -> Dict[str, ast.FunctionDef]:
    tree = ast.parse(source)
    return {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}


def check_draft(skeleton: Skeleton, source: str) -> Dict[str, Any]:
    violations: List[Dict[str, str]] = []
    try:
        draft = _draft_functions(source)
    except SyntaxError as exc:
        return {"ok": False, "violations": [{"code": "SKEL_SYNTAX",
                "detail": "draft does not parse: %s" % exc}], "matches": 0}
    matches = 0
    for module_name, function in skeleton.functions():
        name = function["name"]
        node = draft.get(name)
        if node is None:
            violations.append({"module": module_name, "function": name,
                               "code": "SKEL_MISSING", "detail": "function missing"})
            continue
        expected = ast.parse(function["signature"] + "\n    pass").body[0]
        if expected.name != name or [a.arg for a in node.args.args] != [a.arg for a in expected.args.args]:
            violations.append({"module": module_name, "function": name,
                               "code": "SKEL_SIGNATURE",
                               "detail": "signature differs"})
            continue
        matches += 1
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else (
                func.attr if isinstance(func, ast.Attribute) else "")
            if name in BANNED:
                violations.append({"code": "SKEL_SECURITY",
                                   "detail": "banned call %s" % name})
    return {"ok": not violations, "violations": violations, "matches": matches}
