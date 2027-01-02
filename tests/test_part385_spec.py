"""PART 385 gate: pipeline spine, terminal log, scope review and citation pass."""
from __future__ import annotations

import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
PART_HEADING = re.compile(r"^# PART (\d+)\b", re.M)
INV_DEF = re.compile(r"^\|\s*(INV-\d+)\s*\|", re.M)
STAGE_IDS = (
    "prompt", "literature_review", "refutation", "evidence_assessment",
    "prompt_optimization", "synthesis", "verification", "report",
)


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 385 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_385_is_present_and_its_banner_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 385
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 385")
    heading = text.index("# PART 385 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 385") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 385; INV-6318..6329 (12)" in part
    assert "**Next free:** PART 386 · INV-6330 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6318, 6330)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_the_spine_is_the_eight_declared_stages():
    from adverge.retrieval import progress

    assert progress.STAGE_IDS == STAGE_IDS
    for stage in progress.STAGES:
        assert stage["label"] and stage["description"]
    assert progress.empty()["stages"][0]["status"] == "inactive"


def test_the_loop_records_every_stage_transition():
    loop = (ROOT / "adverge/retrieval/loop.py").read_text(encoding="utf-8")
    hook = (ROOT / "adverge/retrieval/pipeline_hook.py").read_text(encoding="utf-8")
    assert 'set_stage("literature_review")' in loop
    assert 'set_stage("refutation" if round_num == 3' in loop
    for stage in ("evidence_assessment", "prompt_optimization", "synthesis",
                  "verification"):
        assert 'set_stage("%s")' % stage in loop, stage
    assert 'set_stage("report")' in hook


def test_the_status_route_publishes_the_pipeline_derivation():
    route = (ROOT / "gui/backend/research_routes.py").read_text(encoding="utf-8")
    assert 'out["pipeline"] = research_progress.derive' in route
    assert 'research_progress.empty()' in route


def test_the_console_renders_the_spine_from_the_same_state_event():
    index = (ROOT / "gui/frontend/index.html").read_text(encoding="utf-8")
    js = (ROOT / "gui/frontend/pipeline.js").read_text(encoding="utf-8")
    assert 'data-role="pipeline"' in index
    assert '<script src="pipeline.js"></script>' in index
    assert 'document.addEventListener("pf:research-state", onState)' in js
    assert "aria-current" in js
    assert 'setAttribute("role", "log")' in js
    assert "view.selected" in js
    assert "research.pipeline.no_events" in js


def test_the_composer_exposes_effort_and_refreshes_the_pipeline_live():
    index = (ROOT / "gui/frontend/index.html").read_text(encoding="utf-8")
    composer = (ROOT / "gui/frontend/ask-composer.js").read_text(encoding="utf-8")
    assert 'id="pf-ask-depth" name="depth"' in index
    assert "AC mode" in index
    assert 'data-role="ask-model-route"' in index
    assert "if (TERMINAL.indexOf(phase) < 0) { refreshPanel(); }" in composer


def test_the_new_surfaces_keep_the_type_ramp_and_palette_tokens():
    style = (ROOT / "gui/frontend/style.css").read_text(encoding="utf-8")
    start = style.index("/* ── PART 385:")
    block = style[start:]
    assert not re.search(r"font-size:\s*\d", block)
    for token in ("var(--pf-fs-micro)", "var(--pf-fs-small)",
                  "var(--pf-warn)", "var(--pf-ok)", "var(--pf-alert)",
                  "var(--pf-muted)", "prefers-reduced-motion"):
        assert token in block, token
    assert "flex-wrap: wrap" in block


def test_the_scope_and_citation_artifacts_are_named_and_opt_in():
    optimizer = (ROOT / "adverge/retrieval/prompt_optimizer.py").read_text(encoding="utf-8")
    literature = (ROOT / "adverge/retrieval/literature.py").read_text(encoding="utf-8")
    config = (ROOT / "adverge/config.json").read_text(encoding="utf-8")
    assert 'ARTIFACT_NAME = "prompt_optimization.json"' in optimizer
    assert '"citation_graph": False' in literature
    assert '"citation_graph": true' in config
    assert '"citation_graph_max_papers": 2' in config


def test_the_qa_record_and_release_version_are_present():
    qa = ROOT / "docs/qa/PIPELINE_QA_2026-11-22.md"
    assert qa.is_file()
    text = qa.read_text(encoding="utf-8").lower()
    for token in ("stage filter", "terminal event logs", "font census",
                  "effort", "ac mode", "theme", "locale", "1365x768",
                  "900", "1920", "no console error"):
        assert token in text, token
    version = (ROOT / "adverge/retrieval/version.py").read_text(encoding="utf-8")
    current = re.search(r'VERSION = "(\d+)\.(\d+)\.(\d+)"', version)
    assert current, "version.py no longer names a version"
    assert tuple(int(part) for part in current.groups()) >= (9, 10, 28)
    window = (ROOT / "native-gui/window/tauri.conf.json").read_text(encoding="utf-8")
    assert '"version": "%s"' % ".".join(current.groups()) in window
