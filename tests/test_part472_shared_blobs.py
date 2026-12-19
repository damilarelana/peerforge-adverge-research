"""PART 472 — a shared blob is deleted once, by the last row that names it.

The shelf is content-addressed, and two independent paths can reach one digest:

* two URLs that return the same body — each link carries the body hash, and a
  mirrored page is the ordinary case;
* a plain-text file the operator uploaded and the same text the discovery path
  stored — `add_discovered` reuses `blobs/<sha256>` on purpose.

Before this Part, `purge` deleted the digest-keyed blob and snapshot whenever
the purged row was not shared — but it never asked whether it was shared. A
discovered copy purged on its 90-day retention could therefore delete an
uploaded file's only bytes, and a second URL's fetch overwrote the first link's
provenance snapshot (one file, two rows, one URL recorded).

These tests drive the real store with a fake fetch, so the finding is produced
by the shipped code.
"""
import hashlib
import json
import time
from pathlib import Path

import pytest

from adverge.references import linkfetch
from adverge.references.curated import CuratedStore
from adverge.references.discovered import DiscoveredShelf


BODY = "<html><title>One page</title><p>Shared body text, long enough to keep.</p></html>"
TEXT = "Shared body text, long enough to keep."


def _store(tmp_path) -> CuratedStore:
    return CuratedStore(tmp_path / "shelf", {"references": {"max_items": 100}})


def _fake_fetch(url, **_kwargs):
    body = BODY.encode()
    return linkfetch.FetchResult(
        url=url, final_url=url, verdict="ok", reason="", http_status=200,
        content_type="text/html", bytes_read=len(body),
        sha256=hashlib.sha256(body).hexdigest(), title="One page", text=TEXT,
        fetched_at=1.0)


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(linkfetch, "fetch", _fake_fetch)
    return _store(tmp_path)


# ── two URLs, one body: two records, two provenances ──────────────────────


def test_t472_01_one_body_under_two_urls_keeps_two_snapshots(store):
    first = store.add_link("https://a.example/page")
    second = store.add_link("https://b.example/page")
    assert first.id != second.id
    assert first.sha256 == second.sha256, "the body hash is the same content"
    assert first.snapshot_path != second.snapshot_path, (
        "one file cannot hold two provenances")
    assert first.text_path != second.text_path

    one = json.loads((store.root / first.snapshot_path).read_text())
    two = json.loads((store.root / second.snapshot_path).read_text())
    assert one["url"] == "https://a.example/page", one
    assert two["url"] == "https://b.example/page", two


def test_t472_02_purging_one_keeps_the_others_provenance_and_text(store):
    first = store.add_link("https://a.example/page")
    second = store.add_link("https://b.example/page")
    keep_snapshot = store.root / second.snapshot_path
    keep_text = store.root / second.text_path

    store.remove(first.id)
    out = store.purge(first.id)

    assert out["purged"] == first.id
    assert out["retained_for"].get(second.sha256) == [second.id], out
    assert keep_snapshot.is_file(), "the surviving link lost its provenance"
    assert keep_text.is_file(), "the surviving link lost its extract"
    assert not (store.root / first.snapshot_path).exists()


def test_t472_03_the_last_owner_deletes_the_blob(store, tmp_path):
    first = store.add_link("https://a.example/page")
    second = store.add_link("https://b.example/page")
    store.remove(first.id)
    store.remove(second.id)
    first_out = store.purge(first.id)
    second_out = store.purge(second.id)
    assert first_out["retained_for"].get(second.sha256) == [second.id]
    assert second_out["retained_for"] == {}, second_out


# ── a curated file and a discovered copy: one blob, two rows ──────────────


