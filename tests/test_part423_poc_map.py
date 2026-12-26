"""Gate for PART 423: the POC/evidence map is checked against the tree.

`docs/POC_MAP.md` is the register for `design/specs/audits/*_refimpl/`. It was
typed by hand and read by nobody, so it drifted: PART 414 and PART 422 shipped
trees the map did not name, and its version line said 9.10.15 while the tree was
at 9.10.35. The audit in `scripts/poc_map_audit.py` now reads both sides.

The negative direction matters as much as the shipped pass: an unmapped tree, a
map row whose tree is gone, a kind outside H/F/M, a terminal-Part disagreement
and a product import of an evidence tree each have a test.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
AUDIT = ROOT / "development" / "code" / "scripts" / "poc_map_audit.py"

MAP = """# POC map

Status: verified against the tree at version 9.10.35 (terminal PART {terminal}).

| Evidence tree | Kind | Contents | Product owner | Test |
| --- | --- | --- | --- | --- |
| `design/specs/audits/part900_refimpl/` | H | `test_x.py` | `adverge/x.py` | harness |
"""

TIP = """# Spec tip

| what | value |
| --- | --- |
| terminal Part | **{terminal}** |
| next free Part | {nxt} |
"""


def _module():
    spec = importlib.util.spec_from_file_location("poc_map_audit", AUDIT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tree(root: Path, name: str, harness: str = "test_x.py") -> Path:
    tree = root / "design" / "specs" / "audits" / name
    tree.mkdir(parents=True)
    (tree / harness).write_text("print('evidence')\n", encoding="utf-8")
    return tree


def _root(tmp_path: Path, terminal: int = 423) -> Path:
    root = tmp_path / "repo"
    (root / "development" / "code" / "docs").mkdir(parents=True)
    (root / "development" / "code" / "docs" / "POC_MAP.md").write_text(
        MAP.format(terminal=terminal), encoding="utf-8")
    (root / "development" / "code" / "docs" / "SPEC_TIP.md").write_text(
        TIP.format(terminal=terminal, nxt=terminal + 1), encoding="utf-8")
    _tree(root, "part900_refimpl")
    return root


def _findings(report):
    return {row["check"] for row in report["findings"]}


def test_the_shipped_map_is_complete_in_both_directions():
    proc = subprocess.run([sys.executable, str(AUDIT), "--json"],
                          cwd=ROOT, capture_output=True, text=True, timeout=120)
    report = json.loads(proc.stdout)
    assert proc.returncode == 0, report
    assert report["ok"] is True
    assert report["rows"] == report["trees"] > 0, report


def test_an_unmapped_tree_is_a_finding(tmp_path):
    root = _root(tmp_path)
    _tree(root, "part901_refimpl")
    report = _module().check(root)
    assert report["ok"] is False
    assert "map.unmapped_tree" in _findings(report)


def test_a_named_tree_that_is_absent_is_a_finding(tmp_path):
    root = _root(tmp_path)
    (root / "design" / "specs" / "audits" / "part900_refimpl" / "test_x.py").unlink()
    (root / "design" / "specs" / "audits" / "part900_refimpl").rmdir()
    report = _module().check(root)
    assert report["ok"] is False
    assert "map.missing_tree" in _findings(report)


def test_a_kind_outside_the_three_is_a_finding(tmp_path):
    root = _root(tmp_path)
    path = root / "development" / "code" / "docs" / "POC_MAP.md"
    path.write_text(path.read_text(encoding="utf-8").replace(
        "| H |", "| Z |"), encoding="utf-8")
    report = _module().check(root)
    assert report["ok"] is False
    assert "map.kind" in _findings(report)


def test_a_tree_without_a_harness_is_a_finding(tmp_path):
    root = _root(tmp_path)
    tree = root / "design" / "specs" / "audits" / "part900_refimpl"
    (tree / "test_x.py").unlink()
    (tree / "notes.txt").write_text("not a harness\n", encoding="utf-8")
    report = _module().check(root)
    assert report["ok"] is False
    assert "map.no_harness" in _findings(report)


def test_the_terminal_part_must_agree_with_the_spec_tip(tmp_path):
    root = _root(tmp_path)
    (root / "development" / "code" / "docs" / "SPEC_TIP.md").write_text(
        TIP.format(terminal=999, nxt=1000), encoding="utf-8")
    report = _module().check(root)
    assert report["ok"] is False
    assert "map.terminal_disagrees" in _findings(report)


def test_a_product_import_of_an_evidence_tree_is_a_finding(tmp_path):
    root = _root(tmp_path)
    package = root / "development" / "code" / "adverge"
    package.mkdir()
    (package / "x.py").write_text(
        "from design.specs.audits.part900_refimpl import test_x\n",
        encoding="utf-8")
    report = _module().check(root)
    assert report["ok"] is False
    assert "map.product_import" in _findings(report)
