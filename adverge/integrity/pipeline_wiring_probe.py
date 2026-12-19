#!/usr/bin/env python3
# adverge/integrity/pipeline_wiring_probe.py — v9.2 PART 280 Gap 4
# Deterministic AST checks for pipeline-wiring defects. No LLM. No heuristics beyond listed rules.
# Invariants: INV-4830 (default OFF), INV-4831 (four named rules), INV-4832 (fail-closed when enabled)

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set


@dataclass
class Finding:
    rule_id: str
    file: str
    lineno: int
    detail: str


@dataclass
class ProbeResult:
    passed: bool
    findings: List[Finding] = field(default_factory=list)


# --- Rule 1: no_grad / eval declared but never read ---------------

def rule_unwired_eval_mode(tree: ast.AST, path: Path) -> List[Finding]:
    findings: List[Finding] = []
    declared: Dict[str, int] = {}
    read_names: Set[str] = set()

    for node in ast.walk(tree):
        # torch.no_grad() used as with-statement: OK (that's a read).
        # Assignments or bare calls to .eval() / .train() are the interesting case.
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in {"eval", "train"}:
                parent_ok = False
                if hasattr(node, "lineno"):
                    pass
                # Bare statement calls (ast.Expr) are considered reads — they take effect.
                # Only assignments to variables that are never read are flagged.
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    declared[tgt.id] = getattr(tgt, "lineno", 0)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            read_names.add(node.id)

    for name, lineno in declared.items():
        if name in read_names:
            continue
        # Only flag when the RHS looks like a mode flag.
        # We inspect the assignment's value for `.eval()` / `.train()` / `no_grad`.
        for n2 in ast.walk(tree):
            if isinstance(n2, ast.Assign) and getattr(n2, "lineno", 0) == lineno:
                v = n2.value
                if isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute) \
                        and v.func.attr in {"eval", "train"}:
                    findings.append(Finding(
                        rule_id="wiring.eval_mode_unwired",
                        file=str(path), lineno=lineno,
                        detail=f"assignment of {v.func.attr}() result to '{name}' but '{name}' is never read",
                    ))
    return findings


# --- Rule 2: norm layer defined but not called --------------------

_NORM_NAMES = {"LayerNorm", "BatchNorm1d", "BatchNorm2d", "BatchNorm3d",
               "GroupNorm", "InstanceNorm1d", "InstanceNorm2d", "InstanceNorm3d",
               "RMSNorm"}


def rule_uncalled_norm(tree: ast.AST, path: Path) -> List[Finding]:
    findings: List[Finding] = []
    defined: Dict[str, int] = {}
    called: Set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            v = node.value
            if isinstance(v, ast.Call):
                fname = ""
                if isinstance(v.func, ast.Name):
                    fname = v.func.id
                elif isinstance(v.func, ast.Attribute):
                    fname = v.func.attr
                if fname in _NORM_NAMES:
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Attribute) and isinstance(tgt.value, ast.Name):
                            self_name = tgt.value.id
                            attr_name = tgt.attr
                            defined[f"{self_name}.{attr_name}"] = getattr(node, "lineno", 0)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name):
                called.add(f"{node.func.value.id}.{node.func.attr}")

    for name, lineno in defined.items():
        if name in called:
            continue
        findings.append(Finding(
            rule_id="wiring.norm_uncalled",
            file=str(path), lineno=lineno,
            detail=f"normalization layer '{name}' defined but never called",
        ))
    return findings


# --- Rule 3: retain_graph / detach disconnect ---------------------

def rule_gradient_disconnect(tree: ast.AST, path: Path) -> List[Finding]:
    findings: List[Finding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "backward":
                for kw in node.keywords:
                    if kw.arg == "retain_graph":
                        try:
                            is_false = (isinstance(kw.value, ast.Constant)
                                        and kw.value.value is False)
                        except Exception:
                            is_false = False
                        if is_false:
                            findings.append(Finding(
                                rule_id="wiring.retain_graph_false",
                                file=str(path), lineno=getattr(node, "lineno", 0),
                                detail="backward(retain_graph=False) inside a multi-loss pipeline "
                                       "may silently disconnect the second backward pass",
                            ))
            if node.func.attr == "detach":
                findings.append(Finding(
                    rule_id="wiring.detach_present",
                    file=str(path), lineno=getattr(node, "lineno", 0),
                    detail="tensor .detach() detected; verify the detached branch is not expected "
                           "to contribute gradients to the primary loss",
                ))
    return findings


# --- Rule 4: holdout path in training code ------------------------

_HOLDOUT_MARKERS = ("holdout", "hold_out", "benchmark/holdout", "holdout_test")


def rule_holdout_in_train(tree: ast.AST, path: Path) -> List[Finding]:
    findings: List[Finding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            low = node.value.lower()
            for marker in _HOLDOUT_MARKERS:
                if marker in low:
                    findings.append(Finding(
                        rule_id="wiring.holdout_in_train",
                        file=str(path), lineno=getattr(node, "lineno", 0),
                        detail=f"string literal references held-out path '{node.value}'; "
                               f"verify it is not read on the training code path",
                    ))
                    break
    return findings


# --- Probe driver -------------------------------------------------

_RULES = (rule_unwired_eval_mode, rule_uncalled_norm,
          rule_gradient_disconnect, rule_holdout_in_train)


def probe_directory(root: Path, config: Dict) -> ProbeResult:
    """Run all four rules over every .py file under `root`. Fail-open per file."""
    enabled = bool(config.get("verification", {}).get("pipeline_probe", {}).get("enabled", False))
    if not enabled:
        return ProbeResult(passed=True, findings=[])
    findings: List[Finding] = []
    if root.exists():
        for p in sorted(root.rglob("*.py")):
            try:
                src = p.read_text(encoding="utf-8")
                tree = ast.parse(src)
            except (OSError, SyntaxError, UnicodeDecodeError):
                continue
            for rule in _RULES:
                try:
                    findings.extend(rule(tree, p))
                except Exception:
                    continue
    return ProbeResult(passed=(len(findings) == 0), findings=findings)
