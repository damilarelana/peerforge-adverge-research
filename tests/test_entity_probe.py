"""R9: bounded entity candidate probing, no fabricated senses."""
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

from adverge.retrieval import entity_probe


class FakeTransport:
    def __init__(self, payload):
        self.payload = payload
        self.urls = []

    def get(self, url, timeout):
        self.urls.append((url, timeout))
        return json.dumps(self.payload).encode()


def test_ambiguous_entity_returns_candidate_titles_and_flag():
    transport = FakeTransport(["Saitama", ["Saitama", "Saitama (city)", "One-Punch Man"],
                                ["", "city in Japan", "manga"]])
    result = entity_probe.candidates("Saitama", transport=transport)
    assert result["ok"] is True and result["ambiguous"] is True
    assert [row["title"] for row in result["candidates"]][:2] == [
        "Saitama", "Saitama (city)"]
    assert "search=Saitama" in transport.urls[0][0]


def test_failed_probe_is_typed_and_does_not_raise():
    class Boom:
        def get(self, url, timeout):
            raise OSError("offline")
    result = entity_probe.candidates("x", transport=Boom())
    assert result["ok"] is False and result["reason"].startswith("probe_failed")


def test_empty_entity_is_refused():
    assert entity_probe.candidates(" ", transport=FakeTransport([]))["reason"] == "empty_entity"
