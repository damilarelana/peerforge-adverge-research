"""PART 427: possible duplicates, version-aware retention and notifications.

The shelf already knows exact bytes, one link and one text. This Part records
the three decisions that sit above those keys:

* a *possible* duplicate is a different key with substantial shared text; it is
  reported and never auto-dropped;
* `keep_superset` reads a version relation, keeps the complete text, and never
  drops a member that is itself a superset of another pair;
* the notification ledger records what a scan recommends and what an upload
  repeated, and a later scan deactivates a resolved recommendation.
"""
from __future__ import annotations

from pathlib import Path

from adverge.references import curated, identity


def _words(prefix, n):
    return " ".join("%s%d" % (prefix, i) for i in range(n))


def _write(root: Path, name: str, text: str) -> Path:
    path = root / name
    path.write_text(text, encoding="utf-8")
    return path


def test_a_different_key_with_shared_text_is_a_possible_duplicate(tmp_path):
    store = curated.CuratedStore(tmp_path / "shelf")
    shared = _words("shared", 80)
    store.add_file(_write(tmp_path, "one.txt", shared + " " + _words("alpha", 20)))
    store.add_file(_write(tmp_path, "two.txt", shared + " " + _words("beta", 20)))
    report = store.duplicates()
    assert report["counts"]["text"] == 0
    assert len(report["similar"]) == 1
    assert report["similar"][0]["jaccard"] >= 0.5
    # A similar pair is provenance, not a drop: no automatic policy names it.
    recommendation = store.recommend("keep_newest")
    assert all(group.get("group") != "similar" for group in recommendation["groups"])


def test_keep_superset_keeps_the_complete_newer_text(tmp_path):
    store = curated.CuratedStore(tmp_path / "shelf")
    old = _words("w", 100)
    old_record = store.add_file(_write(tmp_path, "old.txt", old))
    new_record = store.add_file(_write(tmp_path, "new.txt", old + " " + _words("extra", 5)))
    report = store.duplicates()
    assert any(pair["relation"] == "superset" for pair in report["relations"])
    recommendation = store.recommend("keep_superset")
    version = [group for group in recommendation["groups"]
               if group.get("group") == "version"]
    assert version and version[0]["keep"] == [new_record.id]
    assert version[0]["drop"][0]["id"] == old_record.id


def test_keep_superset_keeps_the_older_complete_text_when_the_newer_is_a_subset(tmp_path):
    store = curated.CuratedStore(tmp_path / "shelf")
    complete = _words("w", 100)
    big = store.add_file(_write(tmp_path, "big.txt", complete))
    small = store.add_file(_write(tmp_path, "small.txt", _words("w", 80)))
    recommendation = store.recommend("keep_superset")
    version = [group for group in recommendation["groups"]
               if group.get("group") == "version"]
    assert version and version[0]["keep"] == [big.id]
    assert version[0]["drop"][0]["id"] == small.id


def test_a_superset_is_never_dropped_by_another_pair(tmp_path):
    store = curated.CuratedStore(tmp_path / "shelf")
    big = store.add_file(_write(tmp_path, "big.txt", _words("w", 120)))
    store.add_file(_write(tmp_path, "mid.txt", _words("w", 100)))
    store.add_file(_write(tmp_path, "small.txt", _words("w", 80)))
    recommendation = store.recommend("keep_superset")
    dropped = {row["id"] for group in recommendation["groups"]
               for row in (group.get("drop") or [])}
    assert big.id not in dropped


def test_repeated_upload_is_one_item_one_blob_and_one_notification(tmp_path):
    store = curated.CuratedStore(tmp_path / "shelf")
    body = "The quick brown fox jumps over the lazy dog. " * 4
    for index in range(20):
        store.add_file(_write(tmp_path, "copy-%02d.txt" % index, body))
    assert len(store.list(include_removed=True)) == 1
    assert len(list((tmp_path / "shelf" / "blobs").iterdir())) == 1
    kinds = [row["kind"] for row in store.notifications()["items"]]
    assert kinds.count("duplicate_upload") == 1


