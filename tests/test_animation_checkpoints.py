"""PART 473 / G7 — the animation checkpoints, in order, with the repair named.

The checkpoints compose shipped validators: the scene contract, the media-prompt
critique, structural file QA and the advisory frame review. These tests exercise
the composition, the failure direction of each checkpoint, the "unavailable is
not a pass" rule, the repair routing (source vs render vs prompt) and the rule
that an advisory model review cannot authorize anything.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from adverge import animation, media_prompts
from adverge import animation_checkpoints as checkpoints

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
    "duration_seconds": 8, "loop": True, "frame_rate": 30,
    "aspect_ratio": "16:9", "resolution": "1280x720",
    "subjects": [{"id": "penguin", "actions": ["pedal"]},
                 {"id": "bicycle", "actions": ["wheels_rotate"]}],
    "motion_requirements": ["legs_coordinate_with_crank_rotation",
                            "wheels_rotate_with_forward_motion"],
    "output": {"formats": ["svg", "mp4"]},
}


def _svg(scene=SCENE, animated=True):
    return animation.render_svg(scene, animated=animated)


# ── the happy path and the default scope ─────────────────────────────────


def test_t473_01_a_valid_scene_and_source_pass_every_required_checkpoint():
    report = checkpoints.review(SCENE, source=_svg(),
                                require=("intent", "scene", "prompt",
                                         "execution", "motion"))
    assert report["ok"], report["checkpoints"]
    assert report["authorized_action"] is False
    assert report["repair"] == {"checkpoint": "", "stage": "", "findings": []}
    for name in ("intent", "scene", "prompt", "execution", "motion"):
        assert report["checkpoints"][name]["ok"] is True, (name, report["checkpoints"][name])
    # No rendered file was supplied, so visual is unavailable — and because it was
    # not required, that is not a failure.
    assert report["checkpoints"]["visual"]["status"] == "unavailable"


def test_t473_02_a_plan_stage_review_does_not_need_artifacts():
    report = checkpoints.review(SCENE)
    assert report["ok"], report["checkpoints"]
    assert report["checkpoints"]["execution"]["status"] == "unavailable"
    assert report["checkpoints"]["visual"]["status"] == "unavailable"


def test_t473_03_the_snapshot_is_stable_and_scene_bound():
    first = checkpoints.review(SCENE)["snapshot"]
    assert first == checkpoints.review(dict(SCENE))["snapshot"]
    changed = dict(SCENE, title="Penguin riding a unicycle")
    assert checkpoints.review(changed)["snapshot"] != first


# ── each checkpoint can fail, and names its repair ───────────────────────


def test_t473_04_intent_names_a_short_description_and_repairs_intent():
    report = checkpoints.review(dict(SCENE, description="A bird."))
    intent = report["checkpoints"]["intent"]
    assert intent["ok"] is False
    assert "intent.description_too_short" in intent["findings"]
    assert report["repair"]["stage"] == "intent"


def test_t473_05_scene_refuses_a_missing_subject_and_repairs_scene():
    report = checkpoints.review(dict(SCENE, subjects=[]))
    scene = report["checkpoints"]["scene"]
    assert scene["ok"] is False
    assert any("subjects" in finding for finding in scene["findings"])
    assert report["repair"]["stage"] == "scene"


def test_t473_06_prompt_review_can_fail_on_a_supplied_spec():
    spec = media_prompts.build("animation", "x", motion=["pedal"])
    broken = dict(spec)
    broken["negative"] = []
    broken["safety"] = []
    report = checkpoints.review(SCENE, prompt_spec=broken)
    prompt = report["checkpoints"]["prompt"]
    assert prompt["ok"] is False, prompt
    assert any("citation" in finding for finding in prompt["findings"])
    assert report["repair"]["stage"] == "prompt"


def test_t473_07_an_external_reference_fails_execution_and_repairs_source():
    svg = _svg().replace("<svg ", '<svg xmlns:xlink="http://www.w3.org/1999/xlink" ', 1)
    svg = svg.replace("</svg>", '<image href="https://example.test/a.png"/></svg>')
    report = checkpoints.review(SCENE, source=svg, require=("intent", "scene", "prompt", "execution"))
    execution = report["checkpoints"]["execution"]
    assert execution["ok"] is False
    assert "execution.external_reference" in execution["findings"]
    assert report["repair"]["stage"] == "source"


def test_t473_08_a_missing_title_label_fails_execution():
    scene = dict(SCENE, title="A very different title")
    report = checkpoints.review(scene, source=_svg(), require=("intent", "scene", "prompt", "execution"))
    assert "execution.title_label_missing" in report["checkpoints"]["execution"]["findings"]
    assert report["repair"]["stage"] == "source"


def test_t473_09_too_few_motion_elements_fails_motion():
    scene = dict(SCENE, subjects=[{"id": "penguin", "actions": ["pedal"]},
                                  {"id": "bicycle", "actions": ["roll"]},
                                  {"id": "hat", "actions": ["wobble"]}])
    source = (('<svg xmlns="http://www.w3.org/2000/svg" width="640" height="420">'
               '<text>Penguin ridi</text>'
               '<animateTransform attributeName="transform" type="rotate" '
               'values="0;360" dur="2s" repeatCount="indefinite"/>'
               '</svg>'))
    report = checkpoints.review(scene, source=source,
                                require=("intent", "scene", "prompt", "execution", "motion"))
    motion = report["checkpoints"]["motion"]
    assert motion["ok"] is False
    assert "motion.too_few_animation_elements" in motion["findings"]
    assert report["repair"]["stage"] == "source"


def test_t473_10_a_non_looping_animation_fails_a_looping_scene():
    svg = _svg().replace('repeatCount="indefinite"', 'repeatCount="1"')
    report = checkpoints.review(SCENE, source=svg,
                                require=("intent", "scene", "prompt", "execution", "motion"))
    assert "motion.loop_not_indefinite" in report["checkpoints"]["motion"]["findings"]


def test_t473_11_a_required_checkpoint_with_no_artifact_fails_and_says_why():
    report = checkpoints.review(SCENE, require=("intent", "scene", "prompt", "execution"))
    execution = report["checkpoints"]["execution"]
    assert execution["status"] == "unavailable"
    assert report["ok"] is False
    assert report["repair"]["checkpoint"] == "execution"
    assert report["repair"]["stage"] == "source"


# ── the visual checkpoint and the advisory boundary ──────────────────────


def test_t473_12_a_file_that_cannot_decode_fails_visual_and_repairs_render(tmp_path):
    bad = tmp_path / "frame.png"
    bad.write_bytes(b"not a png")
    report = checkpoints.review(SCENE, rendered=bad, mime="image/png",
                                require=("intent", "scene", "prompt", "visual"))
    visual = report["checkpoints"]["visual"]
    assert visual["ok"] is False
    assert visual["repair"] == "render"
    assert report["ok"] is False


def test_t473_13_an_advisory_model_review_cannot_turn_a_failure_into_a_pass(tmp_path):
    bad = tmp_path / "frame.png"
    bad.write_bytes(b"not a png")
    report = checkpoints.review(
        SCENE, rendered=bad, mime="image/png",
        advisory={"ok": True, "status": "reviewed", "model": "qwen3-vl:2b-instruct"},
        require=("intent", "scene", "prompt", "visual"))
    assert report["checkpoints"]["visual"]["ok"] is False
    assert report["ok"] is False
    assert report["authorized_action"] is False
    assert report["checkpoints"]["visual"]["advisory"]["authoritative"] is False


def test_t473_14_an_svg_without_labels_repairs_the_source_not_the_render(tmp_path):
    bare = tmp_path / "bare.svg"
    bare.write_text('<svg xmlns="http://www.w3.org/2000/svg"><g id="a"></g></svg>',
                    encoding="utf-8")
    report = checkpoints.review(SCENE, rendered=bare, mime="image/svg+xml",
                                require=("intent", "scene", "prompt", "visual"))
    visual = report["checkpoints"]["visual"]
    assert visual["ok"] is False
    assert visual["repair"] == "source", visual


# ── the CLI ──────────────────────────────────────────────────────────────


def _run(args):
    return subprocess.run([sys.executable, "-m", "peerforge.cli", *args],
                          capture_output=True, text=True, cwd=str(ROOT))


def test_t473_15_the_cli_reports_a_pass_as_json(tmp_path):
    scene = tmp_path / "scene.json"
    scene.write_text(json.dumps(SCENE), encoding="utf-8")
    source = tmp_path / "scene.svg"
    source.write_text(_svg(), encoding="utf-8")
    proc = _run(["animation", "check", "--scene", str(scene),
                 "--source", str(source), "--json"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["checkpoints"]["execution"]["status"] == "pass"


def test_t473_16_the_cli_refuses_an_invalid_scene_with_one_line_and_exit_1(tmp_path):
    scene = tmp_path / "scene.json"
    scene.write_text(json.dumps(dict(SCENE, subjects=[])), encoding="utf-8")
    proc = _run(["animation", "check", "--scene", str(scene)])
    assert proc.returncode == 1
    assert "not ok" in proc.stdout and "scene" in proc.stdout
    assert "subjects must be a non-empty list" in proc.stdout
    assert proc.stderr == ""


def test_t473_17_a_scene_that_is_not_an_object_fails_instead_of_crashing():
    report = checkpoints.review([1, 2, 3])
    assert report["ok"] is False
    assert report["checkpoints"]["scene"]["ok"] is False
    assert "scene is not an object" in " ".join(report["checkpoints"]["scene"]["findings"])


def test_t473_18_an_unknown_requirement_is_a_finding_not_a_silent_pass():
    report = checkpoints.review(SCENE, require=("intent", "scene", "prompt", "motionn"))
    assert report["ok"] is False
    assert "unknown_required:motionn" in report["checkpoints"]["final"]["findings"]
