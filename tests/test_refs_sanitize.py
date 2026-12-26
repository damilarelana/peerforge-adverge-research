"""The whole-shelf sanitation check, from the CLI (PART 426).

A scan is read-only; `--apply` is the only deletion path and it moves the
policy's drops to the reversible trash. The tests pin the four outcomes: the
report, the non-TTY refusal, the confirmed move, and the clean second scan.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from adverge.references import cli, curated

BODY = "The quick brown fox jumps over the lazy dog. " * 4


@pytest.fixture()
def shelf(tmp_path):
    root = tmp_path / "shelf"
    store = curated.CuratedStore(root)
    older = tmp_path / "older.txt"
    newer = tmp_path / "newer.txt"
    older.write_text(BODY, encoding="utf-8")
    newer.write_text(BODY.upper(), encoding="utf-8")
    store.add_file(older)
    store.add_file(newer)
    return root, store


def test_a_scan_reports_the_group_and_changes_nothing(shelf, capsys):
    root, store = shelf
    assert cli.main(["--dir", str(root), "sanitize", "--policy", "keep_newest",
                     "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["counts"] == {"items": 2, "groups": 1, "relations": 0,
                                 "dropped": 1}
    assert payload["reclaimable"] > 0
    assert payload["applied"] is None
    assert len(store.list(include_removed=True)) == 2
    assert all(record.status != "removed"
               for record in store.list(include_removed=True))


def test_a_notify_policy_names_a_drop_list_of_none(shelf, capsys):
    root, _ = shelf
    assert cli.main(["--dir", str(root), "sanitize", "--policy", "notify_only",
                     "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["counts"]["dropped"] == 0
    assert payload["groups"][0]["notify"]
    assert payload["groups"][0]["drop"] == []


def test_apply_without_yes_on_a_non_tty_is_refused(shelf, capsys):
    root, store = shelf
    assert cli.main(["--dir", str(root), "sanitize", "--apply"]) == 2
    assert "nothing was deleted" in capsys.readouterr().err
    assert all(record.status != "removed"
               for record in store.list(include_removed=True))


def test_apply_yes_moves_the_drop_to_the_reversible_trash(shelf, capsys):
    root, store = shelf
    assert cli.main(["--dir", str(root), "sanitize", "--policy", "keep_newest",
                     "--apply", "--yes", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["applied"]["moved"] == 1
    assert len(store.list(include_removed=True)) == 2
    removed = [record for record in store.list(include_removed=True)
               if record.status == "removed"]
    assert len(removed) == 1
    # The second scan no longer prices the moved item as bloat.
    assert cli.main(["--dir", str(root), "sanitize", "--json"]) == 0
    again = json.loads(capsys.readouterr().out)
    assert again["counts"]["groups"] == 0
    assert again["counts"]["items"] == 1


def test_an_empty_shelf_is_clean(tmp_path, capsys):
    root = tmp_path / "empty"
    curated.CuratedStore(root)
    assert cli.main(["--dir", str(root), "sanitize", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["counts"] == {"items": 0, "groups": 0, "relations": 0,
                                 "dropped": 0}
    assert payload["groups"] == []


def test_track_records_the_recommendations_without_deleting(shelf, capsys):
    root, store = shelf
    assert cli.main(["--dir", str(root), "sanitize", "--policy", "keep_newest",
                     "--track"]) == 0
    out = capsys.readouterr().out
    assert "tracked 1 recommendation group(s)" in out
    assert (root / "sanitation.json").is_file()
    assert store.notifications()["unread"] >= 1
    assert all(record.status != "removed"
               for record in store.list(include_removed=True))
