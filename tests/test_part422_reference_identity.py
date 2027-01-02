"""PART 422 — what counts as the same thing, and what a policy may drop.

Three identities (`exact` bytes, `canonical` link, `text` under another name),
one relation (superset/subset of a text), and one retention decision that never
deletes: `recommend(policy)` returns ids and bytes, `remove` trashes, `purge`
deletes, `purge_expired` enforces the 30-day deadline.

Run: python3 -m pytest -q tests/test_part422_reference_identity.py
"""
from __future__ import annotations

import json

import pytest

from adverge.references import curated, identity

BODY = ("The supervisor's group studies how cells repair damaged DNA, with a "
        "focus on double-strand breaks, chromatin remodelling and the "
        "recruitment of repair factors to lesion sites in human cell lines. "
        "The project combines live-cell imaging with CRISPR screens and "
        "computational analysis of repair kinetics.")
EXTRA = ("A second project in the same group asks whether the repair pathway "
         "choice depends on the cell cycle phase, using a fluorescent reporter "
         "for homologous recombination and a separate reporter for non-"
         "homologous end joining in matched cell lines.")


# ── §1 the identities ──────────────────────────────────────────────────────
def test_the_same_link_in_four_spellings_has_one_key():
    keys = {identity.canonical_url(url) for url in (
        "http://example.org/page",
        "https://example.org/page/",
        "https://www.example.org/page",
        "https://example.org/page?utm_source=x&fbclid=2",
        "https://example.org/page#resources",
    )}
    assert keys == {"https://example.org/page"}


def test_a_campaign_parameter_is_noise_but_a_real_one_is_not():
    assert identity.canonical_url("https://example.org/a?utm_medium=x") == \
        "https://example.org/a"
    assert identity.canonical_url("https://example.org/a?id=7") == \
        "https://example.org/a?id=7"


def test_a_path_stays_case_sensitive_and_a_non_http_url_is_refused():
    assert identity.canonical_url("https://example.org/Case") == \
        "https://example.org/Case"
    assert identity.canonical_url("ftp://example.org/x") == ""
    assert identity.canonical_url("not a url") == ""


def test_a_site_groups_pages_without_collapsing_them():
    assert identity.site_key("https://www.example.org/about") == \
        identity.site_key("https://example.org/contact.html")
    assert identity.canonical_url("https://example.org/about") != \
        identity.canonical_url("https://example.org/contact.html")


def test_the_same_text_re_encoded_has_one_key():
    a = identity.text_key(BODY)
    b = identity.text_key("<p>%s</p>" % BODY.upper())
    assert a == b
    assert identity.text_key("short") == ""


def test_relation_names_superset_subset_overlap_and_identical():
    assert identity.relation("a b c d e f", "a b c d e f")["relation"] == "identical"
    bigger = identity.relation(BODY, BODY + " " + EXTRA)
    assert bigger["relation"] == "superset"
    assert identity.relation(BODY + " " + EXTRA, BODY)["relation"] == "subset"
    other = ("Quantum chromodynamics predicts asymptotic freedom in the strong "
             "coupling at short distances, which is a different subject entirely.")
    assert identity.relation(BODY, other)["relation"] == "disjoint"


# ── §2 the retention decision ──────────────────────────────────────────────
def _group():
    return [{"id": "a", "bytes": 120, "added_at": 100.0},
            {"id": "b", "bytes": 300, "added_at": 200.0},
            {"id": "c", "bytes": 50, "added_at": 300.0}]


def test_keep_newest_drops_the_older_copies():
    plan = identity.plan(_group(), "keep_newest")
    assert plan["keep"] == ["c"]
    assert {row["id"] for row in plan["drop"]} == {"a", "b"}
    assert plan["reclaimable"] == 420


def test_keep_largest_keeps_the_biggest_not_the_newest():
    plan = identity.plan(_group(), "keep_largest")
    assert plan["keep"] == ["b"]
    assert plan["reclaimable"] == 170


def test_notify_and_sanitize_drop_nothing_and_name_the_recommendation():
    for policy in ("notify_only", "sanitize_only"):
        plan = identity.plan(_group(), policy)
        assert plan["drop"] == []
        assert sorted(plan["notify"]) == ["a", "b"]
        assert plan["automatic"] is False
        assert plan["reclaimable"] == 420


def test_an_unknown_policy_is_refused():
    with pytest.raises(ValueError):
        identity.plan(_group(), "delete_everything")


# ── §3 the shelf ───────────────────────────────────────────────────────────
def _store(tmp_path):
    return curated.CuratedStore(tmp_path / "refs")


