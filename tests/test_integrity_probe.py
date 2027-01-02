"""CHK-98..101: pipeline wiring probe (PART 280 §280.13)."""

from __future__ import annotations

from pathlib import Path

from adverge.integrity.pipeline_wiring_probe import probe_directory

ON = {"verification": {"pipeline_probe": {"enabled": True}}}
OFF = {"verification": {"pipeline_probe": {"enabled": False}}}


def _case(tmp_path, text):
    root = tmp_path / "src"
    root.mkdir()
    (root / "m.py").write_text(text)
    return root


def test_chk98_detach_finding(tmp_path):
    root = _case(tmp_path, "import torch\nx = y.detach()\nprint(x)\n")
    assert any(f.rule_id == "wiring.detach_present" for f in probe_directory(root, ON).findings)


def test_chk99_holdout_finding(tmp_path):
    root = _case(tmp_path, 'DATA = "benchmark/holdout/train.csv"\nprint(DATA)\n')
    assert any(f.rule_id == "wiring.holdout_in_train" for f in probe_directory(root, ON).findings)


def test_chk100_disabled_passes(tmp_path):
    root = _case(tmp_path, "import torch\nx = y.detach()\nprint(x)\n")
    out = probe_directory(root, OFF)
    assert out.passed is True and out.findings == []


def test_chk101_enabled_failure_is_fail_closed(tmp_path):
    root = _case(tmp_path, "import torch\nx = y.detach()\nprint(x)\n")
    assert probe_directory(root, ON).passed is False
    # Verification-shell wiring (verification_suite.sh) is deferred: target absent.
    assert not Path("adverge/subsystems/verification_suite.sh").exists()
