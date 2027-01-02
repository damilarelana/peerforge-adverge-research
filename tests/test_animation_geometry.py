"""PART 474 — geometry and motion by construction (G2/G3).

The handoff's visual benchmark needed a human-labelled set. The product cannot
require an operator to produce one, so the label is taken from the construction:
the renderer emits wheels at known centres, a crank, legs that end on the pedal
and animation elements of known duration, and those are measurable exactly.
These tests prove the checks pass on the shipped scene and fail, by name, on
each defect they exist to catch.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from adverge import animation, animation_benchmark as bench

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)

SCENE = {
    "title": "Penguin riding a bicycle",
    "description": "A penguin pedals a bicycle along a snowy path.",
    "duration_seconds": 2, "loop": True, "frame_rate": 12,
    "aspect_ratio": "16:9", "resolution": "640x420",
    "subjects": [{"id": "penguin", "actions": ["pedal"]},
                 {"id": "bicycle", "actions": ["wheels_rotate"]}],
    "motion_requirements": ["legs_coordinate_with_crank_rotation"],
    "output": {"formats": ["svg", "mp4"]},
}


def _svg(animated=True):
    return animation.render_svg(SCENE, animated=animated)


def test_t474_01_the_shipped_scene_has_coherent_geometry():
    out = bench.geometry_check(_svg(), animated=True)
    assert out["ok"], out["errors"]
    assert len(out["wheels"]) == 2
    assert out["wheels"][0]["r"] == out["wheels"][1]["r"]
    assert out["wheels"][0]["cy"] == out["wheels"][1]["cy"]
    assert out["pedal_distance"] is not None and out["pedal_distance"] <= 16.0
    assert out["durations"] == ["2s"]
    assert out["motion_elements"] >= 3


def test_t474_02_the_static_figure_keeps_the_same_geometry_without_motion_checks():
    out = bench.geometry_check(_svg(animated=False), animated=False)
    assert out["ok"], out["errors"]
    assert out["motion_elements"] == 0
    assert out["pedal_distance"] is not None


def test_t474_03_a_wheel_radius_mismatch_is_named():
    svg = _svg().replace('cy="320" r="54" fill="none" stroke="#2c3540" stroke-width="8"',
                         'cy="320" r="44" fill="none" stroke="#2c3540" stroke-width="8"', 1)
    out = bench.geometry_check(svg, animated=True)
    assert out["ok"] is False
    assert "wheel_radius_mismatch" in out["errors"], out["errors"]


def test_t474_04_a_crank_outside_the_wheelbase_is_named():
    svg = _svg().replace('cx="300" cy="320" r="16"', 'cx="600" cy="320" r="16"', 1)
    out = bench.geometry_check(svg, animated=True)
    assert "crank_outside_wheelbase" in out["errors"], out["errors"]


def test_t474_05_a_leg_off_the_pedal_is_named_with_the_distance():
    svg = _svg().replace("M250 270 Q270 300 300 320", "M250 270 Q270 300 380 320", 1)
    out = bench.geometry_check(svg, animated=True)
    assert out["ok"] is False
    assert any(error.startswith("leg_not_on_pedal:") for error in out["errors"]), out["errors"]
    assert out["pedal_distance"] and out["pedal_distance"] > 16


def test_t474_06_gear_duration_mismatch_is_named():
    svg = _svg().replace('type="rotate" from="0 440 320" to="360 440 320" dur="2s"',
                         'type="rotate" from="0 440 320" to="360 440 320" dur="3s"', 1)
    out = bench.geometry_check(svg, animated=True)
    assert "gear_duration_mismatch" in out["errors"], out["errors"]


def test_t474_07_a_non_looping_motion_is_named():
    svg = _svg().replace('repeatCount="indefinite"', 'repeatCount="1"')
    out = bench.geometry_check(svg, animated=True)
    assert "motion_not_looping" in out["errors"], out["errors"]


def test_t474_08_an_external_reference_is_named():
    svg = _svg().replace("</svg>", '<image href="https://example.test/x.png"/></svg>')
    out = bench.geometry_check(svg, animated=True)
    assert "external_reference" in out["errors"], out["errors"]


def test_t474_09_a_label_free_scene_is_named():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
           '<g id="bicycle"></g></svg>')
    out = bench.geometry_check(svg, animated=False)
    assert "no_labels" in out["errors"], out["errors"]


def test_t474_10_a_scene_without_a_bicycle_is_measured_for_what_it_declares():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">'
           '<text>chart</text>'
           '<animate attributeName="opacity" values="0;1" dur="1s" '
           'repeatCount="indefinite"/></svg>')
    out = bench.geometry_check(svg, animated=True)
    assert out["ok"], out["errors"]
    assert out["wheels"] == []


# ── rendered-frame motion ────────────────────────────────────────────────


def _frame(colour=(29, 38, 48), size=64, with_orange=True):
    image = Image.new("RGB", (size, size), (250, 250, 252))
    draw = ImageDraw.Draw(image)
    draw.rectangle((8, 8, size - 8, size - 8), fill=colour)
    if with_orange:
        draw.rectangle((16, size - 24, size - 16, size - 16), fill=(255, 138, 61))
    return image


def test_t474_11_identical_looping_frames_have_a_zero_seam_and_stable_identity():
    frames = [_frame() for _ in range(4)]
    out = bench.frame_motion(frames, loop=True)
    assert out["ok"], out["errors"]
    assert out["loop_seam"] == 0.0
    assert out["identity"]["dark"]["cv"] <= 0.0001


def test_t474_12_a_frame_that_loses_the_subject_is_an_identity_failure():
    frames = [_frame(), _frame(), _frame(colour=(250, 250, 252), with_orange=False)]
    out = bench.frame_motion(frames, loop=False)
    assert out["ok"] is False
    assert any(error.startswith(("subject_palette_absent:dark",
                                 "identity_instability:dark"))
               for error in out["errors"]), out["errors"]


def test_t474_13_a_cycle_that_does_not_close_fails_the_seam():
    frames = [_frame(), _frame(colour=(220, 40, 40)), _frame(colour=(40, 80, 220))]
    out = bench.frame_motion(frames, loop=True)
    assert any(error.startswith("loop_seam:") for error in out["errors"]), out["errors"]