def test_a_text_variant_notifies_without_writing_a_second_blob_name(tmp_path):
    store = curated.CuratedStore(tmp_path / "shelf")
    body = "The quick brown fox jumps over the lazy dog. " * 4
    first = store.add_file(_write(tmp_path, "one.txt", body))
    variant = store.add_file(_write(tmp_path, "two.txt", body.upper()))
    assert variant.id != first.id and variant.variant_of == first.id
    kinds = [row["kind"] for row in store.notifications()["items"]]
    assert "text_variant" in kinds
    assert len(list((tmp_path / "shelf" / "blobs").iterdir())) == 2


def test_track_records_recommendations_and_mark_read(tmp_path):
    store = curated.CuratedStore(tmp_path / "shelf")
    old = _words("w", 100)
    store.add_file(_write(tmp_path, "old.txt", old))
    store.add_file(_write(tmp_path, "new.txt", old + " " + _words("extra", 5)))
    tracked = store.track_sanitation("keep_superset")
    assert tracked["groups"] >= 1
    assert (tmp_path / "shelf" / "sanitation.json").is_file()
    ledger = store.notifications()
    sanitation = [row for row in ledger["items"]
                  if row["kind"].startswith("sanitation_")]
    assert sanitation and sanitation[0]["read"] is False
    marked = store.mark_notification(sanitation[0]["id"])
    assert marked["read"] is True
    assert all(row["read"] for row in store.notifications()["items"]
               if row["id"] == sanitation[0]["id"])


def test_a_resolved_recommendation_is_deactivated_by_the_next_track(tmp_path):
    store = curated.CuratedStore(tmp_path / "shelf")
    old = _words("w", 100)
    older = store.add_file(_write(tmp_path, "old.txt", old))
    store.add_file(_write(tmp_path, "new.txt", old + " " + _words("extra", 5)))
    store.track_sanitation("keep_superset")
    store.remove(older.id)
    store.track_sanitation("keep_superset")
    active = [row for row in store.notifications()["items"]
              if row.get("active") and row["kind"].startswith("sanitation_")]
    assert active == []


def test_the_duplicate_report_exposes_similar_pairs(tmp_path):
    store = curated.CuratedStore(tmp_path / "shelf")
    shared = _words("shared", 80)
    store.add_file(_write(tmp_path, "one.txt", shared + " " + _words("alpha", 20)))
    store.add_file(_write(tmp_path, "two.txt", shared + " " + _words("beta", 20)))
    payload = store.duplicates()
    pair = payload["similar"][0]
    assert set(pair) == {"older", "newer", "jaccard", "containment"}
    assert identity.plan([{"id": "a", "bytes": 1, "added_at": 1},
                          {"id": "b", "bytes": 2, "added_at": 2}],
                         "keep_superset")["policy"] == "keep_superset"


def test_the_notifications_route_lists_tracks_and_marks_read(monkeypatch, tmp_path):
    from gui.backend import references_routes as routes

    store = curated.CuratedStore(tmp_path / "shelf")
    old = _words("w", 100)
    store.add_file(_write(tmp_path, "old.txt", old))
    store.add_file(_write(tmp_path, "new.txt", old + " " + _words("extra", 5)))
    monkeypatch.setattr(routes, "_store", lambda: store)

    status, body = routes.h_references_notifications({"action": "track",
                                                      "policy": "keep_superset"})
    assert status == 200 and body["payload"]["groups"] >= 1
    status, body = routes.h_references_notifications({"action": "list"})
    assert status == 200
    items = body["payload"]["items"]
    assert body["payload"]["unread"] >= 1
    ident = items[0]["id"]
    status, body = routes.h_references_notifications({"action": "read",
                                                      "id": ident})
    assert status == 200 and body["payload"]["read"] is True
    status, _ = routes.h_references_notifications({"action": "explode"})
    assert status == 400


def test_a_thousand_reuploads_are_still_one_item_one_blob(tmp_path):
    """A1: the storage bound is not just a two-upload example."""
    store = curated.CuratedStore(tmp_path / "shelf")
    path = _write(tmp_path, "repeat.txt",
                  "The same evidence, uploaded repeatedly. " * 8)
    for _ in range(1000):
        store.add_file(path)
    assert len(store.list(include_removed=True)) == 1
    assert len(list((tmp_path / "shelf" / "blobs").iterdir())) == 1
