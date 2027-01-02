"""Validate a skeleton document and compute its quality report."""
from __future__ import annotations

import ast
from typing import Any, Dict, List

from .parser import Skeleton, SkeletonError
from .quality import score

BANNED = {"eval", "exec", "compile", "__import__"}
MAX_FUNCTIONS = 200


def _signature_ok(signature: str, expected_name: str) -> str:
    try:
        tree = ast.parse(signature + "\n    pass")
    except SyntaxError as exc:
        raise SkeletonError("invalid signature %r: %s" % (signature, exc), "SKEL_SIGNATURE") from exc
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        raise SkeletonError("signature must be one def", "SKEL_SIGNATURE")
    node = tree.body[0]
    if node.name != expected_name:
        raise SkeletonError("signature names %s, skeleton names %s"
                            % (node.name, expected_name), "SKEL_SIGNATURE")
    for call in [n for n in ast.walk(node) if isinstance(n, ast.Call)]:
        func = call.func
        name = func.id if isinstance(func, ast.Name) else (
            func.attr if isinstance(func, ast.Attribute) else "")
        if name in BANNED:
            raise SkeletonError("banned call in signature: %s" % name,
                                "SKEL_SECURITY")
    return ast.unparse(node)


def validate(skeleton: Skeleton) -> Dict[str, Any]:
    violations: List[Dict[str, str]] = []
    count = 0
    for module_name, function in skeleton.functions():
        count += 1
        if count > MAX_FUNCTIONS:
            raise SkeletonError("skeleton exceeds %d functions" % MAX_FUNCTIONS,
                                "SKEL_TOO_LARGE")
        try:
            _signature_ok(function["signature"], function["name"])
            for expr in function["requires"] + function["ensures"]:
                try:
                    tree = ast.parse(expr, mode="eval")
                except SyntaxError as exc:
                    raise SkeletonError("invalid contract %r: %s" % (expr, exc),
                                        "SKEL_CONTRACT") from exc
                for call in [n for n in ast.walk(tree) if isinstance(n, ast.Call)]:
                    func = call.func
                    name = func.id if isinstance(func, ast.Name) else (
                        func.attr if isinstance(func, ast.Attribute) else "")
                    if name in BANNED:
                        raise SkeletonError("banned call in contract: %s" % name,
                                            "SKEL_SECURITY")
        except SkeletonError as exc:
            violations.append({"module": module_name, "function": function["name"],
                               "code": exc.code, "detail": str(exc)})
    if count == 0:
        raise SkeletonError("skeleton has no functions", "SKEL_EMPTY")
    quality = score(skeleton)
    return {"ok": not violations, "violations": violations,
            "function_count": count, "quality": quality,
            "skeleton_hash": skeleton.hash}
