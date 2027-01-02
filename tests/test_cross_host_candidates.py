"""Row 15: cross-host title overlap is a candidate, never an automatic drop."""
from __future__ import annotations

import sys
import time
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

from adverge.references.curated import CuratedStore


def _seed(store):
    now = time.time()
    with store._locked():
        data = store._load()
        data["items"] = {
            "lnk-1": {"id": "lnk-1", "kind": "link",
                       "title": "PhD in Cancer Biology at Example University",
                       "site": "https://example.edu", "canonical": "https://example.edu/a",
                       "text_key": "a", "added_at": now, "bytes": 100,
                       "status": "ready"},
            "lnk-2": {"id": "lnk-2", "kind": "link",
                       "title": "Cancer Biology PhD - Example University",
                       "site": "https://jobs.example.org", "canonical": "https://jobs.example.org/b",
                       "text_key": "b", "added_at": now + 1, "bytes": 120,
                       "status": "ready"},
            "lnk-3": {"id": "lnk-3", "kind": "link",
                       "title": "Marine sediment carbon fluxes",
                       "site": "https://other.example.net", "canonical": "https://other.example.net/c",
                       "text_key": "c", "added_at": now + 2, "bytes": 90,
                       "status": "ready"},
        }
        store._save(data)


def test_cross_host_title_overlap_is_reported_and_never_dropped(tmp_path):
    store = CuratedStore(tmp_path)
    _seed(store)
    report = store.duplicates()
    pairs = report["cross_host_candidates"]
    assert pairs, report
    best = pairs[0]
    assert {best["older"], best["newer"]} == {"lnk-1", "lnk-2"}
    assert best["kind"] == "cross_host_candidate" and best["advisory"] is True
    assert best["score"] >= 0.4 and best["shared_tokens"] >= 2
    dropped = set()
    for label in ("exact", "canonical", "text"):
        for group in report[label].values():
            dropped.update(group)
    assert not ({"lnk-1", "lnk-2"} & dropped)
    assert report["counts"]["cross_host_candidates"] == len(pairs)


def test_same_host_pages_are_not_cross_host_candidates(tmp_path):
    store = CuratedStore(tmp_path)
    now = time.time()
    with store._locked():
        data = store._load()
        data["items"] = {
            "lnk-a": {"id": "lnk-a", "kind": "link",
                       "title": "Programme page for Cancer Biology",
                       "site": "https://example.edu", "canonical": "https://example.edu/a",
                       "text_key": "a", "added_at": now, "bytes": 10, "status": "ready"},
            "lnk-b": {"id": "lnk-b", "kind": "link",
                       "title": "Contact page for Cancer Biology",
                       "site": "https://example.edu", "canonical": "https://example.edu/b",
                       "text_key": "b", "added_at": now + 1, "bytes": 10, "status": "ready"},
        }
        store._save(data)
    assert store.duplicates()["cross_host_candidates"] == []


def test_cross_host_content_overlap_is_a_candidate_and_never_a_drop(tmp_path):
    store = CuratedStore(tmp_path)
    now = time.time()
    shared = " ".join("token%d" % index for index in range(40))
    (tmp_path / "extracted").mkdir(exist_ok=True)
    (tmp_path / "extracted" / "a.txt").write_text(shared + " alpha", encoding="utf-8")
    (tmp_path / "extracted" / "b.txt").write_text(shared + " omega", encoding="utf-8")
    with store._locked():
        data = store._load()
        data["items"] = {
            "lnk-a": {"id": "lnk-a", "kind": "link",
                       "title": "Programme page", "site": "https://example.edu",
                       "canonical": "https://example.edu/a", "text_key": "a",
                       "text_path": "extracted/a.txt", "added_at": now,
                       "bytes": 200, "status": "ready"},
            "lnk-b": {"id": "lnk-b", "kind": "link",
                       "title": "Vacancy notice", "site": "https://jobs.example.org",
                       "canonical": "https://jobs.example.org/b", "text_key": "b",
                       "text_path": "extracted/b.txt", "added_at": now + 1,
                       "bytes": 210, "status": "ready"},
        }
        store._save(data)
    report = store.duplicates()
    pairs = report["cross_host_content_candidates"]
    assert pairs, report
    best = pairs[0]
    assert {best["older"], best["newer"]} == {"lnk-a", "lnk-b"}
    assert best["kind"] == "cross_host_content_candidate"
    assert best["advisory"] is True
    assert best["relation"] in ("overlap", "superset", "subset")
    assert best["jaccard"] > 0
    dropped = set()
    for label in ("exact", "canonical", "text"):
        for group in report[label].values():
            dropped.update(group)
    assert not ({"lnk-a", "lnk-b"} & dropped)
    assert report["counts"]["cross_host_content_candidates"] == len(pairs)


def test_same_host_content_overlap_is_not_a_cross_host_candidate(tmp_path):
    store = CuratedStore(tmp_path)
    now = time.time()
    shared = " ".join("token%d" % index for index in range(40))
    (tmp_path / "extracted").mkdir(exist_ok=True)
    (tmp_path / "extracted" / "a.txt").write_text(shared + " alpha", encoding="utf-8")
    (tmp_path / "extracted" / "b.txt").write_text(shared + " omega", encoding="utf-8")
    with store._locked():
        data = store._load()
        data["items"] = {
            "lnk-a": {"id": "lnk-a", "kind": "link", "title": "One",
                       "site": "https://example.edu",
                       "canonical": "https://example.edu/a", "text_key": "a",
                       "text_path": "extracted/a.txt", "added_at": now,
                       "bytes": 200, "status": "ready"},
            "lnk-b": {"id": "lnk-b", "kind": "link", "title": "Two",
                       "site": "https://example.edu",
                       "canonical": "https://example.edu/b", "text_key": "b",
                       "text_path": "extracted/b.txt", "added_at": now + 1,
                       "bytes": 210, "status": "ready"},
        }
        store._save(data)
    report = store.duplicates()
    assert report["cross_host_content_candidates"] == []
    assert [pair for pair in report["similar"]
            if {pair["older"], pair["newer"]} == {"lnk-a", "lnk-b"}]
