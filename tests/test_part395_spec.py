"""PART 395 gate: two judges, span relevance, hard ceiling, key registry."""
from __future__ import annotations

import json
import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
SIBLINGS = CHECKOUT.parent
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
PART_HEADING = re.compile(r"^# PART (\d+)\b", re.M)
INV_DEF = re.compile(r"^\|\s*(INV-\d+)\s*\|", re.M)


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 395 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_395_is_terminal_and_its_marker_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 395
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 395")
    heading = text.index("# PART 395 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 395") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 395; INV-6451..6472 (22)" in part
    assert "**Next free:** PART 396 · INV-6473 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6451, 6473)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_two_judges_and_span_relevance_are_shipped():
    src = (ROOT / "adverge/retrieval/entailment.py").read_text(encoding="utf-8")
    for token in ("LENIENT_SYSTEM", "build_lenient_prompt", "lenient_kept",
                  "_span_overlap", "support_irrelevant", "second_opinion"):
        assert token in src, token
    config = json.loads((ROOT / "adverge/config.json").read_text())
    ent = config["retrieval"]["synthesis"]["entailment"]
    assert ent["second_opinion"] is True
    assert ent["span_overlap_min"] == 0.25


def test_the_hard_ceiling_and_the_plan_are_shipped():
    session = (ROOT / "adverge/retrieval/session.py").read_text(encoding="utf-8")
    assert "strict: bool = False" in session
    assert "if strict and (want_requests > free_requests" in session
    loop = (ROOT / "adverge/retrieval/loop.py").read_text(encoding="utf-8")
    assert "strict=True" in loop
    assert 'session.state["synthesis_suppressed"] = "budget"' in loop
    plan = json.loads((ROOT / "config/gpu_discovery.json").read_text())
    assert plan["auto_write"] is False
    assert plan["ports"] == [11434, 8000, 8081, 8080, 10100]
    lease = (ROOT / "scripts/gpu_lease.py").read_text(encoding="utf-8")
    assert "auto_write" in lease and "--plan" in lease


def test_the_key_registry_and_rotation_are_shipped():
    artefact = (ROOT / "scripts/shared_artefact.py").read_text(encoding="utf-8")
    for token in ("def verify_with_keys(", "def rotation_record(",
                  "def revoke_key(", "keygen", "revoke"):
        assert token in artefact, token
    keys = json.loads((ROOT / "config/shared_signing_keys.json").read_text())
    assert keys["keys"][0]["key_id"] == "pf-2026-11-23"
    assert keys["keys"][0]["status"] == "active"
    signature = (CHECKOUT / "releases/shared/peerforge-shared-9.10.33.tar.gz.sig").read_text()
    assert signature.startswith("pf-2026-11-23:")


def test_the_full_external_run_and_live_pipelines_are_recorded():
    doc = (ROOT / "docs/qa/ENTAILMENT_EXTERNAL_2026-11-23.md").read_text()
    assert "0.9688" in doc and "0.9118" in doc
    expected = {"job-search": (6, 6), "supervisor-prep": (7, 7),
                "exam-prep/study-prep": (6, 6)}
    for repo, (returned, total) in expected.items():
        candidate = SIBLINGS / repo / "docs/qa/LIVE_PIPELINES_2026-11-23.json"
        if not candidate.exists():
            candidate = SIBLINGS / repo / "development/code/docs/qa/LIVE_PIPELINES_2026-11-23.json"
        if not candidate.exists():
            candidate = SIBLINGS / repo / "design/specs/legacy/LIVE_PIPELINES_2026-11-23.json"
        report = json.loads(candidate.read_text())
        assert report["summary"]["returned"] == returned
        assert report["summary"]["total"] == total


def test_the_test_map_names_the_gate_file():
    part = _part()
    assert "tests/test_part395_spec.py" in part
    assert "tests/test_synthesis_entailment.py" in part
