"""The system-broker runtime provisioner.

The provisioner downloads nothing: it copies trees the operator already trusts,
seals their hashes, and then tells the truth about what is still missing. The
tests build a fake pinned runtime and prove each of those four claims.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import autosim_provision as provision  # noqa: E402


def _write(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)
    return path


@pytest.fixture()
def source(tmp_path):
    root = tmp_path / "source"
    _write(root / "node" / "bin" / "node",
           '#!/bin/sh\n[ "$1" = "--version" ] && echo v22.3.0 && exit 0\necho 0.1.1\n')
    _write(root / "autosim" / "dist" / "cli" / "main.js", "// fake autosim\n")
    _write(root / "pi" / "agent" / "bin" / "pi",
           '#!/bin/sh\necho 1.8.0\n')
    _write(root / "python" / "bin" / "python",
           '#!/bin/sh\n[ "$1" = "--version" ] && echo "Python 3.12.3"\nexit 0\n')
    return root


@pytest.fixture()
def pins(tmp_path):
    path = tmp_path / "pins.json"
    path.write_text(json.dumps({
        "schema": provision.PINS_SCHEMA,
        "autosim": "0.1.1", "pi": "1.8.0", "node": ">=22",
        "agent": "",
        "dest": str(tmp_path / "runtime"),
        "state": str(tmp_path / "state"),
        "unit": "peerforge-autosim.service",
    }), encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def credential(tmp_path, monkeypatch):
    path = tmp_path / "auth.json"
    path.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("PEERFORGE_AUTOSIM_CREDENTIAL", str(path))
    return path


def _install(source, dest, pins_path, *extra):
    return provision.main(["--install", "--source", str(source), "--dest", str(dest),
                           "--pins", str(pins_path), *extra])


def test_the_shipped_pins_name_the_runtime_the_broker_may_run():
    pins = provision.load_pins(provision.DEFAULT_PINS)
    assert pins["schema"] == provision.PINS_SCHEMA
    assert pins["agent"] == ""
    assert pins["dest"] == "/opt/peerforge-autosim"
    assert pins["state"] == "/var/lib/peerforge-autosim"
    assert pins["unit"] == "peerforge-autosim.service"


def test_a_pins_file_with_the_wrong_schema_is_refused(tmp_path):
    bad = tmp_path / "pins.json"
    bad.write_text(json.dumps({"schema": "nope"}), encoding="utf-8")
    with pytest.raises(SystemExit):
        provision.load_pins(bad)


def test_an_unprovisioned_destination_is_not_ready(tmp_path, pins, capsys):
    missing = tmp_path / "nothing"
    assert provision.main(["--check", "--dest", str(missing), "--pins", str(pins)]) == 1
    assert "unprovisioned" in capsys.readouterr().out


def test_install_seals_a_manifest_and_check_passes(source, tmp_path, pins, capsys):
    dest = tmp_path / "runtime"
    assert _install(source, dest, pins) == 0
    manifest = json.loads((dest / provision.MANIFEST).read_text(encoding="utf-8"))
    assert manifest["schema"] == provision.SCHEMA
    assert manifest["versions"]["autosim"] == "0.1.1"
    assert manifest["versions"]["pi"] == "1.8.0"
    assert set(manifest["trees"]) == set(provision.TREES)
    assert (dest / "bin" / "autosim").is_file()
    assert "exec %s/node/bin/node" % dest in (dest / "bin" / "autosim").read_text()
    capsys.readouterr()
    assert provision.main(["--check", "--dest", str(dest), "--pins", str(pins)]) == 0
    out = capsys.readouterr().out
    assert "READY" in out
    assert "download" not in out.lower()


def test_check_reports_every_missing_piece_not_just_the_first(source, tmp_path, pins,
                                                              capsys):
    dest = tmp_path / "runtime"
    assert _install(source, dest, pins) == 0
    shutil.rmtree(dest / "pi")
    capsys.readouterr()
    assert provision.main(["--check", "--dest", str(dest), "--pins", str(pins)]) == 1
    out = capsys.readouterr().out
    assert "pi" in out and "missing tree" in out
    assert "python" in out and "data plane" in out


def test_verify_detects_a_modified_tree(source, tmp_path, pins, capsys):
    dest = tmp_path / "runtime"
    assert _install(source, dest, pins) == 0
    (dest / "pi" / "agent" / "bin" / "pi").write_text("#!/bin/sh\necho 9.9.9\n",
                                                      encoding="utf-8")
    assert provision.main(["--verify", "--dest", str(dest), "--pins", str(pins)]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_verify_passes_on_an_untouched_runtime(source, tmp_path, pins):
    dest = tmp_path / "runtime"
    assert _install(source, dest, pins) == 0
    assert provision.main(["--verify", "--dest", str(dest), "--pins", str(pins)]) == 0


def test_install_refuses_to_overwrite_without_replace(source, tmp_path, pins, capsys):
    dest = tmp_path / "runtime"
    assert _install(source, dest, pins) == 0
    assert _install(source, dest, pins) == 3
    assert "not empty" in capsys.readouterr().err
    assert _install(source, dest, pins, "--replace") == 0


def test_install_refuses_a_source_that_is_missing_a_tree(source, tmp_path, pins):
    shutil.rmtree(source / "python")
    assert _install(source, tmp_path / "runtime", pins) == 2


def test_the_plan_names_the_assembly_and_no_downloader(pins, tmp_path, capsys):
    assert provision.main(["--plan", "--dest", str(tmp_path / "runtime"),
                           "--pins", str(pins)]) == 0
    out = capsys.readouterr().out
    assert "downloads and verifies" in out
    assert "--install --source" in out
    assert "--install --auto" in out
    assert "systemctl enable --now peerforge-autosim.service" in out
    assert "pip install" not in out and "npm install" not in out


def test_exactly_one_action_is_required(pins):
    with pytest.raises(SystemExit):
        provision.main(["--check", "--verify", "--pins", str(pins)])


def test_the_installed_unit_is_enabled_and_auto_provisioned(pins):
    unit = (ROOT / "packaging" / "systemd" / "peerforge-autosim.service").read_text(
        encoding="utf-8")
    assert "ConditionPathExists=/opt/peerforge-autosim/MANIFEST.json" in unit
    assert "Requires=peerforge-autosim-provision.service" in unit
    assert "User=peerforge" in unit
    assert "StateDirectory=peerforge-autosim" in unit
    assert "AUTOSIM_EVAL_PYTHON=/opt/peerforge-autosim/python/bin/python" in unit
    assert "PI_CODING_AGENT_DIR=/var/lib/peerforge-autosim/pi-agent" in unit
    # These two directives make bubblewrap's proc mount fail (measured).
    assert not any(line.strip().startswith(("ProtectKernelTunables=", "ProtectHostname="))
                   for line in unit.splitlines())
    assert "/var/lib/peerforge/autosim/apps" in unit
    assert "/opt/peerforge-autosim/pi/bin" in unit.split("Environment=PATH=")[1].split("\n")[0]
    directives = [line.strip() for line in unit.splitlines()
                  if line.strip() and not line.strip().startswith("#")]
    assert not any(line.startswith("RestrictNamespaces=") for line in directives)
    assert "WantedBy=multi-user.target" in unit
    postinst = (ROOT / "packaging" / "deb" / "postinst").read_text(encoding="utf-8")
    assert "peerforge-autosim-provision.service" in postinst
    assert "peerforge-autosim.service" in postinst
    assert "peerforge-rocq4all-provision.service" in postinst


def test_the_key_may_live_in_the_service_env_file(source, tmp_path, pins, monkeypatch,
                                                 capsys):
    """No auth.json is required when the sanctioned env file carries the key."""
    dest = tmp_path / "runtime"
    assert _install(source, dest, pins) == 0
    monkeypatch.delenv("PEERFORGE_AUTOSIM_CREDENTIAL", raising=False)
    monkeypatch.setenv("PEERFORGE_AUTOSIM_CREDENTIAL", str(tmp_path / "absent.json"))
    env_file = tmp_path / "secrets.env"
    env_file.write_text("# keys\nDEEPSEEK_API_KEY=sk-test\n", encoding="utf-8")
    monkeypatch.setenv("PEERFORGE_AUTOSIM_KEY_FILE", str(env_file))
    capsys.readouterr()
    assert provision.main(["--check", "--dest", str(dest), "--pins", str(pins)]) == 0
    assert "DEEPSEEK_API_KEY" in capsys.readouterr().out


def test_auto_pins_are_complete_and_auto_source_is_wired():
    pins = provision.load_pins(provision.DEFAULT_PINS)
    for field in ("node_url", "node_sha256", "autosim_tarball_url",
                  "autosim_tarball_sha256", "pi_tarball_url", "pi_tarball_sha256"):
        assert pins[field]
    unit = (ROOT / "packaging" / "systemd" /
            "peerforge-autosim-provision.service").read_text(encoding="utf-8")
    assert "--install --auto" in unit
    assert "Before=peerforge-autosim.service" in unit
