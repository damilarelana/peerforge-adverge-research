"""Q23: the sub-2B vision fallback is selected only when qwen is unavailable."""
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

from adverge.decision import backends  # noqa: E402


def test_qwen_is_preferred_when_available(monkeypatch):
    monkeypatch.setattr(backends.OllamaTypedBackend, "available",
                        lambda self: {"ok": True, "reason": ""})
    result = backends.select_vision_backend()
    assert result["model"] == backends.VISION_PREFERRED
    assert result["role"] == "preferred"


def test_the_sub2b_fallback_is_used_only_when_qwen_is_absent(monkeypatch):
    def available(self):
        return {"ok": self.model_id != backends.VISION_PREFERRED,
                "reason": "model_absent" if self.model_id == backends.VISION_PREFERRED else ""}
    monkeypatch.setattr(backends.OllamaTypedBackend, "available", available)
    result = backends.select_vision_backend()
    assert result["model"] == backends.VISION_SUB2B_FALLBACK
    assert result["role"] == "sub2b_fallback"
    assert result["calibration"] == "measured_5_per_class"


def test_no_engine_is_typed(monkeypatch):
    monkeypatch.setattr(backends.OllamaTypedBackend, "available",
                        lambda self: {"ok": False, "reason": "engine_absent"})
    result = backends.select_vision_backend()
    assert result["unavailable"] is True
    assert result["reason"] == "no_vision_backend"
