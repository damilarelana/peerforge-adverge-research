"""Research closure suite: honest checks over local, research and memory modules.

Absolute path:
    /opt/peerforge
"""

from __future__ import annotations

import json
import os

import pytest

from adverge.collaboration.failure_memory import FailureMemory
from adverge.local.local_engine import LocalEngine
from adverge.local.ollama_client import OllamaClient
from adverge.research import complexity_scaler, cross_mode, honest_ceiling, neuro_symbolic


def test_local_engine_starts_disabled():
    engine = LocalEngine()
    report = engine.status()
    assert report["status"] == "disabled"
    assert report["available"] is False


def test_local_engine_enable_missing_binary_refuses(tmp_path):
    engine = LocalEngine()
    report = engine.enable(engine_path=str(tmp_path / "no-such-engine"))
    assert report["status"] == "disabled"
    assert engine.status()["available"] is False


def test_local_engine_run_while_disabled_returns_dict():
    engine = LocalEngine()
    report = engine.run("hello")
    assert report["status"] == "disabled"
    assert report["output"] is None


def test_local_engine_install_reports_unavailable():
    engine = LocalEngine()
    result = engine.install_engine()
    assert result["status"] == "unavailable"
    assert result["available"] is False
    assert result["install_supported"] is False
    assert "engine_path" in " ".join(result["missing"])
    assert "install" in result["operator_path"].lower()
    assert result["doc"].endswith("#enabling-the-engine-cli")
    assert result["status"] != "ok"


def test_local_engine_install_ok_when_binary_is_already_present(tmp_path):
    binary = tmp_path / "fake-engine"
    binary.write_text("#!/bin/sh\necho fake-engine 1.0\n", encoding="utf-8")
    binary.chmod(0o755)
    engine = LocalEngine()
    result = engine.install_engine(engine_path=str(binary))
    assert result["status"] == "ok", result
    assert result["already_present"] is True
    assert result["install_supported"] is False
    assert engine.status()["status"] == "enabled"


def test_ollama_list_models_connection_refused():
    client = OllamaClient(port=1)
    report = client.list_models(timeout=2.0)
    assert report["available"] is False
    assert report["models"] == []


def test_ollama_generate_empty_prompt_errors():
    client = OllamaClient()
    with pytest.raises(ValueError):
        client.generate("m", "   ")


def test_ollama_allowlist_refusal_without_network():
    client = OllamaClient(allowlist=["alpha"])
    report = client.generate("beta", "hello world")
    assert report["completion"] is None
    assert "allowlist" in report["detail"]


def test_neuro_symbolic_rejects_and_explains():
    rules = [neuro_symbolic.range_rule("lr", 0.0, 1.0), neuro_symbolic.enum_rule("opt", ["sgd"])]
    bad = {"lr": 5.0, "opt": "adam"}
    assert neuro_symbolic.is_feasible(bad, rules)["feasible"] is False
    explanation = neuro_symbolic.explain_rejection(bad, rules)
    assert explanation["rejected"] is True
    assert len(explanation["violated"]) == 2


def test_neuro_symbolic_suggest_uses_acquisition():
    rules = [neuro_symbolic.range_rule("x", 0.0, 10.0)]
    trials = [{"params": {"x": 1.0}, "value": 1.0}]
    result = neuro_symbolic.suggest(trials, {"x": (0.0, 10.0)}, rules, n_candidates=16, seed=0)
    assert result["candidate"] is not None
    assert 0.0 <= result["candidate"]["x"] <= 10.0
    assert result["n_feasible"] > 0


def test_cross_mode_explain_trial_real_numbers():
    trials = [
        {"id": "a", "config": {"m": "x"}, "value": 1.0},
        {"id": "b", "config": {"m": "y"}, "value": 3.0},
        {"id": "c", "config": {"m": "x"}, "value": 2.0},
    ]
    report = cross_mode.explain_trial(trials, "b")
    assert report["delta_vs_baseline"] == pytest.approx(1.5)
    assert report["is_best"] is True
    assert report["factor_contributions"]["m"]["contribution"] is not None


def test_cross_mode_distill_preferences_rank_and_empty_error():
    pairs = [({"x": 2.0}, {"x": 0.0}), ({"x": 3.0}, {"x": 1.0})]
    model = cross_mode.distill_preferences(pairs)
    ranked = model["rank"]([{"x": 0.5}, {"x": 5.0}])
    assert ranked[0]["params"] == {"x": 5.0}
    with pytest.raises(ValueError):
        cross_mode.distill_preferences([])


def test_cross_mode_consume_dispatch_and_unknown():
    trials = [
        {"id": "a", "config": {"m": "x"}, "value": 1.0},
        {"id": "b", "config": {"m": "y"}, "value": 2.0},
    ]
    out = cross_mode.consume({"mode": "explain", "trials": trials, "trial_id": "a"})
    assert out["mode"] == "explain"
    with pytest.raises(ValueError):
        cross_mode.consume({"mode": "nope"})


