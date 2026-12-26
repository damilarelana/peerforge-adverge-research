"""arXiv is a free, no-key preprint source (handoff S1)."""
from __future__ import annotations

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

from adverge.retrieval.adapters import ArxivAdapter
from adverge.retrieval.source_types import adapters_for

ATOM = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2401.00001v1</id>
    <title>A Test Preprint</title>
    <summary>An abstract about a test.</summary>
    <published>2024-01-02T00:00:00Z</published>
    <author><name>Ada Lovelace</name></author>
    <author><name>Alan Turing</name></author>
    <link rel="alternate" href="http://arxiv.org/abs/2401.00001v1"/>
  </entry>
</feed>"""


def test_arxiv_parse_is_a_labelled_preprint():
    rows = ArxivAdapter({"max_results": 10}, "general", {}).parse(ATOM)
    assert len(rows) == 1
    row = rows[0]
    assert row.id == "arxiv:2401.00001v1"
    assert row.title == "A Test Preprint"
    assert row.authors == ["Ada Lovelace", "Alan Turing"]
    assert row.preprint is True
    assert row.peer_reviewed is False
    assert row.evidence_level == 0
    assert row.identifiers == {"arxiv": "2401.00001v1"}


def test_arxiv_is_part_of_the_academic_source_type():
    assert "arxiv" in adapters_for(["academic"])
    assert "arxiv" in adapters_for(["academic"])  # stable/deduplicated
