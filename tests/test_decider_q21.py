"""Q21: the decider is selected only on a measured accuracy and Brier gain."""
from __future__ import annotations

import importlib.util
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


def _module():
    path = ROOT / "development" / "code" / "scripts" / "benchmark_decider_q21.py"
    spec = importlib.util.spec_from_file_location("q21", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_better_accuracy_and_brier_selects_the_decider():
    module = _module()
    decision = module.select(
        {"ok": True, "accuracy": 0.80, "brier": 0.20},
        {"ok": True, "accuracy": 0.90, "brier": 0.10})
    assert decision["model"] == module.DECIDER
    assert decision["reason"] == "measured_gain"


def test_equal_or_mixed_results_keep_qwen():
    module = _module()
    equal = module.select({"ok": True, "accuracy": 1.0, "brier": 0.1},
                          {"ok": True, "accuracy": 1.0, "brier": 0.1})
    assert equal["model"] == module.QWEN
    assert equal["reason"] == "no_measured_gain"
    mixed = module.select({"ok": True, "accuracy": 0.8, "brier": 0.1},
                          {"ok": True, "accuracy": 0.95, "brier": 0.2})
    assert mixed["model"] == module.QWEN


def test_an_unmeasured_engine_never_wins():
    module = _module()
    assert module.select({"ok": False}, {"ok": False})["model"] == module.QWEN
    assert module.select({"ok": True, "accuracy": 1.0, "brier": 0.1},
                         {"ok": False})["model"] == module.QWEN
