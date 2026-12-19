"""The publish gate.

The four-root layout describes intent; only the git index decides what a fork
downloads. These tests pin the three classes the gate refuses, and pin that this
repository is clean right now.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "scripts" / "check_tracked_data.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_tracked_data", GATE)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(GATE), *args],
                          capture_output=True, text=True, cwd=ROOT)


def test_this_repository_is_clean() -> None:
    done = _cli("--quiet")
    assert done.returncode == 0, done.stdout + done.stderr


def test_an_operator_path_is_refused() -> None:
    gate = _load()
    findings = gate.scan_path("development/code/local/state.json")
    assert findings and "operator path" in findings[0]
    findings = gate.scan_path("development/code/misc/SoP.pdf")
    assert findings and "operator path" in findings[0]


def test_a_document_outside_docs_is_refused() -> None:
    gate = _load()
    assert gate.scan_path("development/code/prompts/letter.pdf")
    assert gate.scan_path("development/code/misc/CV.docx")


def test_a_generated_guide_is_allowed() -> None:
    gate = _load()
    assert gate.scan_path("docs/user-guide/user-guide.pdf") == []
    assert gate.scan_path("docs/user-guide/adverge.1") == []


def test_identity_in_tracked_text_is_refused(tmp_path, monkeypatch) -> None:
    gate = _load()
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    (tmp_path / "note.md").write_text("Contact Alice Smith about this.\n",
                                      encoding="utf-8")
    findings = gate.scan_content("note.md", {"Alice Smith"})
    assert findings and "local identity" in findings[0]


def test_a_host_path_inside_a_pdf_is_refused(tmp_path, monkeypatch) -> None:
    # A printed page keeps its links, so the document's bytes are checked even
    # though a text scan never sees them.
    gate = _load()
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    # The account is the running user, not a literal: a placeholder would be
    # allowed by the gate and the test would prove nothing.
    account = (os.environ.get("USER") or "buildbot").encode()
    (tmp_path / "guide.pdf").write_bytes(
        b"%PDF-1.4\n1 0 obj<</A<</S/Launch/F(/home/" + account
        + b"/project/x.html)>>>>\n")
    findings = gate.scan_document("guide.pdf")
    assert findings and "inside the document" in findings[0]


def test_a_placeholder_account_is_allowed(tmp_path, monkeypatch) -> None:
    gate = _load()
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    (tmp_path / "guide.md").write_text(
        "Put the store at /home/user/.config and /home/<user> too.\n",
        encoding="utf-8")
    assert gate.scan_content("guide.md", {"alice"}) == []


def test_no_tracked_gitlink_is_unresolvable():
    """A submodule entry a clone cannot resolve must not ship."""
    gate = _load()
    assert gate.scan_gitlinks() == []


def test_a_gitlink_without_a_gitmodules_entry_is_refused(monkeypatch):
    """The nested-checkout case: a gitlink with no `.gitmodules` entry.

    `development/code/Strata` was tracked exactly like this - a mode-160000
    entry whose pinned commit existed on no remote branch, so a clone got an
    empty directory and a dangling reference.
    """
    from types import SimpleNamespace

    gate = _load()
    monkeypatch.setattr(
        gate, "_git",
        lambda *a: SimpleNamespace(returncode=0,
                                   stdout="160000 a1f5b375 0\tdevelopment/code/Vendor\0"))
    found = gate.scan_gitlinks()
    assert found, "a gitlink with no .gitmodules must be refused"
    assert "gitlink" in found[0]


def test_the_publish_contract_names_the_corpus_layers():
    """The operator needs one place that says where data lives."""
    doc = (ROOT / "docs" / "PUBLISHING.md").read_text(encoding="utf-8")
    for needle in ("design/data/", "server/seeds", "production/", "releases/v"):
        assert needle in doc, f"PUBLISHING.md must name {needle}"
