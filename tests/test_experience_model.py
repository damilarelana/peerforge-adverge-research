"""H8/H9/H10/H11/H12/H14: modelling, IK, simulation, audio and compiler."""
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

from adverge import experience_model  # noqa: E402


def _project():
    return {
        "title": "arm",
        "claims": ["physics_simulation"],
        "scene": {"objects": [
            {"id": "base", "shape": "box", "scale": [2, 0.2, 2],
             "position": [0, 0, 0], "color": "#8aa0b4", "label": "Base"},
            {"id": "ball", "shape": "sphere", "scale": [0.5, 0.5, 0.5],
             "position": [0, 2, 0], "color": "#58a6ff", "dynamic": True},
        ]},
        "behaviour": {
            "simulation": {
                "state_variables": ["position", "velocity"],
                "units": "m/kg/s", "dof": 3,
                "integrator": "semi_implicit_euler",
                "timestep": 1 / 60, "seed": 0,
                "validity_checks": ["ground_contact"],
            },
            "ik": {"root": [0, 0, 0], "target": [0.4, 0, 0.3],
                   "upper": 0.5, "lower": 0.5, "bend": 1},
            "audio": [{"at_s": 0.1, "frequency_hz": 330, "duration_ms": 90}],
        },
    }


def test_parts_bom_and_explode_are_deterministic():
    rows = experience_model.parts(_project())
    assert [row["id"] for row in rows] == ["base", "ball"]
    assert rows[1]["mass_kg"] > 0
    bom = experience_model.bom(rows)
    assert sum(row["count"] for row in bom) == 2
    first = experience_model.explode(rows)
    assert first == experience_model.explode(rows)
    assert {row["id"] for row in first} == {"base", "ball"}


def test_two_bone_ik_reaches_and_clamps():
    reach = experience_model.two_bone_ik([0, 0, 0], [0.4, 0, 0.3], 0.5, 0.5)
    assert reach["ok"] is True and reach["clamped"] is False
    far = experience_model.two_bone_ik([0, 0, 0], [10, 0, 0], 0.5, 0.5)
    assert far["ok"] is True and far["clamped"] is True


def test_simulation_is_bounded_and_never_invents_a_contract():
    report = experience_model.simulate(_project(), steps=30)
    assert report["ok"] is True
    assert report["timestep"] == 1 / 60 and report["seed"] == 0
    assert report["frames"][-1]["bodies"][0]["position"][1] >= 0
    missing = dict(_project())
    missing["behaviour"] = {}
    assert experience_model.simulate(missing)["reason"] == "missing_simulation_contract"


def test_audio_and_compiler_are_structured():
    events = experience_model.audio_events(_project())
    assert events[0]["frequency_hz"] == 330
    plan = experience_model.compile_experience(_project())
    assert plan["scene"]["objects"] and plan["bom"] and plan["simulation"]["ok"]


def test_simulation_contract_restitution_gravity_and_player_playback():
    project = _project()
    contract = project["behaviour"]["simulation"]
    contract.update({"gravity": [0, -10, 0], "restitution": 0.5,
                     "damping": 0.05})
    report = experience_model.simulate(project, steps=60)
    assert report["ok"] is True
    assert report["gravity"] == [0.0, -10.0, 0.0]
    assert report["restitution"] == 0.5
    assert report["frames"]
    from adverge import experience_runtime
    scene = experience_runtime.compile_scene(project)
    assert scene["simulation"]["restitution"] == 0.5
    assert len(scene["simulation"]["frames"]) >= 2
    html = experience_runtime.player_html(project)
    assert "applySimulationFrame" in html
    assert "window.__PF_SIMULATION__" in html
