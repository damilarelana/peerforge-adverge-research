"""PART 393 gate: the reserve, the holdout, the derived lease and the artefact."""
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
REPOS = ("peerforge-adverge-research", "peerforge-adverge-coding",
         "job-search", "supervisor-prep", "exam-prep/study-prep")


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 393 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_393_is_terminal_and_its_marker_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 393
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 393")
    heading = text.index("# PART 393 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 393") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 393; INV-6409..6428 (20)" in part
    assert "**Next free:** PART 394 · INV-6429 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6409, 6429)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_the_reserved_synthesis_slot_is_shipped():
    session = (ROOT / "adverge/retrieval/session.py").read_text(encoding="utf-8")
    for token in ("def reserve(", "def consume_reserve(", "def release_reserve(",
                  "_reserved_requests", "reserved_requests"):
        assert token in session, token
    loop = (ROOT / "adverge/retrieval/loop.py").read_text(encoding="utf-8")
    for token in ("def _reserve_synthesis(", "def _settle_reserve(",
                  "synthesis_reserve", 'block["reserved"] = reserved'):
        assert token in loop, token
    config = json.loads((ROOT / "adverge/config.json").read_text())
    assert config["retrieval"]["synthesis"]["entailment"]["abstain_below"] == 0.9


def test_the_entailment_band_and_the_external_holdout_are_shipped():
    src = (ROOT / "adverge/retrieval/entailment.py").read_text(encoding="utf-8")
    for token in ("ABSTAIN_BELOW", "def _confidence(", "def _abstain_below(",
                  '"abstained"', "confidence"):
        assert token in src, token
    rows = [json.loads(line) for line in
            (ROOT / "tests/fixtures/synthesis_entailment.jsonl")
            .read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 68
    assert sum(row["split"] == "calibration" for row in rows) == 20
    assert sum(row["split"] == "holdout" for row in rows) == 48
    assert all(str(row.get("provenance", "")).startswith("pmid:")
               for row in rows if row["split"] == "holdout")


def test_the_lease_and_the_shared_artefact_are_shipped():
    lease = (ROOT / "scripts/gpu_lease.py").read_text(encoding="utf-8")
    for token in ("def lease_mode_for(", "class _DirectoryLock",
                  "_DirectoryLock", "PEERFORGE_GPU_LEASE_ALLOW_ENV",
                  "def discover(", "def load_hosts("):
        assert token in lease, token
    artefact = (ROOT / "scripts/shared_artefact.py").read_text(encoding="utf-8")
    for token in ("def build(", "def fetch(", "def verify(", "mtime=0"):
        assert token in artefact, token
    pin = ROOT / "config/shared_manifest.json"
    assert pin.is_file()
    manifest = json.loads(pin.read_text())
    assert set(manifest["files"]) == {
        "config/local_model_policy.json", "config/free_model_pools.json",
        "scripts/local_model_policy.py", "scripts/gpu_lease.py",
        "tests/test_gpu_lease.py"}
    assert (ROOT / "config/free_model_pools.json").is_file()


def test_the_five_trees_carry_the_shared_bytes():
    for relative in ("scripts/gpu_lease.py", "tests/test_gpu_lease.py",
                     "config/free_model_pools.json", "config/shared_manifest.json"):
        digests = set()
        for repo in REPOS:
            path = _sibling(repo, relative)
            assert path.is_file(), (repo, relative)
            digests.add(path.read_bytes())
        assert len(digests) == 1, relative


def test_the_test_map_names_the_gate_file():
    part = _part()
    assert "tests/test_part393_spec.py" in part
    assert "tests/test_synthesis_reserve.py" in part
