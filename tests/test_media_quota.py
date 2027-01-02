"""B8: operator-configured quota tracking; no invented quotas."""
from __future__ import annotations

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

from adverge.retrieval import media_providers as mp


def test_no_config_means_no_quota_limit():
    ledger = mp.UsageLedger({})
    assert ledger.status("qwen_wan")["limited"] is False
    assert ledger.consume("qwen_wan") is True


def test_an_exhausted_provider_is_refused_and_consumption_is_bounded():
    import os
    os.environ["DASHSCOPE_API_KEY"] = "test-only"
    config = {"media": {"free_only": False, "approved_providers": [
        {"provider": "qwen_wan", "task_id": "t"}],
        "quotas": {"qwen_wan": {"limit": 1, "used": 0, "period": "day"}}}}
    ledger = mp.UsageLedger(config)
    assert ledger.consume("qwen_wan") is True
    assert ledger.consume("qwen_wan") is False
    result = mp.resolve_with_quota("image", config, "t", ledger)
    assert result["ok"] is False and result["reason"] == "quota_exhausted"


def test_local_provider_is_not_quota_limited():
    assert mp.resolve_with_quota("animation", {"media": {}})["ok"] is True
