"""S3: Hugging Face Papers discovery adapter (no key, low authority)."""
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

from adverge.retrieval.adapters import HuggingFacePapersAdapter
from adverge.retrieval import tool_router
from adverge.retrieval.source_types import adapters_for

BODY = b'[{"paper": {"id": "2401.00001", "title": "A Paper", "summary": "Abstract.", ' \
       b'"authors": [{"name": "Ada"}], "upvotes": 3}}]'


def test_hf_parse_is_a_low_authority_discovery_record():
    rows = HuggingFacePapersAdapter({"max_results": 10}, "general", {}).parse(BODY)
    assert len(rows) == 1
    row = rows[0]
    assert row.id == "huggingface:2401.00001"
    assert row.title == "A Paper"
    assert row.authors == ["Ada"]
    assert row.authority == 1
    assert row.evidence_level == 0


def test_hf_is_in_academic_but_not_selected_for_general_queries():
    assert "huggingface_papers" in adapters_for(["academic"])
    general = tool_router.plan({"source_types": ["academic"], "coverage": "focused",
                                "domain": "general"}, "history of Rome", {})
    assert "huggingface_papers" not in [row["id"] for row in general["tools"]]
    ml = tool_router.plan({"source_types": ["academic"], "coverage": "focused",
                           "domain": "computer_science"}, "transformer benchmark", {})
    assert "huggingface_papers" in [row["id"] for row in ml["tools"]]
