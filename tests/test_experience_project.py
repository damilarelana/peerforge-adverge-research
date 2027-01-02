"""H1: the experience project contract, without claiming a renderer."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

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

from adverge import animation_project, experience_project


def test_an_illustrative_project_is_valid_and_round_trips(tmp_path):
    project = experience_project.create(
        "p1", "A cycling bird", intent="explain the motion",
        scene={"title": "A cycling bird", "kind": "animation"})
    path = experience_project.save(project, tmp_path / "p1.json")
    reopened = experience_project.reopen(path)
    assert reopened["valid"]["ok"] is True
    assert reopened["project"]["project_id"] == "p1"
    assert reopened["project"]["claims"] == ["illustrative_animation"]


def test_a_physics_claim_without_a_simulation_contract_is_refused(tmp_path):
    with pytest.raises(ValueError) as error:
        experience_project.create(
            "p2", "A mechanism", claims=["physics_simulation"],
            scene={"kind": "3d"}, behaviour={})
    assert "behaviour.simulation" in str(error.value)

    project = experience_project.create(
        "p2", "A mechanism", claims=["physics_simulation"],
        scene={"kind": "3d"},
        behaviour={"simulation": {
            "state_variables": ["angle", "omega"], "units": "rad, rad/s",
            "dof": 1, "integrator": "semi-implicit-euler", "timestep": 0.002,
            "seed": 7, "validity_checks": ["energy bounded"]}})
    assert experience_project.validate(project.as_dict())["ok"] is True


def test_an_unknown_claim_is_refused():
    with pytest.raises(ValueError):
        experience_project.create("p3", "x", claims=["looks_nice"],
                                  scene={"kind": "3d"})


def test_an_animation_project_wraps_without_losing_its_scene_or_versions(tmp_path):
    scene = {"title": "Penguin", "kind": "animation", "description": "ride",
             "duration_seconds": 4, "loop": True, "frame_rate": 24,
             "aspect_ratio": "16:9", "resolution": "1280x720",
             "subjects": [{"id": "penguin", "actions": ["ride"]},
                          {"id": "bicycle", "actions": ["roll"]}],
             "motion_requirements": ["wheels turn", "legs pedal"],
             "output": {"formats": ["svg"]}}
    animation = animation_project.create("a1", scene)
    animation_project.add_version(animation, "<svg>source</svg>")
    experience = experience_project.from_animation(animation)
    assert experience.scene == scene
    assert len(experience.versions) == 1
    assert experience.claims == ["illustrative_animation"]
    assert experience_project.validate(experience.as_dict())["ok"] is True


def test_a_tampered_schema_is_refused_on_load(tmp_path):
    project = experience_project.create("p4", "x", scene={"kind": "3d"})
    path = experience_project.save(project, tmp_path / "p4.json")
    data = json.loads(path.read_text())
    data["schema_version"] = 99
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        experience_project.load(path)
