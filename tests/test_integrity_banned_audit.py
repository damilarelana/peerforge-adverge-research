"""CHK-117: banned-identifier audit over adverge/integrity/ (PART 280 §280.13).

PART 413 makes `harness_trust.py` the definition of the closed set, so it is the
one file the prose audit exempts. The scan itself comes from that module: a
private regex here would drift the day a name is added.
"""

from __future__ import annotations

from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
IDENTITY_MODULE = ROOT / "development" / "code" / "adverge" / "integrity" / "harness_trust.py"


def test_chk117_zero_active_matches():
    from adverge.integrity import harness_trust

    found = {}
    for path in (ROOT / "development" / "code" / "adverge" / "integrity").rglob("*.py"):
        if path == IDENTITY_MODULE:
            continue
        if harness_trust.scan_prose(path.read_text(encoding="utf-8")):
            found[str(path)] = 1
    assert sorted(found) == [], sorted(found)
