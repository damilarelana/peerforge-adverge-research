"""PART 386 gate: Strata in the local pool and per-model context budgets."""
from __future__ import annotations

import hashlib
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
REPOS = ("peerforge-adverge-research", "peerforge-adverge-coding",
         "supervisor-prep", "job-search", "exam-prep/study-prep")


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 386 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_386_is_present_and_its_banner_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 386
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 386")
    heading = text.index("# PART 386 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 386") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 386; INV-6330..6343 (14)" in part
    assert "**Next free:** PART 387 · INV-6344 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6330, 6344)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_discovery_has_strata_and_the_context_contract():
    from adverge.routing import local_discovery

    engines = [row["engine"] for row in local_discovery.ENGINE_TARGETS]
    assert engines == ["ollama", "llamacpp", "vllm", "magnitude", "strata"]
    strata = local_discovery.ENGINE_TARGETS[-1]
    assert strata["base_url"] == "http://127.0.0.1:8080"
    assert strata["env"] == "STRATA_BASE_URL"
    assert strata["status_path"] == "/api/serving"
    source = (ROOT / "adverge/routing/local_discovery.py").read_text()
    for token in ("/api/models", "/v1/models", "contextMax", "n_ctx",
                  "model_contexts", "model installed or loaded"):
        assert token in source, token


def test_catalog_and_provider_client_carry_strata_context():
    from adverge.routing import provider_catalog

    rows = {row["id"]: row for row in provider_catalog.catalog_rows()}
    assert rows["strata"]["base_url"] == "http://127.0.0.1:8080/v1"
    assert rows["strata"]["key_required"] is False
    client = (ROOT / "adverge/routing/provider_client.py").read_text()
    store = (ROOT / "adverge/routing/provider_store.py").read_text()
    for token in ("contextMax", "meta", "n_ctx"):
        assert token in client, token
    for token in ("context_length", "contextMax", "max_context_length"):
        assert token in store, token


def test_the_runner_fits_each_phase_prompt_to_the_window():
    from adverge.runner import context_budget

    kept, facts = context_budget.fit_prompt("HEAD" + "x" * 20000 + "TAIL", 2048,
                                             reserve_tokens=256)
    assert facts["applied"] is True and facts["window"] == 2048
    assert "context-budget cut" in kept and kept.endswith("TAIL")
    record = {"models": [{"id": "m", "contextMax": 65536}]}
    assert context_budget.window_for_record(record, "m") == 65536
    engine = (ROOT / "adverge/runner/engine.py").read_text()
    budget = (ROOT / "adverge/runner/context_budget.py").read_text()
    for token in ("context_budget.window_for_record", "context_budget.fit_prompt",
                  "prompt_truncated"):
        assert token in engine, token
    for token in ("PEERFORGE_CONTEXT_WINDOW", "PEERFORGE_CONTEXT_TRUNCATED"):
        assert token in budget, token


def test_the_selector_is_identical_across_the_five_repositories():
    digests = set()
    for repo in REPOS:
        path = next((c for c in (SIBLINGS / repo / "development" / "code" / "scripts" / "local_engine_selection.py", SIBLINGS / repo / "scripts" / "local_engine_selection.py") if c.is_file()), SIBLINGS / repo / "development" / "code" / "scripts" / "local_engine_selection.py")
        assert path.is_file(), repo
        text = path.read_text(encoding="utf-8")
        assert '"engine": "strata"' in text, repo
        assert "context_window" in text, repo
        assert "8080" in text, repo
        digests.add(hashlib.sha256(path.read_bytes()).hexdigest())
    assert len(digests) == 1, digests


def test_each_sibling_tree_carries_the_strata_contract():
    coding = (_sibling("peerforge-adverge-coding", "adverge/routing/local_discovery.py")).read_text()
    assert '"strata"' in coding and "8080" in coding
    study = (_sibling("exam-prep/study-prep", "native_gui/model_discovery.py")).read_text()
    assert "8080" in study and "STRATA_BASE_URL" in study and "model_contexts" in study
    supervisor = (_sibling("supervisor-prep", "adverge/routing/provider_catalog.py")).read_text()
    assert '"id": "strata"' in supervisor
    job = (_sibling("job-search", "adverge/routing/provider_catalog.py")).read_text()
    assert '"id": "strata"' in job


def test_the_qa_record_and_release_version_are_present():
    qa = ROOT / "docs/qa/LOCAL_ENGINE_QA_2026-11-22.md"
    assert qa.is_file()
    text = qa.read_text(encoding="utf-8").lower()
    for token in ("api listening", "no model installed or loaded", "65536",
                  "context_window", "peerforge_context_window", "job-search",
                  "supervisor", "study", "coding"):
        assert token in text, token
    assert (ROOT / "docs/qa/images/2026-11-22-strata-local-engines.png").is_file()
    version = (ROOT / "adverge/retrieval/version.py").read_text(encoding="utf-8")
    current = re.search(r'VERSION = "(\d+)\.(\d+)\.(\d+)"', version)
    assert current, "version.py no longer names a version"
    assert tuple(int(part) for part in current.groups()) >= (9, 10, 29)
    window = (ROOT / "native-gui/window/tauri.conf.json").read_text(encoding="utf-8")
    assert '"version": "%s"' % ".".join(current.groups()) in window
