"""G1-G3: animation scene contract and programmatic SVG."""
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

from adverge import animation

SCENE = {
    "title": "Penguin riding a bicycle",
    "description": "A penguin pedals a bicycle along a snowy path.",
    "duration_seconds": 8,
    "loop": True,
    "frame_rate": 30,
    "aspect_ratio": "16:9",
    "resolution": "1280x720",
    "subjects": [
        {"id": "penguin", "actions": ["sit_on_bicycle", "hold_handlebars", "pedal"]},
        {"id": "bicycle", "actions": ["wheels_rotate", "crank_rotate", "move_forward"]},
    ],
    "motion_requirements": [
        "feet_remain_aligned_with_pedals",
        "legs_coordinate_with_crank_rotation",
        "wheels_rotate_with_forward_motion",
        "character_identity_remains_consistent",
        "bicycle_geometry_remains_stable",
    ],
    "output": {"formats": ["svg", "mp4", "gif"], "editable_source": True},
}


def test_the_scene_contract_requires_subjects_and_motion():
    assert animation.validate_scene(SCENE)["ok"] is True
    bad = dict(SCENE)
    bad["subjects"] = []
    check = animation.validate_scene(bad)
    assert check["ok"] is False and any("subjects" in e for e in check["errors"])


def test_static_svg_has_bicycle_and_bird_and_embedded_labels():
    svg = animation.render_svg(SCENE, animated=False)
    assert svg.startswith("<svg ")
    assert 'id="bicycle"' in svg and 'id="bird"' in svg
    assert "Penguin riding a bicycle" in svg
    assert "wheels_rotate_with_forward_motion" in svg
    assert "animateTransform" not in svg
    assert "http://" not in svg.replace("http://www.w3.org/2000/svg", "")


def test_animated_svg_has_wheel_crank_and_loop_animation():
    svg = animation.render_svg(SCENE, animated=True)
    assert svg.count("<animateTransform") >= 3
    assert 'repeatCount="indefinite"' in svg
    assert "Programmatic SVG animation" in svg
    # still a single self-contained SVG with embedded labels
    assert svg.startswith("<svg ") and svg.rstrip().endswith("</svg>")
