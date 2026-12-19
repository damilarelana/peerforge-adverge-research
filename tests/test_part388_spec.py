"""PART 388 gate: workflow-wide 8K local ceiling and other-engine audit."""
from __future__ import annotations

import json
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
    start = text.index("# PART 388 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_388_is_present_and_the_banner_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 388
    marker = text.index("# END-SPEC ADDENDUM — PART 388")
    heading = text.index("# PART 388 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 388") == 1
    assert "**Next free:** PART 389 · INV-6360 · CHK-1643." in text[heading:]


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 388; INV-6352..6359 (8)" in part
    assert "**Next free:** PART 389 · INV-6360 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6352, 6360)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_the_local_ceiling_is_enforced_in_code():
    selector = (ROOT / "scripts/local_engine_selection.py").read_text()
    discovery = (ROOT / "adverge/routing/local_discovery.py").read_text()
    budget = (ROOT / "adverge/runner/context_budget.py").read_text()
    client = (ROOT / "adverge/routing/provider_client.py").read_text()
    for source in (selector, discovery, budget, client):
        assert "LOCAL_CONTEXT_CEILING" in source
        assert "8192" in source
    assert "LOCAL_CONTEXT_UNKNOWN = 4096" in selector
    assert "context_assumed" in selector and "context_assumed" in discovery
    assert "max_model_len" in discovery and "max_model_len" in client


def test_local_provider_configs_carry_the_current_windows():
    study = json.loads((_sibling("exam-prep/study-prep", "config/llm_providers.json")).read_text())
    for name in ("ollama", "vllm", "llamacpp"):
        assert study["providers"][name]["context_window"] == 4096, name
    assert study["providers"]["strata"]["context_window"] == 32768
    assert study["providers"]["strata"]["truncation_limit"] == 24576
    job = (_sibling("job-search", "config/default.yaml")).read_text()
    for token in ('"minicpm5-2b:q4": 4096', '"lfm2.5-thinking:1.2b": 4096',
                  "default: 4096", '"qwen4-35b-a3b-compact": 32768'):
        assert token in job, token
    supervisor = (_sibling("supervisor-prep", "adverge/routing/config.yaml")).read_text()
    assert 'base_url: "http://127.0.0.1:8080/v1"' in supervisor
    assert "context_window: 32768" in supervisor


def test_structure_aware_handoff_and_measured_qa():
    budget = (ROOT / "tests/test_part386_context_budget.py").read_text()
    assert "test_a_buried_citation_survives_the_compaction" in budget
    assert "test_local_8k_and_cloud_1m_harnesses" in budget
    qa = ROOT / "docs/qa/LOCAL_ENGINE_QA_2026-11-22.md"
    text = qa.read_text(encoding="utf-8").lower()
    for token in ("8192", "4096", "context_assumed", "ornith-1.5:9b",
                  "99 mib", "max_model_len", "buried citation"):
        assert token in text, token
    assert (ROOT / "docs/qa/images/2026-11-22-strata-inkling-8k.png").is_file()


def test_release_version_is_current():
    version = (ROOT / "adverge/retrieval/version.py").read_text(encoding="utf-8")
    current = re.search(r'VERSION = "(\d+)\.(\d+)\.(\d+)"', version)
    assert current, "version.py no longer names a version"
    assert tuple(int(part) for part in current.groups()) >= (9, 10, 31)
    window = (ROOT / "native-gui/window/tauri.conf.json").read_text(encoding="utf-8")
    assert '"version": "%s"' % ".".join(current.groups()) in window
