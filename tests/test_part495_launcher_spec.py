"""PART 495 structural gate: TUI-first launcher, desktop icons and packaging."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()
CHECKOUT = checkout_root()
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
PLAN = CHECKOUT / "design/specs/archive/tui-design-plan.md"


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 495 —")
    marker = "# END-SPEC ADDENDUM — PART 495"
    end = text.index(marker, start)
    return text[start:end + len(marker)]


def test_part_495_is_the_terminal_section_and_archive_is_byte_identical():
    text = _text()
    assert text.splitlines()[0].startswith(
        "# PEERFORGE ADVERGE v9.10 — CURRENT-STATE BUILD SPECIFICATION (PART 497 TERMINAL)")
    assert "# PART 495 — TUI-FIRST LAUNCHER" in text
    assert "# END-SPEC ADDENDUM — PART 495" in text
    headings = [int(n) for n in re.findall(r"^# PART (\d+)", text, re.M)]
    markers = [int(n) for n in re.findall(r"^# END-SPEC ADDENDUM — PART (\d+)", text, re.M)]
    assert max(headings) == max(markers) >= 495
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_part_495_allocation_cursor_and_invariants():
    part = _part()
    assert "**Identifier allocation:** PART 495; INV-6850..6857 (8); CHK-1849..1855 (7)." in part
    assert "> **Next free after PART 495:** PART 496; INV-6858; CHK-1856." in part
    assert "**Next free:** PART 496 · INV-6858 · CHK-1856." in part
    assert "V9.72 LIVE CURSOR" in part
    ids = re.findall(r"^\| (INV-\d+) \|", part, re.M)
    assert ids == ["INV-%d" % n for n in range(6850, 6858)], ids
    checks = re.findall(r"^\| (CHK-\d+) \|", part, re.M)
    assert checks == ["CHK-%d" % n for n in range(1849, 1856)], checks
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part


def test_part_495_states_launcher_desktop_and_lifecycle_contract():
    part = _part()
    for phrase in (
        "`research`", "`pf-research`", "`/usr/bin/peerforge`",
        "`/usr/bin/peerforge-adverge`", "`--tui`", "`--gui`", "`--web`",
        "`--serve`", "`--service URL`", "`--no-start`", "`--doctor`",
        "`--once`", "`--help`", "`--version`", "Non-TTY",
        "`GET /api/v3/deployment/status`", "`peerforge serve --headless`",
        "`service.lock`", "`service.pid`", "`service.log`",
        "never kills", "`research --doctor`", "no secret values",
        "`peerforge-adverge.desktop`", "`peerforge-adverge-tui.desktop`",
        "`Name=Research (GUI)`", "`Exec=research --gui`",
        "`Name=Research (TUI)`", "`Exec=research --tui`",
        "`Terminal=true`", "`TryExec=research`", "`Icon=utilities-terminal`",
        "`peerforge-adverge-guide.desktop`", "`update-desktop-database`",
        "`gtk-update-icon-cache`", "`tasks/<id>/context/orbital_memory.jsonl`",
        "flowchart LR", "sequenceDiagram",
    ):
        assert phrase in part, phrase


def test_design_plan_and_architecture_carry_launcher_icon_section_and_diagrams():
    plan = PLAN.read_text(encoding="utf-8")
    assert "## 11. Launcher, desktop icons and service lifecycle" in plan
    for phrase in ("research", "pf-research", "Research (GUI)", "Research (TUI)",
                   "Exec=research --gui", "Exec=research --tui", "TryExec=research",
                   "service.lock", "flowchart LR", "sequenceDiagram"):
        assert phrase in plan, phrase
    architecture = (ROOT / "docs/ARCHITECTURE.md").read_text(encoding="utf-8")
    assert "Launcher, desktop entries and service lifecycle (PART 495)" in architecture
    assert "peerforge/launcher.py" in architecture
    assert "flowchart LR" in architecture and "sequenceDiagram" in architecture
    assert "peerforge-adverge-tui.desktop" in architecture
    for rel, kind in (("docs/diagrams/launcher-flow.mmd", "flowchart LR"),
                      ("docs/diagrams/launcher-sequence.mmd", "sequenceDiagram")):
        path = ROOT / rel
        assert path.is_file(), rel
        assert kind in path.read_text(encoding="utf-8"), rel


def test_launcher_and_desktop_sources_exist_and_complete_copies_are_synced():
    for rel in ("peerforge/launcher.py", "packaging/deb/research",
                "packaging/deb/pf-research",
                "packaging/deb/peerforge-adverge.desktop",
                "packaging/deb/peerforge-adverge-tui.desktop"):
        assert (ROOT / rel).exists(), rel
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/spec/resync_complete.py"), "--check"],
        cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