def test_honest_ceiling_seed_ledger_staleness():
    ledger = honest_ceiling.SeedLedger()
    first = ledger.record("r1", 7)
    assert first["stale"] is False
    second = ledger.record("r2", 7)
    assert second["stale"] is True
    repeat = ledger.record("r1", 9)
    assert repeat["stale"] is True


def test_honest_ceiling_sparse_guard_and_conflicts():
    assert honest_ceiling.sparse_guard(2, 5)["promote"] is False
    assert honest_ceiling.sparse_guard(6, 5)["promote"] is True
    report = honest_ceiling.detect_conflicts(
        [{"config": {"a": 1}, "value": 1.0}, {"config": {"a": 1}, "value": 9.0}]
    )
    assert len(report["conflicts"]) == 1


def test_honest_ceiling_select_abstraction_rationale():
    result = honest_ceiling.select_abstraction(
        [{"name": "low", "score": 1.0, "cost": 5.0}, {"name": "high", "score": 2.0, "cost": 1.0}]
    )
    assert result["pick"]["name"] == "high"
    assert "high" in result["rationale"]
    with pytest.raises(ValueError):
        honest_ceiling.select_abstraction([])


def test_complexity_scaler_starts_uncalibrated_and_routes(tmp_path):
    scaler = complexity_scaler.ComplexityScaler()
    assert scaler.status()["status"] == "uncalibrated"
    assert scaler.route(0.1)["tier"] == "simple"
    path = str(tmp_path / "thresholds.json")
    saved = scaler.save(path)
    assert saved["saved"] is True
    assert os.path.exists(path)
    data = json.load(open(path, encoding="utf-8"))
    assert "tiers" in data


def test_complexity_scaler_calibrate_flips_status():
    scaler = complexity_scaler.ComplexityScaler()
    rows = [
        {"complexity": 0.1, "tier": "simple"},
        {"complexity": 0.2, "tier": "simple"},
        {"complexity": 0.3, "tier": "simple"},
        {"complexity": 0.5, "tier": "standard"},
        {"complexity": 0.55, "tier": "standard"},
        {"complexity": 0.6, "tier": "standard"},
    ]
    report = scaler.calibrate(rows, min_samples=3)
    assert report["calibrated"] is True
    assert scaler.status()["status"] == "calibrated"
    short = complexity_scaler.ComplexityScaler().calibrate(rows[:2], min_samples=3)
    assert short["calibrated"] is False


def test_failure_memory_ema_recall_and_persistence(tmp_path):
    path = str(tmp_path / "failures.jsonl")
    memory = FailureMemory(path=path, alpha=1.0, decay=1.0)
    memory.record("crash", 1.0, timestamp=1000.0)
    memory.record("flake", 0.2, timestamp=1000.0)
    top = memory.recall(1, now=1000.0)
    assert top["events"][0]["event"] == "crash"
    fresh = FailureMemory(path=path, alpha=1.0, decay=1.0)
    loaded = fresh.load()
    assert loaded["loaded"] == 2
    assert fresh.recall(2, now=1000.0)["total"] == 2


def test_failure_memory_corrupt_lines_skipped_and_reset(tmp_path):
    path = str(tmp_path / "bad.jsonl")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write('{"event": "ok", "severity": 0.5, "ts": 1.0}\n')
        handle.write("not json at all\n")
        handle.write('{"event": "", "severity": 0.5}\n')
    memory = FailureMemory(path=path)
    report = memory.load()
    assert report["loaded"] == 1
    assert report["skipped_corrupt"] == 2
    cleared = memory.reset(delete_file=True)
    assert cleared["reset"] is True
    assert memory.recall(5)["total"] == 0


# ── GAP-MEM-03: saved searches ─────────────────────────────────────────────


def test_saved_searches_persist_across_a_store_reopen(tmp_path):
    from adverge.references.curated import CuratedStore

    root = tmp_path / "shelf"
    store = CuratedStore(root)
    saved = store.save_search(
        "  semaglutide   MACE ", label="MACE",
        filters={"depth": "deep", "source_types": ["academic"], "breadth": 3})
    assert saved["id"].startswith("ss-")
    assert saved["query"] == "semaglutide MACE"
    assert saved["filters"] == {"depth": "deep", "source_types": ["academic"],
                                "breadth": 3}

    reopened = CuratedStore(root)
    rows = reopened.list_searches()
    assert [row["id"] for row in rows] == [saved["id"]]
    used = reopened.run_search(saved["id"])
    assert used["runs"] == 1 and used["last_run_at"]
    assert not (root / ".lock").exists(), "the lock is released after the write"

    third = CuratedStore(root)
    assert third.list_searches()[0]["runs"] == 1
    third.remove_search(saved["id"])
    assert CuratedStore(root).list_searches() == []


