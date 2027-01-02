"""SpecDeck provisioner: pinned archive/Node/science installation without bundling."""
from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import tarfile
from pathlib import Path

import pytest

from scripts import specdeck_provision as provision


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_tar(path: Path, entries: dict[str, bytes], *, modes: dict[str, int] | None = None) -> None:
    modes = modes or {}
    with tarfile.open(path, "w:gz") as bundle:
        for name, data in entries.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = modes.get(name, 0o644)
            bundle.addfile(info, io.BytesIO(data))


def _fake_node(version: str = "v22.23.4") -> bytes:
    return ("#!/bin/sh\n"
            "if [ \"${1:-}\" = \"--version\" ]; then\n"
            "  echo '%s'\n"
            "  exit 0\n"
            "fi\n"
            "if [ \"${1:-}\" = \"-c\" ]; then exit 0; fi\n"
            "exec /usr/bin/python3 \"$@\"\n" % version).encode("utf-8")


def _fake_science() -> bytes:
    return b'''import json, os, pathlib, sys
args = sys.argv[1:]
command = args[-1] if args else "setup"
home = pathlib.Path(os.environ["SPECDECK_SCIENCE_HOME"])
slot = home / "environments" / "fp"
env = slot / "env-abc"
python = env / "environment" / "bin" / "python"
if command in ("setup", "repair"):
    python.parent.mkdir(parents=True, exist_ok=True)
    python.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
    python.chmod(0o755)
    (slot / "active.json").write_text(json.dumps({"directory": "env-abc", "fingerprint": "fp"}), encoding="utf-8")
    print(json.dumps({"status": "ready", "checks": "scientific", "pythonVersion": "3.12.15"}))
else:
    print(json.dumps({"status": "ready", "checks": "scientific", "pythonVersion": "3.12.15"}))
'''


def _fixture(tmp_path: Path):
    platform_token = provision._platform_token()
    node_archive = tmp_path / "node.tar.gz"
    archive_dir = "node-v22.23.4-%s" % platform_token
    _write_tar(node_archive, {
        "%s/bin/node" % archive_dir: _fake_node(),
        "%s/LICENSE" % archive_dir: b"Node license\n",
    }, modes={"%s/bin/node" % archive_dir: 0o755})
    node_sha = _sha(node_archive)

    plugin_files = {
        "plugin.json": json.dumps({"name": "specdeck", "version": "0.1.0",
                                   "license": "BSD-3-Clause",
                                   "repository": "https://github.com/oxpig/SpecDeck"}).encode(),
        "src/mcp-launch.mjs": b"// fake mcp\n",
        "runtime/node-releases.txt": ("22.23.4 %s %s tar.gz\n" % (platform_token, node_sha)).encode(),
        "scripts/science.mjs": _fake_science(),
        "skills/specdeck/SKILL.md": b"---\nname: specdeck\n---\n",
        "skills/setup/SKILL.md": b"---\nname: setup\n---\n",
    }
    source_files = {"SpecDeck-test/" + "plugins/specdeck/" + name: data
                    for name, data in plugin_files.items()}
    source_archive = tmp_path / "specdeck.tar.gz"
    _write_tar(source_archive, source_files)
    pins = {
        "schema": provision.PINS_SCHEMA,
        "source": "https://github.com/oxpig/SpecDeck",
        "commit": "test-commit",
        "plugin_version": "0.1.0",
        "license": "BSD-3-Clause",
        "archive_url": "https://example.invalid/specdeck.tar.gz",
        "archive_sha256": _sha(source_archive),
        "plugin_subdir": "plugins/specdeck",
        "dest": str(tmp_path / "specdeck"),
        "skills_dir": str(tmp_path / "skills"),
    }
    return pins, source_archive, node_archive


def test_extract_plugin_reads_only_the_pinned_subtree(tmp_path):
    pins, archive, _node = _fixture(tmp_path)
    destination = tmp_path / "plugin"
    provision._extract_plugin(archive, destination, pins["plugin_subdir"])
    assert (destination / "plugin.json").is_file()
    assert (destination / "src/mcp-launch.mjs").is_file()
    assert (destination / "skills/specdeck/SKILL.md").is_file()
    assert not (destination / "README.md").exists()


def test_extract_rejects_linked_members(tmp_path):
    archive = tmp_path / "bad.tar.gz"
    with tarfile.open(archive, "w:gz") as bundle:
        root = tarfile.TarInfo("SpecDeck-test/plugins/specdeck")
        root.type = tarfile.DIRTYPE
        bundle.addfile(root)
        link = tarfile.TarInfo("SpecDeck-test/plugins/specdeck/src")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        bundle.addfile(link)
    with pytest.raises(provision.ProvisionError, match="linked/device"):
        provision._extract_plugin(archive, tmp_path / "plugin", "plugins/specdeck")