def test_t472_04_purging_a_discovery_never_deletes_an_uploaded_file(tmp_path):
    shelf = DiscoveredShelf(tmp_path / "shelf", {"references": {"max_items": 100}})
    payload = b"the same bytes in both origins, long enough to be a document\n"
    source = tmp_path / "notes.txt"
    source.write_bytes(payload)
    upload = shelf.add_file(source)
    digest = hashlib.sha256(payload).hexdigest()
    blob = shelf.root / "blobs" / digest

    discovered = shelf.add_discovered(
        url="https://example.test/notes", title="Notes", text=payload.decode(),
        adapter="web", record_id="r1")
    assert discovered.sha256 == upload.sha256 == digest
    assert blob.is_file()

    shelf.purge(discovered.id)
    assert blob.is_file(), "purging the discovery destroyed the upload"
    assert shelf.get(upload.id).status == "ready"
    assert blob.read_bytes() == payload


def test_t472_05_purging_the_upload_after_the_discovery_still_frees_the_blob(tmp_path):
    shelf = DiscoveredShelf(tmp_path / "shelf", {"references": {"max_items": 100}})
    payload = b"one payload, two origins, and a second copy of the words\n"
    source = tmp_path / "notes.txt"
    source.write_bytes(payload)
    upload = shelf.add_file(source)
    digest = hashlib.sha256(payload).hexdigest()
    discovered = shelf.add_discovered(
        url="https://example.test/notes", title="Notes", text=payload.decode())
    shelf.purge(discovered.id)
    shelf.remove(upload.id)
    kept = shelf.purge(upload.id)          # a tombstone Record, not the curated dict
    assert kept.status == "purged", kept
    assert not (shelf.root / "blobs" / digest).exists()


def test_t472_06_purge_expired_drains_a_shared_digest_in_one_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(linkfetch, "fetch", _fake_fetch)
    shelf = DiscoveredShelf(tmp_path / "shelf", {"references": {"max_items": 100}})
    payload = b"expiring payload with enough characters to be a document\n"
    source = tmp_path / "notes.txt"
    source.write_bytes(payload)
    upload = shelf.add_file(source)
    discovered = shelf.add_discovered(
        url="https://example.test/notes", title="Notes", text=payload.decode())
    shelf.remove(upload.id)
    shelf.remove(discovered.id)
    digest = hashlib.sha256(payload).hexdigest()
    blob = shelf.root / "blobs" / digest
    assert blob.is_file()

    out = shelf.purge_expired(days=0, now=time.time() + 1)
    assert set(out["purged"]) == {upload.id, discovered.id}, out
    assert not blob.exists(), "the last reference must free the blob"
    assert out["bytes"] >= len(payload)


# ── the ordinary path is unchanged ────────────────────────────────────────


def test_t472_07_a_sole_owner_is_deleted_as_before(tmp_path):
    shelf = CuratedStore(tmp_path / "shelf", {"references": {"max_items": 10}})
    source = tmp_path / "solo.txt"
    source.write_bytes(b"solo payload, nothing shares these bytes at all\n")
    item = shelf.add_file(source)
    blob = shelf.root / "blobs" / item.sha256
    extract = shelf.root / item.text_path
    shelf.remove(item.id)
    out = shelf.purge(item.id)
    assert out["retained_for"] == {}
    assert out["bytes"] > 0
    assert not blob.exists()
    assert not extract.exists()


# ── the price of re-encoded copies is measured, not assumed ───────────────


def test_t472_08_the_reencode_benchmark_prices_and_reclaims_copies(tmp_path):
    """The register's open item was a measurement; this is the measurement."""
    import sys

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


    sys.path.insert(0, str(_repo_root(1) / "development" / "code" / "scripts"))
    import benchmark_reencode_storage as bench

    report = bench.run(3, tmp_path)
    assert report["ok"], report
    assert report["items"] == report["blobs"] == 4
    assert report["text_key_shared"] is True
    assert report["text_groups"] == 1
    assert report["priced_drops"] == 3
    assert report["bytes_freed"] > 0
    assert report["bytes_after_purge"] < report["bytes_on_disk"]
    assert report["canonical_blob_kept"] is True
    # The reporting policies price the same bytes but drop nothing.
    for policy in ("notify_only", "sanitize_only"):
        assert report["prices"][policy]["dropped"] == 0, policy
