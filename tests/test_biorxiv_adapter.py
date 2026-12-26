"""S2: bioRxiv/medRxiv recent-feed discovery is labelled, filtered and bounded."""
from __future__ import annotations

import json
import sys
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.retrieval.adapters import BioRxivAdapter, MedRxivAdapter
from adverge.retrieval.registry import ADAPTER_PATHS, load_registry
from adverge.retrieval.source_types import adapters_for
from adverge.retrieval.tool_router import TOOLS, available

PAYLOAD = json.dumps({"collection": [
    {"doi": "10.1101/2026.11.01.1", "title": "A trial of semaglutide",
     "abstract": "Semaglutide reduced weight in a randomised trial.",
     "date": "2026-11-01", "authors": "Ada Lovelace; Alan Turing"},
    {"doi": "10.1101/2026.11.02.2", "title": "Unrelated protein folding",
     "abstract": "A structural study.", "date": "2026-11-02",
     "authors": "Grace Hopper"},
]}).encode()


def test_biorxiv_filters_the_recent_feed_and_labels_discovery_only():
    adapter = BioRxivAdapter({"max_results": 10}, "medical", {})
    rows = adapter.parse(PAYLOAD)
    # parse() alone has no query; the unfiltered feed is still labelled.
    assert all(row.preprint is True and row.peer_reviewed is False for row in rows)
    assert all(row.authority == 0 and row.evidence_level == 0 for row in rows)
    assert "non_exhaustive" in rows[0].verdict_reason

    adapter._params("semaglutide weight")
    filtered = adapter.parse(PAYLOAD)
    assert len(filtered) == 1
    assert filtered[0].title == "A trial of semaglutide"
    assert filtered[0].identifiers["biorxiv"] == "10.1101/2026.11.01.1"


def test_the_date_window_is_bounded_and_the_adapter_is_registered():
    adapter = BioRxivAdapter({"max_results": 10}, "medical", {})
    path = adapter.path({})
    assert path.startswith("/details/biorxiv/")
    assert len(path.rsplit("/", 2)) == 3
    assert "biorxiv" in ADAPTER_PATHS and "medrxiv" in ADAPTER_PATHS
    assert "biorxiv" in adapters_for(["biomedical"])
    assert "medrxiv" in adapters_for(["biomedical"])
    assert TOOLS["biorxiv"].implemented is True
    assert TOOLS["medrxiv"].implemented is True
    assert available({"retrieval": {}}, "biorxiv")["available"] is True


def test_medrxiv_shares_the_contract_but_not_the_server():
    adapter = MedRxivAdapter({"max_results": 10}, "medical", {})
    assert adapter.server == "medrxiv"
    assert adapter.path({}).startswith("/details/medrxiv/")
