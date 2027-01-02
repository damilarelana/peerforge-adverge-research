"""The final answer chooses media from its data, not from a template."""
from __future__ import annotations

import json
import sys
import zipfile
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

from adverge.retrieval import artifacts


def _report():
    return {
        "task_id": "task-1",
        "question": "compare the evidence",
        "phase": "completed",
        "method": "synthesis",
        "sources": [{"number": i, "title": "Source %d" % i, "retrieved_by": "adapter"}
                    for i in range(1, 4)],
        "claim_source_map": [{"claim_id": "c%04d" % i, "source_number": i,
                              "text": "Claim %d" % i, "verification_status": "grounded"}
                             for i in range(1, 4)],
    }


def _pipeline():
    return {"phase": "completed", "elapsed_seconds": 12,
            "stages": [{"id": str(i), "label": "Stage %d" % i, "status": "complete"}
                       for i in range(1, 9)]}


def test_a_comparison_plans_a_workbook():
    rows = artifacts.plan("compare the evidence", _report(), {}, _pipeline(), "prose")
    kinds = {row["kind"] for row in rows}
    assert "workbook" in kinds
    assert "animation" not in kinds


def test_a_process_question_plans_animation_and_video_when_tools_exist():
    rows = artifacts.plan("show the process steps", _report(), {}, _pipeline(), "prose")
    kinds = {row["kind"] for row in rows}
    assert "animation" in kinds
    if artifacts.available_tools().get("ffmpeg"):
        assert "video" in kinds


def test_build_writes_a_valid_xlsx_and_animation(tmp_path):
    rows = artifacts.build(tmp_path, "show the process steps in a table",
                           _report(), {}, _pipeline(), "prose")
    by_id = {row["id"]: row for row in rows}
    assert by_id["workbook"]["status"] == "built"
    xlsx = Path(by_id["workbook"]["path"])
    with zipfile.ZipFile(xlsx) as z:
        assert "xl/workbook.xml" in z.namelist()
        assert "xl/worksheets/sheet2.xml" in z.namelist()
    assert by_id["animation"]["status"] == "built"
    assert Path(by_id["animation"]["path"]).is_file()
    if "animation_mp4" in by_id:
        assert by_id["animation_mp4"]["status"] == "built"
        assert Path(by_id["animation_mp4"]["path"]).stat().st_size > 1000


def test_the_figure_bundle_is_a_self_contained_html_document(tmp_path):
    rows = artifacts.build(tmp_path, "compare the evidence", _report(), {}, _pipeline())
    bundle = next(row for row in rows if row["id"] == "figure_bundle")
    text = Path(bundle["path"]).read_text(encoding="utf-8")
    assert text.startswith("<!doctype html>")
    assert text.count("<svg") >= 1
    assert "PeerForge figures" in text


def test_a_real_manim_scene_renders_when_manim_is_installed(tmp_path):
    import pytest

    if not artifacts.available_tools().get("manim"):
        pytest.skip("manim is not installed on this host")
    rows = artifacts.build(
        tmp_path, "make a manim mathematical animation",
        {"sources": [], "claim_source_map": []}, {}, _pipeline())
    row = next(item for item in rows if item["id"] == "manim_scene")
    assert row["status"] == "built", row
    assert Path(row["path"]).stat().st_size > 1000


def test_every_planned_artifact_satisfies_the_manifest_contract(tmp_path):
    rows = artifacts.plan("compare the evidence", _report(), {}, _pipeline())
    assert rows
    for row in rows:
        check = artifacts.validate_manifest(row)
        assert check["ok"], (row["id"], check["errors"])
    # A missing caption/alt/source is refused: those are the fields that make a
    # saved artifact self-explanatory and traceable.
    bad = dict(rows[0])
    bad["caption"] = ""
    bad["source"] = {}
    check = artifacts.validate_manifest(bad)
    assert check["ok"] is False
    assert any("caption" in error for error in check["errors"])
    assert any("source" in error for error in check["errors"])


def test_a_built_artifact_has_a_sha256_for_provenance(tmp_path):
    rows = artifacts.build(tmp_path, "compare the evidence", _report(), {}, _pipeline())
    built = next(row for row in rows if row["status"] == "built")
    assert built["sha256"] and len(built["sha256"]) == 64
    assert artifacts.validate_manifest(built)["ok"] is True


