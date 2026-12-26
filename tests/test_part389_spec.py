"""PART 389 gate: small local fallback roster and 4K exclusive-Strata policy."""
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
    start = text.index("# PART 389 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_389_is_terminal_and_the_banner_is_repointed():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 389
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    assert "# END-SPEC ADDENDUM — PART 390" in text
    marker = text.index("# END-SPEC ADDENDUM — PART 389")
    heading = text.index("# PART 389 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 389") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 389; INV-6360..6367 (8)" in part
    assert "**Next free:** PART 390 · INV-6368 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6360, 6368)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_the_small_model_roster_replaces_the_removed_models():
    job = (_sibling("job-search", "config/default.yaml")).read_text(encoding="utf-8")
    study = (_sibling("exam-prep/study-prep", "config/llm_providers.json")).read_text(encoding="utf-8")
    supervisor = (_sibling("supervisor-prep", "scripts/llm_provider.py")).read_text(encoding="utf-8")
    for source in (job, study):
        assert "minicpm5-2b:q4" in source
        assert "lfm2.5-thinking:1.2b" in source
    for source in (job, study, supervisor):
        assert "ornith-1.5:9b" not in source
        assert "ornith-1.5:35b" not in source
        assert "qwen2.5:1.5b-instruct" not in source
    assert '"minicpm5-2b:q4": 4096' in job
    assert '"lfm2.5-thinking:1.2b": 4096' in job


def test_strata_stays_manual_and_keeps_its_8k_window():
    job = (_sibling("job-search", "config/default.yaml")).read_text(encoding="utf-8")
    study = (_sibling("exam-prep/study-prep", "config/llm_providers.json")).read_text(encoding="utf-8")
    supervisor = (_sibling("supervisor-prep", "adverge/routing/config.yaml")).read_text(encoding="utf-8")
    assert '"qwen4-35b-a3b-compact": 32768' in job
    assert '"context_window": 32768' in study
    assert "context_window: 32768" in supervisor
    # It is a provider row, not one of the small fallback entries.
    assert job.index("minicpm5-2b:q4") < job.index("qwen4-35b-a3b-compact")


def test_the_measured_small_model_evidence_is_recorded():
    qa = ROOT / "docs/qa/LOCAL_ENGINE_QA_2026-11-22.md"
    text = qa.read_text(encoding="utf-8").lower()
    for token in ("minicpm5-2b", "lfm2.5-thinking:1.2b", "4096",
                  "get_weather", "json", "ornith-1.5:9b"):
        assert token in text, token
    assert (ROOT / "docs/qa/images/2026-11-22-local-models-4k.png").is_file()


def test_release_version_is_current():
    version = (ROOT / "adverge/retrieval/version.py").read_text(encoding="utf-8")
    assert 'VERSION = "9.10.118"' in version
    window = (ROOT / "native-gui/window/tauri.conf.json").read_text(encoding="utf-8")
    assert '"version": "9.10.118"' in window
