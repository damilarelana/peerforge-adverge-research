"""PART 387 gate: measured 8K Inkling load and mixed-window harness proof."""
from __future__ import annotations

import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/

def _sibling(repo: str, *parts: str) -> Path:
    """A path inside a sibling checkout, in whichever layout that repo uses.

    coding and study are four-root (``development/code/...``); job-search and
    supervisor-prep keep the application tree at their checkout root until their
    own migration lands. The first existing base wins, so the same read is
    correct in both and needs no revisit when they move.
    """
    base = SIBLINGS / repo
    app = base / "development" / "code"
    return (app if app.is_dir() else base).joinpath(*parts)

SIBLINGS = CHECKOUT.parent
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
PART_HEADING = re.compile(r"^# PART (\d+)\b", re.M)
INV_DEF = re.compile(r"^\|\s*(INV-\d+)\s*\|", re.M)


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 387 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_387_is_present_and_the_banner_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 387
    marker = text.index("# END-SPEC ADDENDUM — PART 387")
    heading = text.index("# PART 387 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 387") == 1
    assert "**Next free:** PART 388 · INV-6352 · CHK-1643." in text[heading:]


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 387; INV-6344..6351 (8)" in part
    assert "**Next free:** PART 388 · INV-6352 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6344, 6352)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_the_measured_load_and_mixed_window_evidence_are_present():
    qa = ROOT / "docs/qa/LOCAL_ENGINE_QA_2026-11-22.md"
    assert qa.is_file()
    text = qa.read_text(encoding="utf-8").lower()
    for token in ("inkling-2-mini-sq-10", "65536", "8192", "cuda",
                  "out of memory", "1000000", "peerforge_context_window"):
        assert token in text, token
    for name in ("2026-11-22-strata-inkling-8k.png",
                 "2026-11-22-strata-local-engines.png"):
        assert (ROOT / "docs/qa/images" / name).is_file(), name
    budget = (ROOT / "tests/test_part386_context_budget.py").read_text(encoding="utf-8")
    assert "test_local_8k_and_cloud_1m_harnesses" in budget
    assert '"context_window": 1000000' in budget


def test_post_use_labels_and_versions_are_current():
    page = (ROOT / "gui/frontend/settings-page.js").read_text(encoding="utf-8")
    assert "active.context_window" in page and "context not published" in page
    study = (_sibling("exam-prep/study-prep", "native_gui/views/settings.py")).read_text(
        encoding="utf-8")
    assert "context not published" in study and "known.get(model)" in study
    version = (ROOT / "adverge/retrieval/version.py").read_text(encoding="utf-8")
    current = re.search(r'VERSION = "(\d+)\.(\d+)\.(\d+)"', version)
    assert current, "version.py no longer names a version"
    assert tuple(int(part) for part in current.groups()) >= (9, 10, 30)
    window = (ROOT / "native-gui/window/tauri.conf.json").read_text(encoding="utf-8")
    assert '"version": "%s"' % ".".join(current.groups()) in window
