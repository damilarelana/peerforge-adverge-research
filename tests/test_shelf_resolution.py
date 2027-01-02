"""The curated shelf resolves where the operator can actually put it.

A relative `references.dir` that does not exist beside the caller resolves under
the XDG state root, and the existence gate in the pipeline uses that same
resolution. Before this, a shelf dropped into the operator's own data directory
was skipped because the gate looked beside the checkout instead.
"""
from __future__ import annotations

from pathlib import Path

from adverge.references.curated import shelf_from_config, shelf_root_for


def test_a_relative_shelf_resolves_under_xdg_state(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("ADVERGE_STATE_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    root = shelf_root_for({"references": {"dir": "shelf"}})
    assert root.is_relative_to(tmp_path / "state")
    assert root.name == "shelf"


def test_an_absolute_shelf_is_used_as_given(tmp_path: Path) -> None:
    wanted = tmp_path / "mine"
    assert shelf_root_for({"references": {"dir": str(wanted)}}) == wanted


def test_an_existing_local_shelf_wins(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "shelf").mkdir()
    monkeypatch.chdir(tmp_path)
    assert shelf_root_for({"references": {"dir": "shelf"}}) == Path("shelf")


def test_the_documented_library_override_is_honoured(monkeypatch, tmp_path: Path) -> None:
    """`$ADVERGE_LIBRARY` is named in the setup notes, so it must exist."""
    wanted = tmp_path / "my-shelf"
    monkeypatch.setenv("ADVERGE_LIBRARY", str(wanted))
    assert shelf_root_for({}) == wanted
    assert shelf_root_for({"references": {"dir": "ignored"}}) == wanted


def test_the_store_lands_where_the_resolver_says(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("ADVERGE_STATE_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    store = shelf_from_config({"references": {"dir": "shelf"}})
    assert store.root == shelf_root_for({"references": {"dir": "shelf"}})
    assert (store.root / "extracted").is_dir()
