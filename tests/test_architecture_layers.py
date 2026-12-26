"""CHK-124..126 + CHK-154: layer test (PART 281 §281.13)."""

from __future__ import annotations

from pathlib import Path

from adverge.architecture.layer_test import check_layers
from adverge.doctor import cmd_doctor_cycles


def _repo(tmp_path, name, files, allow=()):
    root = tmp_path / name
    root.mkdir()
    for fname, text in files.items():
        target = root / fname
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    layers = ("version: '1'\nlayers:\n"
              "  - id: L1\n    packages: [pkg_lo]\n"
              "  - id: L2\n    packages: [pkg_hi]\n"
              "allowlist:\n")
    for src, tgt in allow:
        layers += "  - source: %s\n    target: %s\n" % (src, tgt)
    lp = root / "layers.yaml"
    lp.write_text(layers)
    return root, lp


def test_chk124_valid_repo_passes(tmp_path):
    root, lp = _repo(tmp_path, "p124", {"pkg_hi/a.py": "from pkg_lo import b",
                                        "pkg_lo/b.py": "X = 1"})
    passed, _ = check_layers(root, lp)
    assert passed is True


def test_chk125_direction_violation_fails(tmp_path):
    root, lp = _repo(tmp_path, "p125", {})
    (root / "pkg_lo").mkdir()
    (root / "pkg_hi").mkdir()
    (root / "pkg_lo" / "a.py").write_text("from pkg_hi import b")
    (root / "pkg_hi" / "b.py").write_text("X = 1")
    passed, violations = check_layers(root, lp)
    assert passed is False and violations != []


def test_chk126_allowlist_skips(tmp_path):
    root, lp = _repo(tmp_path, "p126", {}, allow=[("pkg_lo", "pkg_hi")])
    (root / "pkg_lo").mkdir()
    (root / "pkg_hi").mkdir()
    (root / "pkg_lo" / "a.py").write_text("from pkg_hi import b")
    (root / "pkg_hi" / "b.py").write_text("X = 1")
    passed, _ = check_layers(root, lp)
    assert passed is True


def test_chk154_cycles_exit_zero_on_dag(tmp_path):
    root = tmp_path / "p154"
    root.mkdir()
    (root / "a.py").write_text("X = 1")
    assert cmd_doctor_cycles(str(root)) == 0
