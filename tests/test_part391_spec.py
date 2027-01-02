"""PART 391 gate: entailment, the partial answer, the price and the lease."""
from __future__ import annotations

import hashlib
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
REPOS = ("peerforge-adverge-research", "peerforge-adverge-coding",
         "job-search", "supervisor-prep", "exam-prep/study-prep")


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 391 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_391_is_terminal_and_its_banner_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 391
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 391")
    heading = text.index("# PART 391 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 391") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 391; INV-6378..6393 (16)" in part
    assert "**Next free:** PART 392 · INV-6394 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6378, 6394)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_the_entailment_check_is_shipped():
    src = (ROOT / "adverge/retrieval/entailment.py").read_text(encoding="utf-8")
    for token in ("def check(", "not_entailed", '"verdicts"',
                  "SYSTEM = (", "MAX_PARAGRAPHS"):
        assert token in src, token
    synth = (ROOT / "adverge/retrieval/synthesize.py").read_text(encoding="utf-8")
    assert "entailment.check(" in synth
    assert "no_entailed_paragraph" in synth
    config = json.loads((ROOT / "adverge/config.json").read_text())
    block = config["retrieval"]["synthesis"]["entailment"]
    assert block["enabled"] is True
    assert block["max_paragraphs"] == 12


def test_the_partial_answer_and_the_budget_policy_are_shipped():
    loop = (ROOT / "adverge/retrieval/loop.py").read_text(encoding="utf-8")
    assert "def _partial_synthesis(" in loop
    run_body = loop[loop.index("def run("):]
    for reason in ('"timeout"', '"operator_stop"', '"auto_kill"', '"no_viable_path"'):
        assert "_partial_synthesis(session, question, config, all_records" in run_body
        assert reason in run_body
    assert '_enabled(policy.get("budget"), False)' in loop
    config = json.loads((ROOT / "adverge/config.json").read_text())
    policy = config["retrieval"]["synthesis"]["partial_on_halt"]
    assert policy == {"enabled": True, "budget": False}


def test_the_cost_block_is_honest():
    src = (ROOT / "adverge/retrieval/synthesize.py").read_text(encoding="utf-8")
    assert "def _cost_block(" in src
    assert '"cost_state": "unaccounted"' in src
    assert '"cost_usd": None' in src
    config = json.loads((ROOT / "adverge/config.json").read_text())
    pricing = config["retrieval"]["synthesis"]["pricing"]
    assert pricing["cost_per_mtok_in"] is None
    assert pricing["cost_per_mtok_out"] is None


def test_the_local_policy_and_lease_are_identical_in_all_five_trees():
    digests = {"policy": set(), "loader": set(), "lease": set()}
    for repo in REPOS:
        base = _sibling(repo)
        digests["policy"].add(hashlib.sha256(
            (base / "config/local_model_policy.json").read_bytes()).hexdigest())
        digests["loader"].add(hashlib.sha256(
            (base / "scripts/local_model_policy.py").read_bytes()).hexdigest())
        digests["lease"].add(hashlib.sha256(
            (base / "scripts/gpu_lease.py").read_bytes()).hexdigest())
    assert all(len(value) == 1 for value in digests.values()), digests
    assert digests["policy"].pop() == (
        "3a9923cb981a4aa502d0a5582ac6fd0a7b346dc34165074e30ac4f8143306d10")


def test_the_lease_is_wired_at_the_direct_local_calls():
    chat = (ROOT / "adverge/inference/chat.py").read_text(encoding="utf-8")
    assert "_lease_for(" in chat and "gpu_lease.for_url" in chat
    coding = (_sibling("peerforge-adverge-coding", "adverge/phases/agent_spawner.py")
              ).read_text(encoding="utf-8")
    assert "_lease_for(" in coding
    job = (_sibling("job-search", "src/llm_manager.py")).read_text(encoding="utf-8")
    assert "_gpu_lease(" in job
    supervisor = (_sibling("supervisor-prep", "scripts/llm_provider.py")).read_text(
        encoding="utf-8")
    assert "_gpu_lease(" in supervisor
    study = (_sibling("exam-prep/study-prep", "scripts/llm_provider.py")).read_text(
        encoding="utf-8")
    assert "_gpu_lease(" in study


def test_the_job_default_names_token_harbour_and_the_policy_model():
    default = (_sibling("job-search", "config/default.yaml")).read_text(
        encoding="utf-8")
    assert "token-harbour" in default
    assert "deepseek-v4.1-flash:free" in default
    assert "minicpm5-2b:q4" in default


def test_the_test_map_names_the_gate_file():
    assert "tests/test_synthesis_entailment.py" in _part()
