"""A recorded ExperienceProject becomes a console-viewable 3D/simulation artifact."""
from __future__ import annotations

from pathlib import Path

from adverge import experience_project
from adverge.retrieval import artifacts


def _project():
    return {
        "project_id": "viewer-test",
        "title": "Interactive viewer probe",
        "intent": "Inspect a bounded 3D scene",
        "claims": ["interactive_model"],
        "scene": {
            "background": "#0d0d13",
            "camera": {"position": [3, 2, 4], "look_at": [0, 0, 0], "fov": 45},
            "objects": [
                {"id": "base", "shape": "box", "position": [0, 0, 0],
                 "scale": [2, 0.2, 2], "color": "#8aa0b4", "label": "Base"},
                {"id": "top", "shape": "sphere", "position": [0, 0.8, 0],
                 "color": "#58a6ff", "label": "Top"},
            ],
        },
        "behaviour": {},
        "interaction": {"orbit": True},
        "runtime": {"renderer": "three"},
        "assets": [],
        "versions": [],
        "schema_version": 1,
    }


def test_a_recorded_experience_is_planned_and_built_as_interactive_player(tmp_path):
    data = _project()
    experience_project.save(experience_project.ExperienceProject(
        project_id=data["project_id"], title=data["title"], intent=data["intent"],
        scene=data["scene"], behaviour=data["behaviour"],
        interaction=data["interaction"], runtime=data["runtime"],
        claims=data["claims"]), tmp_path / "experience.json")

    rows = artifacts.plan("inspect the model", {}, {}, {}, task_dir=tmp_path)
    planned = next(row for row in rows if row["id"] == "experience_player")
    assert planned["kind"] == "interactive"
    assert planned["mime"] == "text/html"

    built = artifacts.build(tmp_path, "inspect the model", {}, {}, {})
    row = next(item for item in built if item["id"] == "experience_player")
    assert row["status"] == "built"
    assert row["bytes"] > 0
    html = Path(row["path"]).read_text(encoding="utf-8")
    assert "Interactive 3D scene" in html
    assert "THREE" in html
    assert "Content-Security-Policy" in html
    assert "connect-src 'none'" in html
    assert len(row["provenance"]["scene_sha256"]) == 64


def test_the_console_plan_route_sees_the_experience_artifact(tmp_path):
    data = _project()
    experience_project.save(experience_project.ExperienceProject(
        project_id=data["project_id"], title=data["title"], intent=data["intent"],
        scene=data["scene"], behaviour=data["behaviour"],
        interaction=data["interaction"], runtime=data["runtime"],
        claims=data["claims"]), tmp_path / "experience.json")
    from gui.backend import research_ux_routes

    rows = research_ux_routes._run_artifact_plan(tmp_path, {"question": "inspect the model"})
    assert any(row["id"] == "experience_player" and row["kind"] == "interactive"
               for row in rows)
