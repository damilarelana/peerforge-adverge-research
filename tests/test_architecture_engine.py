"""The engine's module-scope import graph is acyclic, and the detector is honest.

Scope: ``adverge/`` only. ``scripts/``, ``tests/`` and the console trees are
entry points and fixtures, not the shipped engine graph; a cycle there belongs in
``OPEN_GAPS``, not in a build failure.

What counts as an edge: an import that executes when the module is imported.
``if TYPE_CHECKING:`` blocks never run, and a function-local import runs after
the module has finished initialising — which is the standard way to break a
cycle. Counting either makes every correct cycle-breaker a violation.

The detector is the repository's PART 281 implementation, extended with package
normalisation so ``from adverge.x import submodule`` resolves to the submodule
rather than to the package's ``__init__``.
"""

from __future__ import annotations

from pathlib import Path

from adverge.architecture.cycle_detector import (
    detect_cycles,
    format_report,
    scan_imports,
)


def _tree(tmp_path: Path, files: dict) -> Path:
    root = tmp_path / "pkg"
    root.mkdir()
    for name, text in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root


def test_a_module_scope_cycle_is_detected(tmp_path):
    root = _tree(tmp_path, {"a.py": "import b", "b.py": "import a"})
    report = detect_cycles(root)
    assert len(report.cycles) == 1
    assert sorted(report.cycles[0]) == ["a", "b"]


def test_a_self_loop_is_detected_in_a_bare_tree(tmp_path):
    root = _tree(tmp_path, {"a.py": "import a"})
    assert len(detect_cycles(root).cycles) == 1


def test_a_type_checking_cycle_is_ignored(tmp_path):
    root = _tree(tmp_path, {
        "a.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import b\n",
        "b.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import a\n",
    })
    assert detect_cycles(root).cycles == []


def test_a_deferred_import_is_not_a_cycle(tmp_path):
    root = _tree(tmp_path, {
        "a.py": "def later():\n    import b\n",
        "b.py": "import a\n",
    })
    assert detect_cycles(root).cycles == []


def test_a_package_import_of_its_own_submodule_is_not_a_self_loop(tmp_path):
    root = _tree(tmp_path, {
        "__init__.py": "from pkg import sub\n",
        "sub.py": "VALUE = 1\n",
    })
    report = detect_cycles(root, package_name="pkg")
    assert report.cycles == [], format_report(report)


def test_absolute_imports_resolve_against_the_package_root(tmp_path):
    root = _tree(tmp_path, {"a.py": "import pkg.b\n", "b.py": "import pkg.a\n"})
    report = detect_cycles(root, package_name="pkg")
    assert [sorted(cycle) for cycle in report.cycles] == [["a", "b"]]


def test_a_symbol_import_from_a_package_is_a_package_dependency(tmp_path):
    root = _tree(tmp_path, {"__init__.py": "VALUE = 1\n", "a.py": "from pkg import VALUE\n"})
    edges, _ = scan_imports(root, package_name="pkg")
    edge = next(edge for edge in edges if edge.source_module == "a")
    assert edge.target_module == ""


def test_the_report_is_deterministic(tmp_path):
    root = _tree(tmp_path, {"a.py": "import b", "b.py": "import a"})
    assert format_report(detect_cycles(root)) == format_report(detect_cycles(root))


def test_a_parse_error_is_reported_not_raised(tmp_path):
    root = _tree(tmp_path, {"a.py": "def broken(:\n"})
    assert detect_cycles(root).parse_errors


def test_the_engine_tree_is_acyclic():
    """The detector is run over this tree, not only over fixtures."""
    engine = Path(__file__).resolve().parents[1] / "adverge"
    report = detect_cycles(engine, package_name="adverge")
    assert report.parse_errors == [], report.parse_errors
    assert report.cycles == [], format_report(report)


def test_the_engine_scan_is_not_vacuous():
    """A detector that read no file would report no cycle and prove nothing."""
    engine = Path(__file__).resolve().parents[1] / "adverge"
    assert sum(1 for _ in engine.rglob("*.py")) > 20