def test_the_same_bytes_under_another_name_is_one_item(tmp_path):
    store = _store(tmp_path)
    first = (tmp_path / "cv.txt")
    first.write_text(BODY, encoding="utf-8")
    second = (tmp_path / "cv-final-FINAL.txt")
    second.write_text(BODY, encoding="utf-8")
    a = store.add_file(first, tags=["cv"])
    b = store.add_file(second, tags=["final"])
    assert a.id == b.id
    assert b.version == 2
    assert sorted(b.tags) == ["cv", "final"]
    assert len(list((tmp_path / "refs" / "blobs").iterdir())) == 1


def test_the_same_text_under_another_name_is_a_variant(tmp_path):
    store = _store(tmp_path)
    first = (tmp_path / "paper.txt")
    first.write_text(BODY, encoding="utf-8")
    second = (tmp_path / "paper-copy.txt")
    second.write_text(BODY + "\n\n", encoding="utf-8")
    a = store.add_file(first)
    b = store.add_file(second)
    assert a.id != b.id
    assert b.variant_of == a.id
    report = store.duplicates()
    assert report["text"] == {a.text_key: sorted([a.id, b.id])}
    assert report["reclaimable"] == min(a.bytes, b.bytes)


def test_a_superset_revision_is_named_as_a_relation(tmp_path):
    store = _store(tmp_path)
    old = (tmp_path / "statement.txt")
    old.write_text(BODY, encoding="utf-8")
    new = (tmp_path / "statement-v2.txt")
    new.write_text(BODY + " " + EXTRA, encoding="utf-8")
    store.add_file(old)
    store.add_file(new)
    relations = store.duplicates()["relations"]
    assert relations and relations[0]["relation"] == "superset"
    assert relations[0]["older"] != relations[0]["newer"]


def test_recommend_never_deletes(tmp_path):
    store = _store(tmp_path)
    for name, body in (("a.txt", BODY), ("b.txt", BODY + "\n\n")):
        path = tmp_path / name
        path.write_text(body, encoding="utf-8")
        store.add_file(path)
    before = len(store.list(include_removed=True))
    report = store.recommend("keep_newest")
    assert report["groups"] and report["reclaimable"] > 0
    assert len(store.list(include_removed=True)) == before


def test_remove_is_reversible_and_purge_is_not(tmp_path):
    store = _store(tmp_path)
    path = tmp_path / "cv.txt"
    path.write_text(BODY, encoding="utf-8")
    record = store.add_file(path)
    store.remove(record.id)
    trashed = store.list(status="removed", include_removed=True)
    assert [row.id for row in trashed] == [record.id]
    assert trashed[0].removed_at is not None

    restored = store.restore(record.id)
    assert restored.status == "ready"
    assert restored.removed_at is None

    store.remove(record.id)
    freed = store.purge(record.id)
    assert freed["bytes"] > 0
    assert store.list(include_removed=True) == []
    assert not (tmp_path / "refs" / "blobs" / record.sha256).exists()


def test_purge_expired_uses_the_deadline(tmp_path):
    store = _store(tmp_path)
    path = tmp_path / "old.txt"
    path.write_text(BODY, encoding="utf-8")
    record = store.add_file(path)
    store.remove(record.id)
    # Not yet: a fresh removal is inside the 30-day window.
    assert store.purge_expired(days=30)["purged"] == []
    trashed = store.remove(record.id)
    later = trashed.removed_at + 31 * 86400
    assert store.purge_expired(days=30, now=later)["purged"] == [record.id]


def test_only_a_trashed_item_can_be_purged(tmp_path):
    store = _store(tmp_path)
    path = tmp_path / "keep.txt"
    path.write_text(BODY, encoding="utf-8")
    record = store.add_file(path)
    with pytest.raises(curated.ShelfError):
        store.purge(record.id)


# ── §4 the routes ──────────────────────────────────────────────────────────
def test_the_duplicates_and_trash_routes_answer(tmp_path, monkeypatch):
    from gui.backend import references_routes as routes

    store = _store(tmp_path)
    path = tmp_path / "cv.txt"
    path.write_text(BODY, encoding="utf-8")
    record = store.add_file(path)
    monkeypatch.setattr(routes, "_store", lambda: store)

    status, body = routes.h_references_duplicates({"policy": "notify_only"})
    assert status == 200
    assert body["payload"]["counts"]["items"] == 1
    assert body["payload"]["recommendation"]["policy"] == "notify_only"

    store.remove(record.id)
    status, body = routes.h_references_trash({"action": "list"})
    assert status == 200 and body["payload"]["count"] == 1
    status, body = routes.h_references_trash({"action": "restore",
                                              "id": record.id})
    assert status == 200 and body["payload"]["status"] == "ready"
