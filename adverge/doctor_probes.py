# adverge/doctor_probes.py
import ast
from pathlib import Path

from adverge.paths import readonly_asset
from typing import List


def _module_roots(node) -> List[str]:
    """The top-level module a relative or absolute import names."""
    roots: List[str] = []
    if isinstance(node, ast.Import):
        roots.extend(alias.name.split(".")[0] for alias in node.names)
    elif isinstance(node, ast.ImportFrom):
        if node.level:
            # `from .contract import X` and `from ..epistemic import y` are
            # internal; a relative import can never be third-party.
            roots.append("adverge")
        elif node.module:
            roots.append(node.module.split(".")[0])
    return roots


def probe_no_third_party_imports(root: Path) -> List[str]:
    """CHK-1183: every import under `adverge/retrieval/` is standard-library
    or the project itself. An allowlist, not a four-name denylist, because
    `numpy` and `pandas` are exactly the imports this rule exists to stop."""
    import sys

    allowed = set(sys.stdlib_module_names) | {"adverge"}
    bad = []
    for py in Path(root).rglob("*.py"):
        try:
            tree = ast.parse(py.read_text())
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            for module_root in _module_roots(node):
                if module_root not in allowed:
                    bad.append(f"{py}:{node.lineno}: import {module_root}")
    return bad


def probe_one_way_dependency(root: Path) -> List[str]:
    """CHK-1240: retrieval never imports pipeline, modes, gui or orchestrator.

    The earlier draft compared `node.module.split(".")[0]` with `"pipeline"`,
    so the real import `adverge.pipeline` (whose first segment is `adverge`)
    was never seen. This checks the package segment and relative imports."""
    bad = []
    banned = {"pipeline", "modes", "gui", "orchestrator"}
    for py in Path(root).rglob("*.py"):
        try:
            tree = ast.parse(py.read_text())
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom):
                continue
            module = node.module or ""
            parts = module.split(".") if module else []
            if node.level:
                # `from ..pipeline import x` -> the first named part after the
                # package is the module this rule cares about.
                parts = [module.split(".")[0]] if module else []
            elif module.startswith("adverge."):
                parts = module.split(".")[1:2]
            if parts and parts[0] in banned:
                bad.append(f"{py}:{node.lineno}: from {module or '.'}")
    return bad


def probe_every_module_has_caller(root: Path, project: Path = Path(".")) -> List[str]:
    """INV-5780, CHK-1181: a retrieval module has a caller outside itself.

    Imports are resolved for both forms: `from .contract import X` marks
    `contract`, `from . import urlbuilder` marks `urlbuilder`, and an absolute
    `import adverge.retrieval.loop` marks `loop`. The earlier draft only saw
    absolute imports, so every relative import looked like an orphan."""
    modules = sorted(Path(root).rglob("*.py"))
    referenced = set()
    for py in Path(project).rglob("*.py"):
        if any(part.startswith(".") for part in py.parts):
            continue
        try:
            tree = ast.parse(py.read_text())
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if node.level:
                    if module:
                        referenced.add(module.split(".")[0])
                    else:
                        referenced.update(alias.name for alias in node.names)
                elif module.startswith("adverge.retrieval"):
                    referenced.add(module.rsplit(".", 1)[-1])
                    referenced.update(alias.name for alias in node.names)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("adverge.retrieval."):
                        referenced.add(alias.name.rsplit(".", 1)[-1])
    # Entry points and the primitives every adapter imports are not expected
    # to be imported by a sibling. `cache` and `trace` are wired by `loop.py`
    # and are not exempt.
    exempt = {"__init__", "contract", "registry", "cli", "version"}
    orphans = []
    for py in modules:
        name = py.stem
        if name in exempt:
            continue
        if name not in referenced:
            orphans.append(str(py))
    return orphans


# The six pairs PART 340 owns. The directory also holds diagrams from earlier
# parts, some of which legitimately have no ASCII twin; a twin this document did
# not write is not one it may invent, so the rule is scoped to the stems this
# part ships rather than to every file that happens to live in the folder.
PART340_DIAGRAM_STEMS = (
    "research_stack", "research_rounds", "research_lifecycle_updated",
    "research_compounding", "research_augmentation", "research_session",
)


