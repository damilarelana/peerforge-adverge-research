"""PART 392 gate: the enforced harness lease and the honest URL class."""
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
         "job-search", "supervisor-prep", "exam-prep/study-prep")


def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


def _part() -> str:
    text = _text()
    start = text.index("# PART 392 —")
    after = text.find("# PART ", start + 1)
    return text[start:] if after == -1 else text[start:after]


def test_part_392_is_terminal_and_its_banner_precedes_the_heading():
    text = _text()
    assert max(int(n) for n in PART_HEADING.findall(text)) >= 392
    assert re.search(r"PART \d+ TERMINAL", text.splitlines()[0])
    marker = text.index("# END-SPEC ADDENDUM — PART 392")
    heading = text.index("# PART 392 —")
    assert marker < heading
    assert text[:heading].count("# END-SPEC ADDENDUM — PART 392") == 1


def test_allocation_and_contiguous_ids():
    part = _part()
    assert "PART 392; INV-6394..6408 (15)" in part
    assert "**Next free:** PART 393 · INV-6409 · CHK-1643." in part
    ids = [int(re.sub(r"\D", "", ident)) for ident in INV_DEF.findall(part)]
    assert ids == list(range(6394, 6409)), ids


def test_no_placeholder_tokens():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB", "@SUITE@", "@BASELINE@"):
        assert token not in part


def test_archive_is_byte_identical():
    assert LIVE.read_bytes() == ARCHIVE.read_bytes()


def test_the_five_leases_and_their_tests_are_the_same_bytes():
    lease_digests = set()
    test_digests = set()
    for repo in REPOS:
        base = _sibling(repo)
        lease_digests.add(hashlib.sha256(
            (base / "scripts/gpu_lease.py").read_bytes()).hexdigest())
        test_digests.add(hashlib.sha256(
            (base / "tests/test_gpu_lease.py").read_bytes()).hexdigest())
    assert len(lease_digests) == 1, lease_digests
    assert len(test_digests) == 1, test_digests


def test_the_url_class_is_about_this_machine():
    src = (ROOT / "scripts/gpu_lease.py").read_text(encoding="utf-8")
    for token in ("LOOPBACK_HOSTS", "HEAVY_HOSTS", "PEERFORGE_GPU_LEASE_LOCAL_HOSTS",
                  "PEERFORGE_GPU_LEASE_HEAVY_HOSTS", "def wrap_argv",
                  "def wrap_for_agent", "TIMEOUT_EXIT"):
        assert token in src, token
    assert '"strata" in host' not in src
    assert "if port in LOCAL_PORTS:\n        return LOCAL" not in src


def test_the_registry_and_the_spawn_carry_the_declaration():
    registry = (ROOT / "adverge/agents/registry.py").read_text(encoding="utf-8")
    for token in ("gpu_lease: str = \"\"", "gpu_lease=gpu_lease",
                  'gpu_lease must be'):
        assert token in registry, token
    engine = (ROOT / "adverge/runner/engine.py").read_text(encoding="utf-8")
    assert "gpu_lease.wrap_argv(" in engine
    example = (CHECKOUT / "agents.example.yaml").read_text(encoding="utf-8")
    assert "gpu_lease: local" in example
    assert "cloud API queues behind nothing" in example


def test_the_test_map_names_the_gate_file():
    part = _part()
    assert "tests/test_gpu_lease.py" in part
    assert "tests/test_part392_spec.py" in part
