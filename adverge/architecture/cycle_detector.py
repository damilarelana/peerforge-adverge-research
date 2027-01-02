#!/usr/bin/env python3
# adverge/architecture/cycle_detector.py — v9.2 PART 281
# Static import-cycle detector. Stdlib only (ast, os, sys).
# Invariants: INV-4873 (detector exists), INV-4874 (no external deps), INV-4875 (deterministic)

import ast
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple


@dataclass
class ImportEdge:
    source_module: str
    target_module: str
    file: str
    lineno: int
    is_type_checking_only: bool = False
    is_function_local: bool = False


@dataclass
class CycleReport:
    cycles: List[List[str]] = field(default_factory=list)
    parse_errors: List[Tuple[str, str]] = field(default_factory=list)
    unlayered_modules: List[str] = field(default_factory=list)


def _module_name_from_path(root: Path, path: Path) -> str:
    """Convert a file path under `root` to a dotted module name."""
    rel = path.relative_to(root).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _resolve_relative(module: str, level: int, current: str) -> str:
    """Resolve `from .foo import bar` against the current module."""
    if level == 0:
        return module
    parts = current.split(".")
    if level > len(parts):
        return module
    prefix = parts[:len(parts) - level]
    if module:
        prefix.append(module)
    return ".".join(prefix)


def _normalize_package(module: str, package_name: Optional[str]) -> str:
    """Strip the scanned root's package prefix from an absolute module name."""
    if not package_name:
        return module
    if module == package_name:
        return ""
    prefix = package_name + "."
    return module[len(prefix):] if module.startswith(prefix) else module


class _ImportVisitor(ast.NodeVisitor):
    def __init__(self, root: Path, path: Path, module: str, modules: Set[str],
                 package_name: Optional[str] = None):
        self.root = root
        self.path = path
        self.module = module
        self.modules = modules
        self.package_name = package_name
        self.edges: List[ImportEdge] = []
        self._in_type_checking = 0
        self._function_depth = 0

    def _visit_function(self, node) -> None:
        """Visit a function without calling its body module-scope.

        A deferred import is the standard way to break a cycle: the module has
        finished executing before the import runs. Counting it as a cycle makes
        every deliberate cycle-breaker a violation. Only module-scope imports can
        fail at import time, so only they form a cycle edge (the flag is kept on
        the edge, so a caller can still report deferred coupling separately).
        """
        for decorator in getattr(node, "decorator_list", []):
            self.visit(decorator)
        arguments = getattr(node, "args", None)
        if arguments is not None:
            defaults = list(getattr(arguments, "defaults", []) or [])
            defaults += [value for value in (getattr(arguments, "kw_defaults", []) or [])
                         if value is not None]
            for default in defaults:
                self.visit(default)
        self._function_depth += 1
        for child in node.body:
            self.visit(child)
        self._function_depth -= 1

    def visit_FunctionDef(self, node) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node) -> None:
        self._visit_function(node)

    def visit_If(self, node: ast.If) -> None:
        # Detect `if TYPE_CHECKING:` blocks.
        is_tc = False
        try:
            if isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
                is_tc = True
            elif isinstance(node.test, ast.Attribute) and node.test.attr == "TYPE_CHECKING":
                is_tc = True
        except Exception:
            pass
        if is_tc:
            self._in_type_checking += 1
            for child in node.body:
                self.visit(child)
            self._in_type_checking -= 1
        else:
            self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.edges.append(ImportEdge(
                source_module=self.module,
                target_module=_normalize_package(alias.name, self.package_name),
                file=str(self.path),
                lineno=node.lineno,
                is_type_checking_only=bool(self._in_type_checking),
                is_function_local=bool(self._function_depth),
            ))

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        base = node.module or ""
        resolved = _normalize_package(
            _resolve_relative(base, node.level, self.module), self.package_name)
        # `from pkg import sub` names the submodule, not the package. Emitting
        # the package edge instead invents a self-loop in every `__init__` that
        # re-exports a submodule, and a false cycle around the lazily imported
        # `secrets_template` in `security.supply_chain`. Resolve the name against
        # the set of modules that actually exists; only a name that is not a
        # module is a dependency on the package's own namespace.
        targets = []
        for alias in node.names:
            if alias.name == "*":
                continue
            candidate = (resolved + "." + alias.name) if resolved else alias.name
            if candidate in self.modules:
                targets.append(candidate)
        if not targets:
            targets = [resolved]
        for target in targets:
            self.edges.append(ImportEdge(
                source_module=self.module,
                target_module=target,
                file=str(self.path),
                lineno=node.lineno,
                is_type_checking_only=bool(self._in_type_checking),
                is_function_local=bool(self._function_depth),
            ))


