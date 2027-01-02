"""A bare session is the discovery pair, never every adapter the build can load."""
from __future__ import annotations

import sys
from pathlib import Path


def _repo_root(fallback_depth: int):
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "pytest.ini").is_file():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.retrieval import loop  # noqa: E402

MEDICAL = {"pubmed", "europe_pmc", "biorxiv", "medrxiv",
           "clinical_trials", "openfda"}
ACTIVE = MEDICAL | {"wikipedia", "openalex", "crossref", "arxiv"}


class Bare:
    """The shape `_allowed_adapters` reads: a session with a state mapping."""

    def __init__(self, **state):
        self.state = dict(state)


def test_a_session_with_no_selection_withholds_medical_adapters():
    # No filter still means "no explicit selection": the dispatcher removes the
    # medical family rather than querying it because the build can.
    assert loop._allowed_adapters(Bare()) is None
    allowed = set(loop._dispatchable(ACTIVE, None))
    assert not (allowed & MEDICAL)
    assert {"wikipedia", "openalex", "crossref"} <= allowed


def test_an_explicit_medical_selection_is_still_honoured():
    selection = loop._allowed_adapters(Bare(source_types=["biomedical"]))
    assert "pubmed" in selection
    assert "pubmed" in loop._dispatchable(ACTIVE, selection)


def test_an_empty_selection_is_not_all_adapters():
    assert loop._allowed_adapters(Bare(source_types=[])) is None
    assert not (set(loop._dispatchable(ACTIVE, None)) & MEDICAL)


def test_a_discovery_selection_cannot_reach_medicine():
    selection = loop._allowed_adapters(Bare(source_types=["web", "academic"]))
    allowed = set(loop._dispatchable(ACTIVE, selection))
    assert not (allowed & MEDICAL)