def test_install_seals_manifest_wrappers_skills_and_check_passes(tmp_path):
    pins, archive, node_archive = _fixture(tmp_path)
    dest = Path(pins["dest"])
    rc = provision.install(dest, pins, source=archive, node_archive=node_archive,
                           skills_dir=Path(pins["skills_dir"]))
    assert rc == 0
    manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == provision.SCHEMA
    assert manifest["commit"] == "test-commit"
    assert manifest["node"]["version"] == "v22.23.4"
    assert manifest["science_runtime"]["status"] == "ready"
    assert (dest / "plugin/plugin.json").is_file()
    assert (dest / "bin/specdeck-mcp").is_file()
    assert (Path(pins["skills_dir"]) / "specdeck").is_symlink()
    assert (Path(pins["skills_dir"]) / "specdeck-setup").is_symlink()
    assert provision.check(dest, pins) == 0
    assert provision.check(dest, pins, deep=True) == 0
    # Idempotent repeat without --replace returns the existing sealed install.
    assert provision.install(dest, pins, source=archive, node_archive=node_archive,
                             skills_dir=Path(pins["skills_dir"])) == 0


def test_install_keeps_existing_system_installer_manifest_schema(tmp_path):
    pins, archive, node_archive = _fixture(tmp_path)
    dest = Path(pins["dest"])
    assert provision.install(dest, pins, source=archive, node_archive=node_archive,
                             skills_dir=Path(pins["skills_dir"])) == 0
    manifest_path = dest / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["schema"] = "specdeck-system-install/1"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert provision.install(dest, pins, source=archive, node_archive=node_archive,
                             skills_dir=Path(pins["skills_dir"])) == 0


def test_install_rejects_archive_checksum_mismatch(tmp_path):
    pins, archive, node_archive = _fixture(tmp_path)
    pins["archive_sha256"] = "0" * 64
    with pytest.raises(provision.ProvisionError, match="SHA-256 mismatch"):
        provision.install(Path(pins["dest"]), pins, source=archive, node_archive=node_archive)


def test_download_verifies_and_refuses_a_mismatch(tmp_path):
    source = tmp_path / "source.bin"
    source.write_bytes(b"payload")
    good = tmp_path / "good.bin"
    provision._download(source.as_uri(), good, hashlib.sha256(b"payload").hexdigest())
    assert good.read_bytes() == b"payload"
    bad = tmp_path / "bad.bin"
    with pytest.raises(provision.ProvisionError, match="SHA-256 mismatch"):
        provision._download(source.as_uri(), bad, "0" * 64)
    assert not bad.exists()


def test_pins_and_plan_are_offline_and_named():
    pins = provision.load_pins(provision.DEFAULT_PINS)
    assert pins["commit"] == "76a63f3b79c0f32a08b5cafc51bd7a3965582c32"
    assert pins["archive_sha256"] == "682e2a09b3e19a108da6304a1b685a707abc01fe2ef0d9371c01573086e9a6be"
    assert provision.main(["--pins", str(provision.DEFAULT_PINS), "--plan"]) == 0


def test_package_wires_provision_and_warm_service_units():
    root = Path(__file__).resolve().parents[1]
    postinst = (root / "packaging/deb/postinst").read_text(encoding="utf-8")
    prerm = (root / "packaging/deb/prerm").read_text(encoding="utf-8")
    builder = (root / "scripts/build_deb.sh").read_text(encoding="utf-8")
    provision_unit = (root / "packaging/systemd/peerforge-specdeck-provision.service").read_text(encoding="utf-8")
    service_unit = (root / "packaging/systemd/peerforge-specdeck.service").read_text(encoding="utf-8")
    assert "systemctl enable peerforge-specdeck-provision.service peerforge-specdeck.service" in postinst
    assert "systemctl start --no-block peerforge-specdeck-provision.service" in postinst
    assert "systemctl start --no-block peerforge-specdeck.service" in postinst
    assert '"$SPECDECK" "$SPECDECK_PROVISION"' in prerm
    assert "peerforge-specdeck-provision.service" in builder
    assert "peerforge-specdeck.service" in builder
    assert "ConditionPathExists=!/opt/specdeck/manifest.json" not in provision_unit
    assert "ConditionPathExists=/opt/specdeck/manifest.json" in service_unit
    assert "Environment=SPECDECK_SERVICE_STATE=/var/lib/peerforge-specdeck" in service_unit
    assert "ExecStart=/usr/bin/python3 /usr/lib/peerforge/scripts/specdeck_service.py --port 8797" in service_unit
    assert "scripts/specdeck_provision.py --install" in provision_unit
    assert "ExecStartPost=/usr/bin/systemctl start --no-block peerforge-specdeck.service" in provision_unit
    research_unit = (root / "packaging/deb/peerforge-adverge-research.service").read_text(encoding="utf-8")
    assert "Environment=SPECDECK_LIBRARY_HOME=/var/lib/peerforge-specdeck/library" in research_unit
