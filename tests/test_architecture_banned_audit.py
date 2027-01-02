"""CHK-155: banned-identifier audit (PART 281 §281.13, PART 413).

PART 413 moves the closed set to `adverge/integrity/harness_trust.py`. This test
asks that module instead of carrying a pattern, so a name added to the policy is
covered here without editing this file — and a name removed from it cannot keep
failing a test that no longer means anything.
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

#: The module that defines the set. It is the definition, not a use.
IDENTITY_MODULE = ROOT / "development" / "code" / "adverge" / "integrity" / "harness_trust.py"


def test_chk155_zero_active_matches():
    from adverge.integrity import harness_trust

    found = {}
    for path in (ROOT / "development" / "code" / "adverge" / "architecture").rglob("*.py"):
        if path == IDENTITY_MODULE:
            continue
        if harness_trust.scan_prose(path.read_text(encoding="utf-8")):
            found[str(path)] = 1
    assert sorted(found) == [], sorted(found)


def test_chk155_the_policy_module_still_recognises_the_excluded_vendor():
    """A scan over an empty set would pass the test above vacuously."""
    from adverge.integrity import harness_trust

    assert harness_trust.prohibited_name("claude") == "claude"
    assert harness_trust.prohibited_name("anthropic") == "anthropic"
    assert harness_trust.prohibited_name("prime-agent") == ""
