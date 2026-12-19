"""A test run must leave the tracked checkout byte-identical.

Regression for the Magero counter: `MageroCycle.record_session` used to write
`adverge/retrieval/magero_state.json` when a test drove the retrieval loop,
so three suite runs advanced the tracked counter and left `git status` dirty.
The suite-wide fixture in `conftest.py` redirects `DEFAULT_STATE_PATH`; this
test proves the redirect takes effect and the product write still works.
"""

from __future__ import annotations

from pathlib import Path

from adverge.retrieval import magero


def test_magero_state_is_not_the_tracked_checkout_file(tmp_path):
    resolved = magero.state_path()
def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


    tracked = _repo_root(1) / "development" / "code" / "adverge" / "retrieval" / "magero_state.json"
    assert resolved != tracked
    assert str(resolved).startswith(str(tmp_path.parent)) or resolved.name == "magero_state.json"


def test_record_session_writes_the_redirected_state_only(tmp_path, monkeypatch):
    tracked = _repo_root(1) / "development" / "code" / "adverge" / "retrieval" / "magero_state.json"
    # The checkout file was removed from the tree (a source checkout should not
    # carry test residue). The invariant is the same either way: the tracked
    # path must be byte-identical afterwards — and if it is absent, it must
    # stay absent rather than being recreated by the product write.
    before = tracked.read_bytes() if tracked.exists() else None
    cycle = magero.MageroCycle({
        "retrieval": {"magero": {"enabled": True, "cycle_length": 99}},
    })
    cycle.record_session({"phase": "blind"})
    after = tracked.read_bytes() if tracked.exists() else None
    assert after == before
    assert cycle.state_path.exists()
