"""The shipped harness roster is exactly the seven (W2 conformance)."""
from __future__ import annotations

from pathlib import Path

import yaml

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
EXPECTED = {"opencode", "pi", "hermes", "omp", "dsh", "prime-agent", "ante"}


def _agents():
    payload = yaml.safe_load((ROOT / "agents.yaml").read_text(encoding="utf-8")) or {}
    return [row for row in payload.get("agents") or [] if isinstance(row, dict)]


def test_the_shipped_roster_is_exactly_seven_harnesses():
    rows = _agents()

    assert len(rows) == 7, [row.get("id") for row in rows]
    assert {row.get("id") for row in rows} == EXPECTED
    assert {row.get("harness") for row in rows} == EXPECTED
    for row in rows:
        assert row.get("id") == row.get("harness"), row


def test_dsh_uses_the_headless_profile():
    row = next(row for row in _agents() if row.get("id") == "dsh")
    assert "--profile headless" in str(row.get("command") or "")
