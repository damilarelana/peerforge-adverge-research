"""PART 394 gate: human-gold benchmark, support guard, reserve, discovery, signature."""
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
    start = text.index("# PART 394 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_394_is_terminal_and_its_marker_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 394
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 394")
    heading = text.index("# PART 394 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 394") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 394; INV-6429..6450 (22)" in part
    assert "**Next free:** PART 395 · INV-6451 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6429, 6451)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_the_external_fixture_is_human_gold_and_stratified():
    path = ROOT / "tests/fixtures/synthesis_entailment_external.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    assert len(rows) == 300
    assert sum(row["label"] for row in rows) == 100
    assert all(row["split"] == "external" for row in rows)
    assert all(str(row["provenance"]).startswith("multinli:") for row in rows)
    assert all(row["note"].startswith("multinli majority label:") for row in rows)


def test_the_support_guard_and_the_worst_case_reserve_are_shipped():
    ent = (ROOT / "adverge/retrieval/entailment.py").read_text(encoding="utf-8")
    for token in ("require_support", "no_support_span", "_unverified_numbers",
                  "unverified_number", "_support_ok"):
        assert token in ent, token
    config = json.loads((ROOT / "adverge/config.json").read_text())
    block = config["retrieval"]["synthesis"]
    assert block["entailment"]["require_support"] is True
    assert block["entailment"]["min_support_chars"] == 12
    assert block["max_input_tokens"] == 6000
    assert block["pricing"]["max_cost_usd_per_call"] is None
    loop = (ROOT / "adverge/retrieval/loop.py").read_text(encoding="utf-8")
    for token in ("max_input_tokens", "_actual_synthesis_usd",
                  "overage_usd", "actual_usd"):
        assert token in loop, token


def test_the_lease_discovery_and_signature_are_shipped():
    lease = (ROOT / "scripts/gpu_lease.py").read_text(encoding="utf-8")
    for token in ("def _pid_alive(", "def _agent_urls(", "URL_IN_TEXT",
                  "def _urls_from_records(", "def _probe_endpoint(",
                  "max_hosts"):
        assert token in lease, token
    artefact = (ROOT / "scripts/shared_artefact.py").read_text(encoding="utf-8")
    for token in ("def sign_archive(", "def verify_signature(",
                  "def write_registry(", "def read_registry(",
                  "Ed25519PrivateKey"):
        assert token in artefact, token
    assert (ROOT / "config/shared_signing.pub").is_file()
    registry = json.loads((CHECKOUT / "releases/shared/registry.json").read_text())
    entry = registry["artefacts"]["9.10.33"]
    assert entry["sha256"] and entry["signature"]


def test_the_live_mode_reports_are_complete():
    expected = {"job-search": 6, "supervisor-prep": 7,
                "exam-prep/study-prep": 4}
    for repo, count in expected.items():
        candidate = SIBLINGS / repo / "docs/qa/LIVE_MODES_2026-11-23.json"
        if not candidate.exists():
            candidate = SIBLINGS / repo / "development/code/docs/qa/LIVE_MODES_2026-11-23.json"
        if not candidate.exists():
            candidate = SIBLINGS / repo / "design/specs/legacy/LIVE_MODES_2026-11-23.json"
        report = candidate
        data = json.loads(report.read_text(encoding="utf-8"))
        assert data["summary"] == {"passed": count, "total": count}
    assert (ROOT / "docs/qa/LIVE_SEQ_2026-11-23.md").is_file()


def test_the_test_map_names_the_gate_file():
    part = _part()
    assert "tests/test_part394_spec.py" in part
    assert "tests/test_shared_artefact.py" in part
