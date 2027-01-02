"""Pinned Playwright/Manim/Lean/Z3/cvc5 auto-provisioner contract."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import toolchain_provision as provision  # noqa: E402
from adverge import toolchain as runtime  # noqa: E402


def _unit_for_repo() -> tuple[str, str]:
    repo = ROOT.parent.parent.name
    table = {
        "peerforge-adverge-research": ("peerforge-research-tools-provision.service",
                                       "playwright,manim,lean,z3,cvc5"),
        "peerforge-adverge-coding": ("peerforge-coding-tools-provision.service",
                                     "playwright,manim,lean,z3,cvc5"),
        "job-search": ("peerforge-job-tools-provision.service",
                       "playwright,manim,lean,z3,cvc5"),
        "supervisor-prep": ("peerforge-supervisor-tools-provision.service",
                            "playwright,manim,lean,z3,cvc5"),
        "study-prep": ("peerforge-study-tools-provision.service",
                       "playwright,manim,lean,z3,cvc5"),
    }
    return table[repo]


def test_shipped_pins_are_versions_links_and_checksums():
    assert provision.PINS["playwright"]["version"] == "1.65.2"
    assert provision.PINS["playwright"]["browser_revision"] == "1255"
    assert provision.PINS["playwright"]["browser_url"].endswith(
        "/159.0.8154.6/linux64/chrome-linux64.zip")
    assert provision.PINS["manim"]["version"] == "0.22.1"
    assert provision.PINS["lean"]["version"] == "4.36.0"
    assert provision.PINS["lean"]["url"].startswith("https://github.com/leanprover/lean4/releases/")
    assert len(provision.PINS["lean"]["sha256"]) == 64
    assert provision.PINS["z3"]["version"] == "4.15.4.0"
    assert len(provision.PINS["z3"]["sha256"]) == 64
    assert provision.PINS["cvc5"]["version"] == "1.1.2"
    assert len(provision.PINS["cvc5"]["sha256"]) == 64


def test_download_verifies_sha_and_refuses_mismatch(tmp_path):
    source = tmp_path / "payload.bin"
    source.write_bytes(b"pinned payload")
    good_sha = hashlib.sha256(b"pinned payload").hexdigest()
    good = tmp_path / "good.bin"
    provision._download(source.as_uri(), good, good_sha)
    assert good.read_bytes() == b"pinned payload"
    bad = tmp_path / "bad.bin"
    with pytest.raises(provision.ProvisionError, match="SHA-256 mismatch"):
        provision._download(source.as_uri(), bad, "0" * 64)
    assert not bad.exists()


def test_plan_and_missing_check_are_offline_and_explicit(tmp_path, capsys):
    assert provision.main(["--plan", "--tools", "playwright"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["tools"]["playwright"]["version"] == "1.65.2"
    assert plan["tools"]["playwright"]["url"].endswith(".zip")
    assert provision.main(["--check", "--root", str(tmp_path / "missing"),
                          "--tools", "playwright"]) == 1
    check = json.loads(capsys.readouterr().out)
    assert check["ready"] is False
    assert check["missing"] == ["playwright"]


def test_runtime_helper_exposes_provisioned_browser_and_python(tmp_path, monkeypatch):
    tools = tmp_path / "tools"
    browsers = tools / "playwright-browsers"
    site = tools / "playwright" / "lib" / "python3.12" / "site-packages"
    browsers.mkdir(parents=True)
    site.mkdir(parents=True)
    monkeypatch.setenv("PEERFORGE_TOOLS_DIR", str(tools))
    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
    runtime.ensure_env()
    try:
        assert os.environ["PLAYWRIGHT_BROWSERS_PATH"] == str(browsers)
        assert str(site) in sys.path
    finally:
        if str(site) in sys.path:
            sys.path.remove(str(site))


def test_package_wires_default_enabled_provisioner_and_docs():
    unit_name, tools = _unit_for_repo()
    unit = (ROOT / "packaging" / "systemd" / unit_name).read_text(encoding="utf-8")
    assert "Type=oneshot" in unit
    assert "--install --tools %s" % tools in unit
    assert "WantedBy=multi-user.target" in unit
    builder_path = ROOT / "scripts" / "build_deb.sh"
    if not builder_path.exists():
        builder_path = ROOT / "packaging" / "build_deb.py"
    builder = builder_path.read_text(encoding="utf-8")
    assert unit_name in builder
    assert "libnss3" in builder or "libnss3" in (
        ROOT / "packaging" / "debian" / "control").read_text(encoding="utf-8")
    control = (ROOT / "packaging" / "debian" / "control")
    if control.exists():
        assert "libnss3" in control.read_text(encoding="utf-8")
    postinst = ROOT / "packaging" / "deb" / "postinst"
    if not postinst.exists():
        postinst = ROOT / "packaging" / "debian" / "postinst"
    if not postinst.exists():
        postinst = ROOT / "packaging" / "postinst"
    postinst_text = postinst.read_text(encoding="utf-8") if postinst.exists() else builder
    assert "systemctl enable" in postinst_text and unit_name in postinst_text
    assert "systemctl start --no-block" in postinst_text and unit_name in postinst_text
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Playwright" in readme and "1.65.2" in readme
    assert "System requirements" in readme