def test_the_artifact_preview_route_returns_built_bytes(tmp_path, monkeypatch):
    from gui.backend import research_ux_routes as routes

    task = tmp_path / "task-1"
    task.mkdir()
    (task / "report.json").write_text(json.dumps({
        "task_id": "task-1", "question": "compare the evidence",
        "phase": "completed", "markdown": "# Q", "sources": [
            {"number": 1, "title": "S", "retrieved_by": "web"}],
        "claim_source_map": [],
    }), encoding="utf-8")
    monkeypatch.setattr(routes, "_resolve",
                        lambda body: (task, None))
    status, body, mime, filename = routes.final_output_artifact_response(
        "task-1", "figure_bundle")
    assert status == 200
    assert body.startswith(b"<!doctype html>")
    assert mime == "text/html"
    assert filename == "peerforge-figures.html"
    status, body, mime, _ = routes.final_output_artifact_response(
        "task-1", "does-not-exist")
    assert status == 404


def test_a_penguin_bicycle_request_gets_an_editable_animated_svg(tmp_path):
    rows = artifacts.build(
        tmp_path, "Generate an animated SVG of a penguin riding a bicycle",
        {"task_id": "t", "sources": [], "claim_source_map": []}, {}, {})
    row = next(item for item in rows if item["id"] == "animated_svg")
    assert row["status"] == "built"
    assert row["mime"] == "image/svg+xml"
    svg = Path(row["path"]).read_text(encoding="utf-8")
    assert "<svg" in svg and "animateTransform" in svg
    assert artifacts.validate_manifest(row)["ok"] is True


def test_final_output_reports_the_recorded_source_route(tmp_path, monkeypatch):
    from gui.backend import research_ux_routes as routes

    task = tmp_path / "task-route"
    task.mkdir()
    (task / "report.json").write_text(json.dumps({
        "task_id": task.name, "question": "who is Saitama", "phase": "completed",
        "markdown": "# Q", "sources": [], "claim_source_map": []}), encoding="utf-8")
    (task / "research_session.json").write_text(json.dumps({
        "query_understanding": {
            "domain": "general", "coverage": "all", "ambiguous": True,
            "senses": [{"label": "character", "domain": "humanities"}],
            "source_types": ["web", "academic", "biomedical"],
            "adapters": ["wikipedia", "openalex"], "reason": "multiple senses",
            "tool_plan": {"tools": [{"id": "wikipedia", "available": True}]},
            "controller_plan": {"probes": [{"tool": "wikipedia"}]},
        }}), encoding="utf-8")
    monkeypatch.setattr(routes, "_resolve", lambda body: (task, None))
    status, payload = routes.h_research_final_output({"task_id": task.name})
    assert status == 200
    route = payload["payload"]["source_route"]
    assert route["coverage"] == "all"
    assert route["senses"][0]["label"] == "character"
    assert "wikipedia" in route["adapters"]


def test_a_validated_conjecture_gets_a_self_contained_report_artifact(tmp_path):
    report = {
        "task_id": "t", "sources": [], "claim_source_map": [],
        "question": "is every positive integer even?",
        "conjecture": {
            "statement": "Every positive integer is even",
            "status": "counterexample_verified", "searched_domain": "1..3",
            "evidence": {"witness": 1, "verified_by": "recompute.py"},
        },
    }
    rows = artifacts.plan(report["question"], report, {}, {})
    assert any(row["id"] == "conjecture_report" for row in rows)
    built = artifacts.build(tmp_path, report["question"], report, {}, {})
    row = next(item for item in built if item["id"] == "conjecture_report")
    assert row["status"] == "built"
    svg = Path(row["path"]).read_text(encoding="utf-8")
    assert "counterexample_verified" in svg
    assert "not a proof" in svg
    assert artifacts.validate_manifest(row)["ok"] is True


def test_media_rows_carry_a_reviewed_prompt_and_no_authority():
    rows = artifacts.plan("show the process steps", _report(), {}, _pipeline(), "prose")
    media = [row for row in rows if row["kind"] in ("animation", "video", "image")]
    assert media
    for row in media:
        prompt = row["prompt"]
        assert prompt["advisory"] is True
        assert prompt["authoritative"] is False
        assert prompt["model"] == ""
        assert len(prompt["sha256"]) == 64
        assert prompt["spec"]["kind"] in ("animation", "image")
        assert prompt["spec"]["labels"]
        assert artifacts.validate_manifest(row)["ok"] is True
