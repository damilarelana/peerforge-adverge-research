"""The research reader shows the recorded task plan in its route details."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_research_workbench_renders_the_task_plan():
    workbench = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    assert "payload.task_plan" in workbench
    assert "Task plan:" in workbench
    assert "Missing providers:" in workbench


def test_the_final_output_route_serves_the_plan():
    routes = (ROOT / "gui/backend/research_ux_routes.py").read_text(encoding="utf-8")
    assert "def _task_plan" in routes
    assert '"task_plan": _task_plan(task_dir)' in routes
