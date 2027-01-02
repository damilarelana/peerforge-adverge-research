"""The shared local-engine selector names Strata and carries its context window."""
from __future__ import annotations

import importlib.util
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


def _selector():
    import sys

    path = ROOT / "development" / "code" / "scripts" / "local_engine_selection.py"
    if str(path.parent) not in sys.path:
        sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location("local_engine_selection_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_strata_is_a_known_engine_with_its_loopback_endpoint():
    selector = _selector()
    engines = {row["engine"]: row for row in selector.ENGINES}
    assert engines["strata"]["base_url"] == "http://127.0.0.1:8080"
    assert engines["strata"]["env"] == "STRATA_BASE_URL"


def test_a_loaded_strata_model_carries_its_runtime_window(monkeypatch, tmp_path):
    selector = _selector()
    monkeypatch.setenv("PEERFORGE_LOCAL_ENGINES", str(tmp_path / "selection.json"))
    monkeypatch.setattr(selector, "probe_engine", lambda *args, **kwargs: {
        "engine": "strata", "models": ["qwen4-35b-a3b-compact"],
        "model_contexts": {"qwen4-35b-a3b-compact": 65536},
        "available": True, "reason": None})
    saved = selector.write_selection("strata", "qwen4-35b-a3b-compact")
    assert saved["active"] == {
        "engine": "strata", "model": "qwen4-35b-a3b-compact",
        "base_url": "http://127.0.0.1:8080", "context_window": 32768}
    again = selector.read_selection()
    assert again["active"]["context_window"] == 32768


def test_an_explicit_4k_window_is_stored_as_4k(monkeypatch, tmp_path):
    selector = _selector()
    monkeypatch.setenv("PEERFORGE_LOCAL_ENGINES", str(tmp_path / "selection.json"))
    saved = selector.write_selection("ollama", "small", context_window=4096)
    assert saved["active"]["context_window"] == 4096


def test_an_unknown_window_is_not_stored_as_zero(monkeypatch, tmp_path):
    selector = _selector()
    monkeypatch.setenv("PEERFORGE_LOCAL_ENGINES", str(tmp_path / "selection.json"))
    monkeypatch.setattr(selector, "probe_engine", lambda *args, **kwargs: {
        "engine": "ollama", "models": ["qwen3:8b"], "model_contexts": {},
        "available": True, "reason": None})
    saved = selector.write_selection("ollama", "qwen3:8b")
    assert "context_window" not in saved["active"]
    assert saved["models"]["ollama"] == "qwen3:8b"


def test_ollama_loaded_context_is_read_from_ps(monkeypatch):
    selector = _selector()

    def fake(url, timeout=1.0):
        if url.endswith("/api/tags"):
            return {"models": [{"name": "ornith-1.5:9b"}]}, None
        if url.endswith("/api/ps"):
            return {"models": [{"name": "ornith-1.5:9b",
                                "context_length": 32768}]}, None
        return {"data": [{"id": "ornith-1.5:9b"}]}, None

    monkeypatch.setattr(selector, "_get_json", fake)
    row = selector.probe_engine(selector.ENGINES[0])
    assert row["model_contexts"] == {"ornith-1.5:9b": 8192}


def test_an_unpublished_local_window_is_assumed_4k(monkeypatch):
    selector = _selector()

    def fake(url, timeout=1.0):
        if url.endswith("/api/tags"):
            return {"models": [{"name": "old-local"}]}, None
        if url.endswith("/api/ps"):
            return {"models": []}, None
        return {"data": [{"id": "old-local"}]}, None

    monkeypatch.setattr(selector, "_get_json", fake)
    row = selector.probe_engine(selector.ENGINES[0])
    assert row["model_contexts"] == {"old-local": selector.LOCAL_CONTEXT_UNKNOWN}
    assert row["context_assumed"] == ["old-local"]


def test_vllm_max_model_len_is_read():
    selector = _selector()
    rows = selector._model_rows({"data": [{"id": "v", "max_model_len": 32768}]})
    assert rows == [{"id": "v", "context_window": 32768}]


def test_strata_rows_only_offer_loaded_models():
    selector = _selector()
    rows = selector._strata_rows(
        {"loaded": "inkling-2-mini-sq-20", "variants": [
            {"id": "inkling-2-mini-sq-20", "state": "loaded"},
            {"id": "other", "state": "installed", "contextMax": 262144}]},
        {"data": [{"id": "inkling-2-mini-sq-20", "context_length": 65536}]})
    assert [row["id"] for row in rows] == ["inkling-2-mini-sq-20"]
    assert rows[0]["context_window"] == 65536
