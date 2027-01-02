"""PART 384 gate: Strata-derived dark palette, responsive console, font audit."""
from __future__ import annotations

import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
THEME = ROOT / "gui/frontend/theme.css"
STYLE = ROOT / "gui/frontend/style.css"
PART_HEADING = re.compile(r"^# PART (\d+)\b", re.M)
INV_DEF = re.compile(r"^\|\s*(INV-\d+)\s*\|", re.M)


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 384 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_384_is_present_and_its_banner_is_before_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 384
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 384")
    heading = text.index("# PART 384 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 384") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 384; INV-6310..6317 (8)" in part
    assert "**Next free:** PART 385 · INV-6318 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6310, 6318)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_dark_palette_tokens_are_the_neutral_graphite_ones():
    theme = THEME.read_text(encoding="utf-8")
    style = STYLE.read_text(encoding="utf-8")
    for value in ("#0f1115", "#15181e", "#1b2027", "#2b333f", "#6b9df6", "#4f83e6"):
        assert value in theme, value
        assert value in style, value
    for old in ("#1e1e24", "#282834", "#8be9fd", "#0e1113", "#161a1d",
                "#0b1421", "#0f1826", "#172131", "#293548", "#38bdf8", "#0ea5e9"):
        assert old not in theme and old not in style, old
    assert "--pf-shadow-card" in theme and "var(--pf-shadow-card)" in theme
    badge = (ROOT / "gui/frontend/calibration-badge.js").read_text()
    assert "var(--pf-warn" in badge and "var(--pf-ok" in badge


def test_light_theme_remains_the_light_theme():
    theme = THEME.read_text(encoding="utf-8")
    assert "--pf-bg: #f4f4f7" in theme
    assert "--pf-accent: #0a63bd" in theme


def test_responsive_rules_exist_and_the_qa_record_is_present():
    theme = THEME.read_text(encoding="utf-8")
    style = STYLE.read_text(encoding="utf-8")
    assert "@media (max-width: 1100px)" in theme
    assert "@media (max-width: 760px)" in theme
    assert "@media (max-width: 1100px)" in style
    qa = ROOT / "docs/qa/THEME_QA_2026-11-22.md"
    assert qa.is_file()
    text = qa.read_text(encoding="utf-8")
    for token in ("3/3 engines available", "9.5", "12.5", "Escape", "overflow",
                  "Workflow uses", "dark → light → auto"):
        assert token in text, token
