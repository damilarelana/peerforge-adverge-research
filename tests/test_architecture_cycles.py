"""CHK-118..123 + CHK-151: cycle detector (PART 281 §281.13)."""

from __future__ import annotations

from pathlib import Path

from adverge.architecture.cycle_detector import detect_cycles, format_report
from adverge.architecture.layer_test import check_layers


def _pkg(tmp_path, name, files):
    root = tmp_path / name
    root.mkdir()
    for fname, text in files.items():
        (root / fname).write_text(text)
    return root


def test_chk118_real(tmp_path):
    root = _pkg(tmp_path, "p118", {"a.py": "import b", "b.py": "import a"})
    report = detect_cycles(root)
    assert len(report.cycles) == 1 and sorted(report.cycles[0]) == ["a", "b"]


def test_chk119_self_loop(tmp_path):
    root = _pkg(tmp_path, "p119", {"a.py": "import a"})
    assert len(detect_cycles(root).cycles) == 1


def test_chk120_dag_clean(tmp_path):
    root = _pkg(tmp_path, "p120", {"a.py": "import b", "b.py": "x = 1"})
    report = detect_cycles(root)
    assert report.cycles == [] and report.parse_errors == []


def test_chk121_type_checking_ignored(tmp_path):
    root = _pkg(tmp_path, "p121", {
        "a.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import b\n",
        "b.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import a\n"})
    assert detect_cycles(root).cycles == []


def test_chk122_parse_errors(tmp_path):
    root = _pkg(tmp_path, "p122", {"a.py": "def broken(:\n"})
    assert detect_cycles(root).parse_errors != []


def test_chk123_deterministic(tmp_path):
    root = _pkg(tmp_path, "p123", {"a.py": "import b", "b.py": "import a"})
    assert format_report(detect_cycles(root)) == format_report(detect_cycles(root))


def test_chk151_integrity_leaf_clean():
    from adverge.architecture.layer_test import _load_layers
    layers = _load_layers(Path("adverge/architecture/layers.yaml"))
    passed, violations = check_layers(Path("adverge"), Path("adverge/architecture/layers.yaml"))
    mine = [v for v in violations if "adverge.integrity" in v and "adverge.orchestrator" not in v]
    assert mine == [], mine
    assert layers  # declaration loads
