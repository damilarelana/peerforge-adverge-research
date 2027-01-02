"""Rocq4All checker auto-provisioner contract."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import rocq4all_provision as provision  # noqa: E402


def _checker(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\necho 'Rocq4All checker'\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def _pins(tmp_path: Path) -> Path:
    path = tmp_path / "pins.json"
    payload = json.loads(provision.DEFAULT_PINS.read_text(encoding="utf-8"))
    payload["dest"] = str(tmp_path / "dest")
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_shipped_pins_record_the_reproducible_build_inputs():
    pins = provision.load_pins(provision.DEFAULT_PINS)
    assert pins["source_commit"] == "5a7e2c017a41666c6ecc6e737de90dec853f730f"
    assert pins["rocq_commit"] == "1b6d91fb58ae9ffe1430252ff9dc96640a89e0eb"
    assert pins["equations_commit"] == "79c9c7757ef40c24aee1b5ef015b9eb603e0fcd7"
    assert (ROOT / pins["patch"]).is_file()


def test_install_and_check_seal_a_verified_checker(tmp_path, capsys):
    pins = _pins(tmp_path)
    checker = _checker(tmp_path / "source" / "pipeline" / "checker.exe")
    dest = tmp_path / "dest"
    assert provision.main(["--install", "--source", str(checker),
                           "--dest", str(dest), "--pins", str(pins)]) == 0
    assert (dest / provision.MANIFEST).is_file()
    assert (dest / provision.CHECKER).is_file()
    assert provision.main(["--check", "--dest", str(dest), "--pins", str(pins)]) == 0
    assert "READY" in capsys.readouterr().out


def test_check_detects_a_modified_checker(tmp_path, capsys):
    pins = _pins(tmp_path)
    checker = _checker(tmp_path / "source" / "pipeline" / "checker.exe")
    dest = tmp_path / "dest"
    assert provision.main(["--install", "--source", str(checker),
                           "--dest", str(dest), "--pins", str(pins)]) == 0
    (dest / provision.CHECKER).write_text("tampered\n", encoding="utf-8")
    assert provision.main(["--check", "--dest", str(dest), "--pins", str(pins)]) == 1
    assert "checksum" in capsys.readouterr().out


def test_units_auto_provision_and_enable_by_default():
    provision_unit = (ROOT / "packaging" / "systemd" /
                      "peerforge-rocq4all-provision.service").read_text(encoding="utf-8")
    service_unit = (ROOT / "packaging" / "systemd" /
                    "peerforge-rocq4all.service").read_text(encoding="utf-8")
    assert "--install --auto" in provision_unit
    assert "Before=peerforge-rocq4all.service" in provision_unit
    assert "Requires=peerforge-rocq4all-provision.service" in service_unit
    assert "ConditionPathExists=/opt/rocq4all/bin/rocq4all-checker" in service_unit
    assert "scripts/rocq4all_service.py" in service_unit
    builder = (ROOT / "scripts" / "build_deb.sh").read_text(encoding="utf-8")
    assert "peerforge-rocq4all-provision.service" in builder