def test_saving_the_same_query_twice_updates_the_bookmark(tmp_path):
    from adverge.references.curated import CuratedStore

    store = CuratedStore(tmp_path / "shelf")
    first = store.save_search("semaglutide MACE")
    again = store.save_search("SEMAGLUTIDE  MACE", label="MACE",
                              filters={"depth": "deep"})
    rows = store.list_searches()
    assert len(rows) == 1, "one query is one bookmark"
    assert again["id"] == first["id"]
    assert again["label"] == "MACE" and again["filters"]["depth"] == "deep"


def test_saved_search_fields_are_bounded_and_the_list_is_capped(tmp_path):
    import pytest

    from adverge.references.curated import (CuratedStore, MAX_SAVED_SEARCHES,
                                            ShelfError)

    store = CuratedStore(tmp_path / "shelf")
    saved = store.save_search(
        "q" * 900, label="l" * 900,
        filters={"depth": "d" * 200, "breadth": 99, "bogus": "x",
                 "run_mode": "live", "source_types": ["t" * 100] * 20})
    assert len(saved["query"]) == 500
    assert len(saved["label"]) == 120
    assert saved["filters"]["depth"] == "d" * 40
    assert "breadth" not in saved["filters"], "out-of-range breadth is dropped"
    assert saved["filters"]["run_mode"] == "live"
    assert len(saved["filters"]["source_types"]) == 7
    assert all(len(value) <= 40 for value in saved["filters"]["source_types"])
    for key in saved["filters"]:
        assert key in ("source_types", "depth", "breadth", "output_format",
                       "run_mode", "category", "mode")

    for index in range(MAX_SAVED_SEARCHES - 1):
        store.save_search("query %d" % index)
    assert len(store.list_searches()) == MAX_SAVED_SEARCHES
    with pytest.raises(ShelfError):
        store.save_search("one more than the cap")
    # At the cap an existing bookmark is still updateable, not a new row.
    assert store.save_search("query 0", label="again")["label"] == "again"
    with pytest.raises(ShelfError):
        store.run_search("ss-unknown")
    with pytest.raises(ShelfError):
        store.remove_search("ss-unknown")


def test_the_saved_search_routes_round_trip(tmp_path, monkeypatch):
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


    sys.path.insert(0, str(_repo_root(2) / "development" / "code" / "gui" / "backend"))
    import references_routes
    from adverge.references.curated import CuratedStore

    store = CuratedStore(tmp_path / "shelf")
    monkeypatch.setattr(references_routes, "_store", lambda: store)

    code, body = references_routes.h_references_search_save(
        {"query": "semaglutide MACE", "label": "MACE",
         "filters": {"depth": "deep"}})
    assert code == 200 and body["payload"]["id"].startswith("ss-")
    saved_id = body["payload"]["id"]

    code, body = references_routes.h_references_search_list(None)
    assert code == 200 and [row["id"] for row in body["payload"]["saved_searches"]] == [saved_id]

    code, body = references_routes.h_references_search_run({"id": saved_id})
    assert code == 200 and body["payload"]["runs"] == 1
    code, body = references_routes.h_references_search_remove({"id": saved_id})
    assert code == 200 and store.list_searches() == []

    code, body = references_routes.h_references_search_save({"query": "  "})
    assert code == 400 and body["fields"] == ["query"]
    code, body = references_routes.h_references_search_run({})
    assert code == 400 and body["fields"] == ["id"]
    code, body = references_routes.h_references_search_remove({"id": "nope"})
    assert code == 404


def test_the_shelf_read_carries_the_saved_searches_and_the_workspace_renders_them(
        tmp_path, monkeypatch):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(_repo_root(2) / "development" / "code" / "gui" / "backend"))
    import references_routes
    from adverge.references.curated import CuratedStore

    store = CuratedStore(tmp_path / "shelf")
    store.save_search("semaglutide MACE")
    monkeypatch.setattr(references_routes, "_store", lambda: store)
    code, body = references_routes.h_references_list(None)
    assert code == 200
    assert body["payload"]["saved_searches"][0]["query"] == "semaglutide MACE"
    assert body["payload"]["stats"]["saved_searches"] == 1

    # `gui/` is application-level; `_repo_root` is the checkout.
    from adverge.paths import app_root
    source = (app_root() / "gui/frontend/sources-workspace.js").read_text(encoding="utf-8")
    assert "data.saved_searches" in source
    assert "renderSearches" in source
    for route in ("/api/v3/references/search/save",
                  "/api/v3/references/search/run",
                  "/api/v3/references/search/remove"):
        assert route in source, route
    assert "pf-src-searches" in source
