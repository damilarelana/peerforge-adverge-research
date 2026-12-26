"""R-06: mermaid render plumbing (fake-mmdc end-to-end + skip paths)."""
from __future__ import annotations

import json
import stat
from pathlib import Path

import tools.spec.render_mermaid as R


def _mini(tmp_path):
    spec = tmp_path / "mini.md"
    spec.write_text(
        "# t\n```mermaid\nflowchart TB\n  A-->B\n```\n"
        "```mermaid\nsubgraph Frag\n  X-->Y\n```\n",
        encoding="utf-8")
    return spec


def test_extract_and_classify(tmp_path):
    blocks = R.extract(_mini(tmp_path))
    assert len(blocks) == 2
    assert R.classify(blocks[0][1]) == "headed"
    assert R.classify(blocks[1][1]) == "fragment"


def test_missing_mmdc_skips(tmp_path, monkeypatch):
    monkeypatch.setattr(R.shutil, "which", lambda *_a, **_k: None)
    rep = R.render(_mini(tmp_path), tmp_path / "out")
    assert rep["status"] == "skipped" and rep["rendered"] == 0


def test_fake_mmdc_renders_and_skips_allowlisted(tmp_path):
    fake = tmp_path / "mmdc"
    fake.write_text("#!/bin/sh\ncp \"$2\" \"$4\"\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    allow = tmp_path / "allow.json"
    frag_body = "subgraph Frag\n  X-->Y"
    allow.write_text(json.dumps({"fragments": {R._sha(frag_body): {"reason": "t"}}}))
    import tools.spec.render_mermaid as RR
    orig = RR.ALLOWLIST
    RR.ALLOWLIST = allow
    try:
        rep = RR.render(_mini(tmp_path), tmp_path / "out", str(fake))
    finally:
        RR.ALLOWLIST = orig
    assert rep["status"] == "ok", rep
    assert rep["rendered"] == 1 and len(rep["skipped"]) == 1 and rep["failed"] == []


def test_unallowlisted_fragment_fails(tmp_path):
    fake = tmp_path / "mmdc"
    fake.write_text("#!/bin/sh\ncp \"$2\" \"$4\"\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    import tools.spec.render_mermaid as RR
    orig = RR.ALLOWLIST
    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"fragments": {}}))
    RR.ALLOWLIST = empty
    try:
        rep = RR.render(_mini(tmp_path), tmp_path / "out", str(fake))
    finally:
        RR.ALLOWLIST = orig
    assert rep["status"] == "failed" and len(rep["failed"]) == 1


def test_real_spec_allowlist_covers_fragments():
    allow = json.loads((Path(R.__file__).parent / "diagram_allowlist.json").read_text())
    assert len(allow.get("fragments", {})) >= 1
