"""CHK-1046..CHK-1055 — PART 329: a read that failed is not an empty read.

Every test here asserts one distinction the codebase did not make before
PART 329, on a live path:

    config, present but unreadable   vs  config, absent
    shelf file, unreadable           vs  shelf file, read and empty
    shelf as context, unavailable    vs  shelf as context, empty
    layer allowlist, unreadable      vs  layer allowlist, empty

Run: python3 -m pytest -q tests/test_part329_reads.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from adverge.config.loader import (
    STATE_ABSENT,
    STATE_OK,
    STATE_UNREADABLE,
    clear_config_cache,
    config_read_state,
    load_global_config,
    read_global_config,
)
from adverge.references import curated


@pytest.fixture(autouse=True)
def _clean_cache():
    clear_config_cache()
    try:
        yield
    finally:
        clear_config_cache()


# ── T-329-01..05 — the config read has three states, not two ────────────────


def test_t329_01_corrupt_config_is_unreadable_not_default(tmp_path):
    """CHK-1046. A parse error names the file and the line; it is not {}."""
    bad = tmp_path / "config.json"
    bad.write_text('{"mode": "swarm_convergence",}', encoding="utf-8")
    config, read = read_global_config(bad)
    assert config == {}
    assert read["state"] == STATE_UNREADABLE
    assert read["path"] == str(bad.resolve())
    assert "invalid JSON" in read["error"]
    # The compatibility surface keeps its contract: a dict, no raise.
    assert load_global_config(bad) == {}


def test_t329_02_absent_config_is_absent_not_unreadable(tmp_path):
    """CHK-1046. A first run is not a broken run."""
    config, read = read_global_config(tmp_path / "missing.json")
    assert config == {}
    assert read["state"] == STATE_ABSENT
    assert read["error"] == ""


def test_t329_03_non_object_json_is_unreadable(tmp_path):
    """CHK-1047. A JSON array parses and is still not a config."""
    array = tmp_path / "config.json"
    array.write_text("[1, 2, 3]", encoding="utf-8")
    config, read = read_global_config(array)
    assert config == {}
    assert read["state"] == STATE_UNREADABLE
    assert "not an object" in read["error"]


def test_t329_04_unreadable_file_is_named(tmp_path):
    """CHK-1047. A directory where a file belongs is unreadable, not empty."""
    directory = tmp_path / "config.json"
    directory.mkdir()
    config, read = read_global_config(directory)
    assert config == {}
    assert read["state"] == STATE_UNREADABLE
    assert "cannot read the file" in read["error"]


def test_t329_05_read_state_is_cached_with_the_config(tmp_path):
    """CHK-1048. A second call cannot disagree about readability."""
    path = tmp_path / "config.json"
    path.write_text('{"mode": "swarm_relay"}', encoding="utf-8")
    config, read = read_global_config(path)
    assert (config, read["state"]) == ({"mode": "swarm_relay"}, STATE_OK)
    path.write_text("{ broken", encoding="utf-8")
    cached, cached_read = read_global_config(path)
    assert cached == {"mode": "swarm_relay"}
    assert cached_read["state"] == STATE_OK
    assert config_read_state(path)["state"] == STATE_OK
    refreshed, refreshed_read = read_global_config(path, force_reload=True)
    assert refreshed == {}
    assert refreshed_read["state"] == STATE_UNREADABLE


# ── T-329-06..08 — the run refuses on an unreadable config ──────────────────


def test_t329_06_pipeline_refuses_unreadable_config(monkeypatch, tmp_path):
    """CHK-1049. No dispatch, no task directory, and the sentence is returned."""
    monkeypatch.chdir(tmp_path)
    import adverge.pipeline.entry as entry

    monkeypatch.setattr(entry, "read_global_config",
                        lambda *a, **k: ({}, {"state": STATE_UNREADABLE,
                                              "path": str(tmp_path / "config.json"),
                                              "error": "invalid JSON at line 1 column 2"}))
    called = []
    monkeypatch.setattr(entry, "_dispatch", lambda *a, **k: called.append(a) or {"status": "ok"})

    result = entry.run_pipeline("t329", "desc", {"mode": "swarm_solo"})

    assert called == []
    assert result["status"] == "error"
    assert result["error"] == "config_unreadable"
    assert "invalid JSON" in result["detail"]
    assert result["config"]["state"] == STATE_UNREADABLE
    assert not (tmp_path / "tasks" / "t329").exists()


def test_t329_07_pipeline_runs_on_absent_config(monkeypatch, tmp_path):
    """CHK-1049. A first run still runs: absent is the documented default."""
    monkeypatch.chdir(tmp_path)
    import adverge.pipeline.entry as entry
    import adverge.v96_wiring as wiring

    monkeypatch.setattr(entry, "read_global_config",
                        lambda *a, **k: ({}, {"state": STATE_ABSENT,
                                              "path": str(tmp_path / "config.json"),
                                              "error": ""}))
    monkeypatch.setattr(entry, "_dispatch", lambda *a, **k: {"status": "ok"})
    monkeypatch.setattr(wiring, "pre_dispatch_gate", lambda *a, **k: None)
    monkeypatch.setattr(wiring, "post_task_observe", lambda *a, **k: None)

    result = entry.run_pipeline("t329b", "desc", {"mode": "swarm_solo"})
    assert result["status"] == "ok"
    assert (tmp_path / "tasks" / "t329b").is_dir()


def test_t329_08_pipeline_runs_on_valid_config(monkeypatch, tmp_path):
    """CHK-1050. The happy path is unchanged when the file parses."""
    monkeypatch.chdir(tmp_path)
    import adverge.pipeline.entry as entry
    import adverge.v96_wiring as wiring

    good = tmp_path / "config.json"
    good.write_text('{"references": {"dir": "shelf"}}', encoding="utf-8")
    monkeypatch.setattr(entry, "read_global_config", lambda *a, **k: read_global_config(good))
    monkeypatch.setattr(entry, "_dispatch", lambda *a, **k: {"status": "ok"})
    monkeypatch.setattr(wiring, "pre_dispatch_gate", lambda *a, **k: None)
    monkeypatch.setattr(wiring, "post_task_observe", lambda *a, **k: None)

    result = entry.run_pipeline("t329c", "desc", {"mode": "swarm_solo"})
    assert result["status"] == "ok"
    assert "references" not in result  # an empty shelf says nothing


# ── T-329-09..12 — the shelf: read failure is not "no text" ─────────────────


def test_t329_09_shelf_add_file_refuses_with_a_sentence(tmp_path):
    """CHK-1051. An unreadable file is a named refusal, not a PermissionError."""
    if os.geteuid() == 0:
        pytest.skip("root reads a 0o000 file; the distinction cannot be exercised")
    store = curated.CuratedStore(tmp_path / "shelf")
    source = tmp_path / "paper.md"
    source.write_text("# A paper\n\n" + "body " * 40, encoding="utf-8")
    source.chmod(0o000)
    try:
        with pytest.raises(curated.ShelfError) as caught:
            store.add_file(source)
    finally:
        source.chmod(0o644)
    assert "could not be read" in str(caught.value)
    assert store.list() == []


def test_t329_10_extraction_failure_is_unreadable_not_attachment_only(tmp_path, monkeypatch):
    """CHK-1051. A read that fails while extracting is a state, not 'no text'."""
    store = curated.CuratedStore(tmp_path / "shelf")
    source = tmp_path / "paper.md"
    source.write_text("# A paper\n\n" + "body " * 40, encoding="utf-8")

    real_read_text = Path.read_text

    def _flaky(self, *args, **kwargs):
        if self.name == "paper.md":
            raise OSError("input/output error")
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _flaky)
    record = store.add_file(source)
    monkeypatch.undo()

    assert record.status == "unreadable"
    assert record.reason.startswith("the file could not be read:")
    assert record.extractor == "none"
    # It stays on the shelf, is not counted as ready, and is not sent.
    assert [r.id for r in store.list(status="unreadable")] == [record.id]
    assert store.stats()["by_status"]["unreadable"] == 1
    assert store.context_for() == []


def test_t329_11_shelf_unsupported_extractor_is_still_attachment_only(tmp_path):
    """CHK-1051. No extractor for a type is not a failure to read."""
    store = curated.CuratedStore(tmp_path / "shelf")
    source = tmp_path / "archive.zip"
    source.write_bytes(b"PK\x03\x04 not really a zip")
    record = store.add_file(source)
    assert record.status == "attachment_only"
    assert record.reason == ""


def test_t329_11_references_context_names_an_unreadable_shelf(tmp_path, monkeypatch):
    """CHK-1052. An unreadable shelf is 'unavailable', not an empty block."""
    from adverge.orchestrator import references_context

    shelf = tmp_path / "shelf"
    shelf.mkdir()
    (shelf / "index.json").write_text("{ not json", encoding="utf-8")
    config = {"references": {"dir": str(shelf)}}

    text, ids, report = references_context("t329", config)
    assert text == ""
    assert ids == []
    assert report["state"] == "unavailable"
    assert "index.json is not valid JSON" in report["reason"]


def test_t329_12_references_context_uses_and_records_a_ready_shelf(tmp_path):
    """CHK-1052. A shelf that contributed is 'used', with the ids it sent."""
    from adverge.orchestrator import references_context

    shelf = tmp_path / "shelf"
    store = curated.CuratedStore(shelf)
    source = tmp_path / "note.md"
    source.write_text("# Note\n\n" + "evidence " * 40, encoding="utf-8")
    record = store.add_file(source)
    config = {"references": {"dir": str(shelf)}}

    text, ids, report = references_context("t329-12", config)
    assert ids == [record.id]
    assert report["state"] == "used"
    assert record.id in text
    assert (shelf / "usage.jsonl").read_text(encoding="utf-8").count(record.id) >= 1

    empty_store = curated.CuratedStore(tmp_path / "empty")
    _, empty_ids, empty_report = references_context("t329-13", {"references": {"dir": str(empty_store.root)}})
    assert empty_ids == []
    assert empty_report["state"] == "empty"


def test_t329_13_pipeline_attaches_the_shelf_report(monkeypatch, tmp_path):
    """CHK-1053. The run record carries the shelf fact; the prompt carries the text."""
    monkeypatch.chdir(tmp_path)
    import adverge.pipeline.entry as entry
    import adverge.v96_wiring as wiring

    shelf = tmp_path / "references"
    store = curated.CuratedStore(shelf)
    source = tmp_path / "note.md"
    source.write_text("# Run note\n\n" + "observation " * 40, encoding="utf-8")
    record = store.add_file(source)

    good = tmp_path / "config.json"
    good.write_text(json.dumps({"references": {"dir": "references"}}), encoding="utf-8")
    monkeypatch.setattr(entry, "read_global_config", lambda *a, **k: read_global_config(good))
    seen = {}

    def _fake_dispatch(mode, task_id, description, config, session, graph, cost):
        seen["description"] = description
        return {"status": "ok"}

    monkeypatch.setattr(entry, "_dispatch", _fake_dispatch)
    monkeypatch.setattr(wiring, "pre_dispatch_gate", lambda *a, **k: None)
    monkeypatch.setattr(wiring, "post_task_observe", lambda *a, **k: None)

    result = entry.run_pipeline("t329d", "desc", {"mode": "swarm_solo"})
    assert result["status"] == "ok"
    assert result["references"]["state"] == "used"
    assert result["references"]["ids"] == [record.id]
    assert record.id in seen["description"]
    assert "observation" in seen["description"]


# ── T-329-14..15 — the probe that could not fail ───────────────────────────


def test_t329_14_layer_allowlist_unreadable_is_not_empty(monkeypatch, tmp_path):
    """CHK-1054. A missing file yields None, and the invariant fails on it."""
    from adverge import doctor

    # The shipped allowlist is resolved from the application root, not the cwd;
    # make the resolver point at a missing file to exercise the unreadable case.
    monkeypatch.setattr(doctor, "readonly_asset",
                        lambda *parts: tmp_path / "missing-layers.yaml")
    assert doctor._allowlist_entries() is None
    assert doctor._allowlist_minimal() is False


def test_t329_15_layer_allowlist_reads_in_its_tree():
    """CHK-1054. In the repository the file reads and the rule is real."""
    from adverge import doctor

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


    root = _repo_root(1)
    assert (root / "adverge/architecture/layers.yaml").is_file()
    entries = doctor._allowlist_entries()
    assert isinstance(entries, list)
    assert doctor._allowlist_minimal() is True


# ── T-329-16..18 — the shelf costs what it says, and names what it lost ────


def test_t329_16_context_reads_only_its_budget(tmp_path):
    """CHK-1055. Filling a 200-character block does not read a 200 KB file whole."""
    store = curated.CuratedStore(tmp_path / "shelf")
    big = tmp_path / "big.md"
    big.write_text("x" * 200_000, encoding="utf-8")
    store.add_file(big)

    report: dict = {}
    blocks = store.context_for(max_chars=200, report=report)
    assert len(blocks) == 1
    assert len(blocks[0]["text"]) == 200
    assert blocks[0]["truncated"] is True
    assert report["chars"] == 200
    assert report["omitted"] == 0


def test_t329_17_ready_item_with_no_text_is_skipped_not_dropped(tmp_path):
    """CHK-1055. A `ready` item whose text file vanished is named."""
    from adverge.orchestrator import references_context

    shelf = tmp_path / "shelf"
    store = curated.CuratedStore(shelf)
    good = tmp_path / "good.md"
    good.write_text("# Good\n\n" + "kept " * 40, encoding="utf-8")
    gone = tmp_path / "gone.md"
    gone.write_text("# Gone\n\n" + "lost " * 40, encoding="utf-8")
    kept = store.add_file(good)
    lost = store.add_file(gone)
    (shelf / "extracted" / ("%s.txt" % lost.id)).unlink()

    _, ids, report = references_context("t329-17", {"references": {"dir": str(shelf)}})
    assert ids == [kept.id]
    assert report["state"] == "used"
    assert report["skipped"] == [lost.id]

    (shelf / "extracted" / ("%s.txt" % kept.id)).unlink()
    _, ids, report = references_context("t329-18", {"references": {"dir": str(shelf)}})
    assert ids == []
    assert report["state"] == "unavailable"
    assert set(report["skipped"]) == {kept.id, lost.id}
    assert "no readable text on disk" in report["reason"]