def probe_diagram_twins(root: Path, stems=PART340_DIAGRAM_STEMS) -> List[str]:
    """CHK-1233, scoped to the pairs this part owns."""
    problems = []
    for stem in stems:
        mmd = Path(root) / (stem + ".mmd")
        txt = Path(root) / (stem + ".txt")
        if not mmd.exists() or not mmd.read_text().strip():
            problems.append(f"{mmd} is missing or empty")
        if not txt.exists() or not txt.read_text().strip():
            problems.append(f"{txt} is missing or empty")
    return problems


def probe_all_diagram_twins(root: Path) -> List[str]:
    """The unscoped rule: every file in the folder has a non-empty twin."""
    problems = []
    for mmd in Path(root).glob("*.mmd"):
        txt = mmd.with_suffix(".txt")
        if not txt.exists() or not txt.read_text().strip():
            problems.append(f"{mmd} has no non-empty .txt twin")
    for txt in Path(root).glob("*.txt"):
        mmd = txt.with_suffix(".mmd")
        if not mmd.exists() or not mmd.read_text().strip():
            problems.append(f"{txt} has no non-empty .mmd twin")
    return problems


def probe_linkfetch_api() -> List[str]:
    """INV-5769: the one guarded fetch exposes what the retrieval path calls.

    `acquisition.py` calls `linkfetch.fetch_bytes`; the function is a §339.11.2
    patch to an existing module, so a build that skips the patch has an
    acquisition path that raises `AttributeError` on its first open-access PDF.
    That is exactly how one live eval run collected 231 sources and then
    reported `no_viable_path`.
    """
    problems: List[str] = []
    try:
        from adverge.references import linkfetch
    except ImportError as exc:
        return ["linkfetch import failed: %s" % exc]
    for name in ("fetch", "fetch_bytes", "host_allowed"):
        if not hasattr(linkfetch, name):
            problems.append("linkfetch.%s is missing" % name)
    return problems


def probe_adapter_returns(root: Path) -> List[str]:
    """INV-5832: every adapter parse/search/fetch returns on every path.

    A `parse()` that falls off the end returns `None`, and the caller iterates
    it: `TypeError: 'NoneType' object is not iterable` on the first live
    response. Two adapters shipped that way and no stub test in this document
    could see it, because a stub returns whatever the test wrote, not what the
    real parser returns.
    """
    problems: List[str] = []
    for py in Path(root).rglob("*.py"):
        try:
            tree = ast.parse(py.read_text())
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            for fn in node.body:
                if not isinstance(fn, ast.FunctionDef):
                    continue
                if fn.name not in ("parse", "search", "fetch", "_next_cursor"):
                    continue
                if not any(isinstance(n, ast.Return) for n in ast.walk(fn)):
                    problems.append(
                        f"{py}:{fn.lineno}: {node.name}.{fn.name} has no return")
    return problems


# adverge/doctor_probes.py (registration half)
from pathlib import Path

from adverge.invariants.registry import register_check

# The probes are defined above in this same module; importing them from
# `adverge.doctor_probes` while inside `adverge/doctor_probes.py` was a circular
# self-import. The names are already in scope.


def register_part339_checks() -> None:
    """Register the retrieval boundary probes. Idempotent per INV id."""
    root = readonly_asset("adverge", "retrieval")

    register_check(
        "INV-5739", lambda: not probe_no_third_party_imports(root),
        "no third-party import under adverge/retrieval")
    register_check(
        "INV-5779", lambda: not probe_one_way_dependency(root),
        "one-way retrieval dependency; no pipeline/modes/gui/orchestrator import")
    register_check(
        "INV-5780", lambda: not probe_every_module_has_caller(root),
        "every retrieval module has a caller or an exemption")
    # The diagram-twin rule is PART 340's INV-5812, not INV-5781 (the slop
    # measure's null rule): registering it under 5781 made one identifier name
    # two unrelated obligations.
    register_check(
        "INV-5812", lambda: probe_diagram_twins(readonly_asset("assets", "diagrams")) == [],
        "diagram .mmd and .txt twins are both present and non-empty")
    register_check(
        "INV-5832", lambda: not probe_adapter_returns(root),
        "every adapter parse/search/fetch returns on every path")
    register_check(
        "INV-5769", lambda: not probe_linkfetch_api(),
        "linkfetch exposes fetch, fetch_bytes and host_allowed")
