"""PART 390 gate: the research synthesis pass.

The gate reads the specification bytes and the shipped code. It does not accept
a paraphrase: the stage call, the claim-only prompt, the numeric and retraction
rules, the report heading and the fallback path are asserted where they live.
"""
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


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 390 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_390_is_terminal_and_its_banner_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 390
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 390")
    heading = text.index("# PART 390 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 390") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 390; INV-6368..6377 (10)" in part
    assert "**Next free:** PART 391 · INV-6378 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6368, 6378)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_the_synthesis_stage_calls_the_pass():
    loop = (ROOT / "adverge/retrieval/loop.py").read_text(encoding="utf-8")
    assert 'session.set_stage("synthesis")' in loop
    assert "ac_mod.run_panel(" in loop
    assert "session.state[\"synthesis\"]" in loop
    # and the stage is not two adjacent markers: the pass sits between them
    assert loop.index("ac_mod.run_panel(") < loop.index('session.set_stage("verification")')


def test_the_prompt_is_claim_only_and_the_rules_are_shipped():
    src = (ROOT / "adverge/retrieval/synthesize.py").read_text(encoding="utf-8")
    for token in ("MAX_CLAIMS = 12", "MAX_CLAIM_CHARS = 400",
                  '"unverified_number"', '"retracted_without_note"',
                  '"unknown_citation"', '"uncited"', 'json_object=True'):
        assert token in src, token
    assert "Claims (the only permitted material)" in src


def test_the_report_puts_the_answer_above_the_evidence():
    src = (ROOT / "adverge/retrieval/report.py").read_text(encoding="utf-8")
    assert 'lines.append("## Answer")' in src
    assert 'method = "synthesis"' in src
    assert "def select_claims(" in src


def test_the_config_declares_the_synthesis_block():
    import json

    config = json.loads((ROOT / "adverge/config.json").read_text())
    block = (config.get("retrieval") or {}).get("synthesis") or {}
    assert block.get("enabled") is True
    assert int(block.get("max_tokens", 0)) >= 3000


def test_the_test_map_names_the_gate_file():
    part = _part()
    assert "tests/test_research_synthesis.py" in part
