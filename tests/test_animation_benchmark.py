"""G8 structural half: static/animated penguin bicycle checks."""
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

from adverge import animation_benchmark


def test_the_penguin_bicycle_suite_passes_structurally():
    report = animation_benchmark.run_suite()
    assert report["ok"] is True, report
    assert report["static"]["ok"] is True
    assert report["animated"]["ok"] is True
    assert report["animated"]["motion_elements"] >= 3
    assert report["semantic_visual_review"] == "not_run"


def test_a_missing_bicycle_group_is_a_named_failure():
    from adverge import animation
    scene = {
        "title": "T", "description": "D", "duration_seconds": 2,
        "loop": True, "frame_rate": 10, "aspect_ratio": "16:9",
        "resolution": "100x100", "subjects": [{"id": "bird", "actions": ["fly"]}],
        "motion_requirements": ["x"], "output": {"formats": ["svg"]},
    }
    svg = '<svg xmlns="http://www.w3.org/2000/svg"><g id="bird"/><text>T</text></svg>'
    result = animation_benchmark.structural_check(scene, animated=False, svg=svg)
    assert result["ok"] is False
    assert "missing_group:bicycle" in result["errors"]
