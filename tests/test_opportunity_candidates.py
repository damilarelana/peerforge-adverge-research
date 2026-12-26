"""Row 15: same-host pages are opportunity candidates, never duplicates."""
from __future__ import annotations

import hashlib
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

from adverge.references import curated
from adverge.references.linkfetch import FetchResult


def _result(url: str, title: str, text: str) -> FetchResult:
    return FetchResult(url=url, final_url=url, verdict="ok", reason="",
                       http_status=200, content_type="text/html",
                       bytes_read=len(text), sha256=hashlib.sha256(text.encode()).hexdigest(),
                       title=title, text=text, fetched_at=1.0)


def test_same_host_pages_are_reported_as_candidates_not_dropped(tmp_path, monkeypatch):
    pages = {
        "https://example.org/": _result("https://example.org/", "Programme",
                                        "The programme and its requirements."),
        "https://example.org/contact": _result("https://example.org/contact",
                                               "Contact",
                                               "Email the admissions office."),
    }
    monkeypatch.setattr(curated.linkfetch, "fetch",
                        lambda url, allow_private=False: pages[url])
    store = curated.CuratedStore(tmp_path)
    store.add_link("https://example.org/")
    store.add_link("https://example.org/contact")
    report = store.duplicates()
    assert report["counts"]["items"] == 2
    assert report["counts"]["exact"] == 0
    assert len(report["opportunity_candidates"]) == 1
    row = report["opportunity_candidates"][0]
    assert row["site"] == "https://example.org"
    assert row["documents"] == 2 and row["advisory"] is True
    # No policy drops a same-host pair.
    assert report["reclaimable"] == 0