def scan_imports(root: Path,
                 package_name: Optional[str] = None) -> Tuple[List[ImportEdge], List[Tuple[str, str]]]:
    """Scan every .py file under root. Returns (edges, parse_errors).

    `package_name` normalises absolute imports to a package-root scan (see
    :func:`detect_cycles`) and lets `from pkg import submodule` resolve to the
    submodule rather than to the package's `__init__`.
    """
    edges: List[ImportEdge] = []
    parse_errors: List[Tuple[str, str]] = []
    modules = {_module_name_from_path(root, path)
               for path in root.rglob("*.py")
               if not any(part.startswith(".") for part in path.relative_to(root).parts)}
    for path in sorted(root.rglob("*.py")):
        # Hidden *inside the tree* is skipped. Testing the absolute path skipped
        # every file whenever the repository or the temporary directory lived
        # under a dotted ancestor (`~/.cache/...`, `~/.hermes/...`), which made
        # the detector report "no cycles" for a tree it never read — a false
        # negative that four CHK-118..125 tests caught only when TMPDIR moved.
        relative = path.relative_to(root)
        if any(part.startswith(".") for part in relative.parts):
            continue
        module = _module_name_from_path(root, path)
        try:
            src = path.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(path))
        except (OSError, SyntaxError) as exc:
            parse_errors.append((str(path), str(exc)))
            continue
        visitor = _ImportVisitor(root, path, module, modules, package_name)
        visitor.visit(tree)
        edges.extend(visitor.edges)
    return edges, parse_errors


def _package_of(module: str, packages: Set[str]) -> Optional[str]:
    """Return the longest declared package that is a prefix of `module`."""
    best = None
    for pkg in packages:
        if module == pkg or module.startswith(pkg + "."):
            if best is None or len(pkg) > len(best):
                best = pkg
    return best


def _build_module_graph(edges: Iterable[ImportEdge]) -> Dict[str, Set[str]]:
    g: Dict[str, Set[str]] = {}
    for e in edges:
        if e.is_type_checking_only or e.is_function_local:
            continue
        g.setdefault(e.source_module, set()).add(e.target_module)
    return g


def _tarjan_scc(graph: Dict[str, Set[str]]) -> List[List[str]]:
    """Tarjan's SCC algorithm. Returns components with ≥1 node, in reverse topological order."""
    index_counter = [0]
    stack: List[str] = []
    low: Dict[str, int] = {}
    index: Dict[str, int] = {}
    on_stack: Dict[str, bool] = {}
    components: List[List[str]] = []

    def strongconnect(v: str) -> None:
        index[v] = index_counter[0]
        low[v] = index_counter[0]
        index_counter[0] += 1
        stack.append(v)
        on_stack[v] = True
        for w in graph.get(v, ()):  # iterate out-edges
            if w not in index:
                strongconnect(w)
                low[v] = min(low[v], low[w])
            elif on_stack.get(w, False):
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            component: List[str] = []
            while True:
                w = stack.pop()
                on_stack[w] = False
                component.append(w)
                if w == v:
                    break
            components.append(component)

    for v in list(graph.keys()):
        if v not in index:
            strongconnect(v)
    return components


def detect_cycles(root: Path,
                  declared_packages: Optional[Set[str]] = None,
                  min_size: int = 2,
                  package_name: Optional[str] = None) -> CycleReport:
    """
    Detect import cycles. A "cycle" is a strongly connected component (SCC)
    with ≥ min_size nodes, or a self-loop (module imports itself).

    `declared_packages` is used only for reporting unlayered modules — the
    detector reports every cycle regardless of layering.

    `package_name` normalises absolute imports to the scanned root. When the
    root is the package directory itself (``adverge/``), module names are
    relative (``runner.engine``) but an absolute ``import adverge.runner.engine``
    would name a different node, so a cycle through absolute imports would be
    invisible. Supplying ``package_name="adverge"`` strips that prefix, which
    makes the two spellings one edge. Omit it for a bare directory of modules.
    """
    edges, parse_errors = scan_imports(root, package_name)
    if package_name:
        # A package's `__init__` importing one of its own submodules is a
        # re-export, not a cycle. A true module self-import is still detected in
        # bare-directory mode.
        edges = [edge for edge in edges
                 if edge.target_module and edge.target_module != edge.source_module]
    graph = _build_module_graph(edges)
    components = _tarjan_scc(graph)

    cycles: List[List[str]] = []
    for comp in components:
        if len(comp) >= min_size:
            cycles.append(sorted(comp))
        elif len(comp) == 1:
            # Self-loop?
            v = comp[0]
            if v in graph.get(v, set()):
                cycles.append([v])

    unlayered: List[str] = []
    if declared_packages:
        seen_modules = {e.source_module for e in edges} | {e.target_module for e in edges}
        for m in sorted(seen_modules):
            if not m:
                continue
            if _package_of(m, declared_packages) is None:
                unlayered.append(m)

    return CycleReport(cycles=cycles, parse_errors=parse_errors, unlayered_modules=unlayered)


def format_report(report: CycleReport) -> str:
    lines: List[str] = []
    if report.cycles:
        lines.append(f"Detected {len(report.cycles)} import cycle(s):")
        for i, cyc in enumerate(report.cycles, 1):
            lines.append(f"  CD-{i:02d}: {' ↔ '.join(cyc)}")
    else:
        lines.append("No import cycles detected.")
    if report.parse_errors:
        lines.append(f"Parse errors ({len(report.parse_errors)}):")
        for path, err in report.parse_errors:
            lines.append(f"  {path}: {err}")
    if report.unlayered_modules:
        lines.append(f"Unlayered modules ({len(report.unlayered_modules)}):")
        for m in report.unlayered_modules[:20]:
            lines.append(f"  {m}")
        if len(report.unlayered_modules) > 20:
            lines.append(f"  ... ({len(report.unlayered_modules) - 20} more)")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    import sys
    argv = argv if argv is not None else sys.argv[1:]
    root = Path(argv[0]) if argv else Path("adverge")
    report = detect_cycles(root)
    print(format_report(report))
    return 0 if not report.cycles else 1


if __name__ == "__main__":
    raise SystemExit(main())
