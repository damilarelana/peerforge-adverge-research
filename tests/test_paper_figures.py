"""Complex colour figures, scientific plots and recorded image assets."""
from __future__ import annotations

import base64
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from adverge.paper import compiler, manuscript
from tests.test_paper_variants import _report, method_360_jepa_like

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAAQElEQVR4nGMU0Yi6E3BEZYMNAypg/FAhB2GhyTFCdFgE7IMLvUmoY2BgYMJUCwFMmEI4Je4EHIHagSmKRQfcPgDRQxJlvMihswAAAABJRU5ErkJggg=="
)


def _visual_bundle() -> dict:
    bundle = method_360_jepa_like()
    bundle["figures"].extend([
        {"id": "fig5", "caption": "Recorded surface.", "kind": "surface",
         "z": [[0.1, 0.2, 0.3], [0.4, 0.8, 0.5], [0.3, 0.2, 0.1]],
         "x": [0, 1, 2], "y": [0, 1, 2], "xlabel": "X", "ylabel": "Y",
         "zlabel": "Z", "source": ["exp1"], "section": "experiments"},
        {"id": "fig6", "caption": "Recorded qualitative visual.",
         "kind": "image", "asset": "assets/complex.png",
         "source": ["exp1"], "section": "experiments"},
    ])
    return bundle


def test_complex_colour_figures_and_image_compile(tmp_path):
    task = tmp_path / "tasks" / "t1"
    (task / "assets").mkdir(parents=True)
    (task / "assets" / "complex.png").write_bytes(PNG)
    built = manuscript.render_manuscript(_report(), _visual_bundle(),
                                         task_dir=task)
    assert built["blockers"] == [], built["blockers"]
    assert built["checks"]["paper_ready"] is True
    tex = built["tex"]
    for token in ("\\usepackage{xcolor}", "\\usepackage{pgfplots}",
                  "\\usepackage{graphicx}", "\\begin{axis}", "\\addplot3",
                  "matrix plot*", "\\includegraphics", "error bars/.cd",
                  "fill=blue!75!black", "colormap/viridis"):
        assert token in tex, token
    rendered = built["checks"]["figure_provenance"]["rendered"]
    image = next(row for row in rendered if row.get("kind") == "image")
    assert image["asset"] == "assets/complex.png"
    assert image["sha256"] == hashlib.sha256(PNG).hexdigest()
    assert built["manifest"]["checks"]["figure_provenance"]["rendered"]
    if not shutil.which("pdflatex"):
        pytest.skip("pdflatex is not installed on this host")
    result = compiler.compile_tex(tex, tmp_path / "paper.pdf",
                                  resource_dir=task)
    assert result["status"] == "built", result
    assert result["bytes"] > 10_000


def test_image_asset_requires_existing_inside_task_and_matching_hash(tmp_path):
    task = tmp_path / "tasks" / "t1"
    (task / "assets").mkdir(parents=True)
    asset = task / "assets" / "complex.png"
    asset.write_bytes(PNG)
    digest = hashlib.sha256(PNG).hexdigest()

    missing = _visual_bundle()
    missing["figures"][-1]["asset"] = "assets/missing.png"
    built = manuscript.render_manuscript(_report(), missing, task_dir=task)
    assert "figure_asset_missing:fig6:assets/missing.png" in built["blockers"]
    assert built["checks"]["paper_ready"] is False

    outside = _visual_bundle()
    outside["figures"][-1]["asset"] = "../outside.png"
    built = manuscript.render_manuscript(_report(), outside, task_dir=task)
    assert "figure_asset_outside_task:fig6" in built["blockers"]

    mismatch = _visual_bundle()
    mismatch["figures"][-1]["sha256"] = "0" * 64
    built = manuscript.render_manuscript(_report(), mismatch, task_dir=task)
    assert "figure_asset_hash_mismatch:fig6" in built["blockers"]

    unsupported = _visual_bundle()
    bad = task / "assets" / "complex.svg"
    bad.write_text("<svg/>", encoding="utf-8")
    unsupported["figures"][-1]["asset"] = "assets/complex.svg"
    built = manuscript.render_manuscript(_report(), unsupported, task_dir=task)
    assert "figure_asset_unsupported:fig6:.svg" in built["blockers"]

    without_root = manuscript.render_manuscript(_report(), _visual_bundle())
    assert "figure_asset_no_task_dir:fig6" in without_root["blockers"]

    valid = _visual_bundle()
    valid["figures"][-1]["sha256"] = digest
    built = manuscript.render_manuscript(_report(), valid, task_dir=task)
    assert built["blockers"] == []


def test_invalid_figure_specs_name_blockers_without_fabrication():
    bundle = method_360_jepa_like()
    bundle["figures"] = [
        {"id": "badkind", "kind": "hologram", "source": ["exp1"],
         "section": "experiments"},
        {"id": "ragged", "kind": "heatmap", "matrix": [[1, 2], [3]],
         "source": ["exp1"], "section": "experiments"},
        {"id": "badnum", "kind": "line", "x": [1, 2],
         "series": [{"name": "S", "values": [1, "nan-text"]}],
         "source": ["exp1"], "section": "experiments"},
        {"id": "tiny", "kind": "heatmap", "matrix": [[1, 2]],
         "source": ["exp1"], "section": "experiments"},
    ]
    built = manuscript.render_manuscript(_report(), bundle)
    assert "unsupported_figure_kind:badkind:hologram" in built["blockers"]
    assert "figure_matrix_ragged:ragged" in built["blockers"]
    assert "non_numeric_figure:badnum" in built["blockers"]
    assert "figure_matrix_too_small:tiny" in built["blockers"]
    assert built["checks"]["paper_ready"] is False
    assert "hologram" not in built["tex"]


def _render_bundle() -> dict:
    bundle = method_360_jepa_like()
    bundle["figures"] = [
        {"id": "r1", "caption": "Generated 3D scene.", "kind": "render",
         "generator": "scene3d", "asset": "generated_figures/scene3d.png",
         "source": ["exp1"], "section": "experiments",
         "spec": {"width": 480, "height": 300,
                  "objects": [
                      {"type": "sphere", "center": [0, 0.1, 0],
                       "radius": 1.0, "color": [235, 120, 35]},
                      {"type": "sphere", "center": [-1.4, 0, 0.5],
                       "radius": 0.5, "color": [45, 190, 225]},
                      {"type": "plane", "y": -0.9, "color": [30, 45, 72],
                       "checker": True}],
                  "light": {"position": [3.5, 4.5, 3.0]}}},
        {"id": "r2", "caption": "Generated panorama.", "kind": "render",
         "generator": "panorama", "asset": "generated_figures/pano.png",
         "source": ["exp1"], "section": "experiments",
         "spec": {"width": 640, "height": 320, "seed": 3}},
        {"id": "r3", "caption": "Generated rollout.",
         "kind": "render", "generator": "rollout",
         "asset": "generated_figures/rollout.png",
         "source": ["exp1"], "section": "experiments",
         "spec": {"frames": 4, "poses": [
             {"x": 0, "y": 0, "theta": 0}, {"x": 0.4, "y": 0.3, "theta": 20},
             {"x": 0.9, "y": 0.8, "theta": 45}, {"x": 1.5, "y": 1.0, "theta": 70}],
             "obstacles": [{"x": 0.9, "y": 0.3, "r": 0.2}]}},
    ]
    return bundle


def test_generated_renders_are_synthetic_reproducible_and_compile(tmp_path):
    first = tmp_path / "a"
    second = tmp_path / "b"
    built = manuscript.render_manuscript(_report(), _render_bundle(),
                                         task_dir=first)
    assert built["blockers"] == [], built["blockers"]
    records = [row for row in built["checks"]["figure_provenance"]["rendered"]
               if row.get("kind") == "render"]
    assert {row["generator"] for row in records} == {"scene3d", "panorama", "rollout"}
    assert all(row["synthetic"] is True and row["spec_sha256"] and row["sha256"]
               for row in records)
    assert "\\includegraphics" in built["tex"]
    for name in ("scene3d.png", "pano.png", "rollout.png"):
        assert (first / "generated_figures" / name).is_file()
    second_built = manuscript.render_manuscript(_report(), _render_bundle(),
                                                task_dir=second)
    for name in ("scene3d.png", "pano.png", "rollout.png"):
        assert (first / "generated_figures" / name).read_bytes() == (
            second / "generated_figures" / name).read_bytes()
    if not shutil.which("pdflatex"):
        pytest.skip("pdflatex is not installed on this host")
    result = compiler.compile_tex(built["tex"], tmp_path / "renders.pdf",
                                  resource_dir=first)
    assert result["status"] == "built", result


def test_generated_render_spec_and_path_are_validated(tmp_path):
    missing_root = manuscript.render_manuscript(_report(), _render_bundle())
    assert "figure_render_no_task_dir:r1" in missing_root["blockers"]

    bundle = _render_bundle()
    bundle["figures"][0]["spec"] = {}
    built = manuscript.render_manuscript(_report(), bundle, task_dir=tmp_path)
    assert "figure_render_spec_missing:r1:objects" in built["blockers"]

    bundle = _render_bundle()
    bundle["figures"][1]["spec"] = {"poses": []}
    bundle["figures"][1]["generator"] = "unknown"
    built = manuscript.render_manuscript(_report(), bundle, task_dir=tmp_path)
    assert any(item.startswith("figure_render_unknown_generator:r2:")
               for item in built["blockers"])

    bundle = _render_bundle()
    bundle["figures"][0]["asset"] = "../escape.png"
    built = manuscript.render_manuscript(_report(), bundle, task_dir=tmp_path)
    assert "figure_render_outside_task:r1" in built["blockers"]

    bundle = _render_bundle()
    bundle["figures"][2]["spec"] = {}
    built = manuscript.render_manuscript(_report(), bundle, task_dir=tmp_path)
    assert "figure_render_spec_missing:r3:poses" in built["blockers"]

    bundle = _render_bundle()
    bundle["figures"][0]["asset"] = "generated_figures/scene3d.jpg"
    built = manuscript.render_manuscript(_report(), bundle, task_dir=tmp_path)
    assert "figure_render_unsupported_output:r1" in built["blockers"]


def test_tex_export_route_compiles_complex_bundle_with_image(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux

    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    (task / "assets").mkdir(parents=True)
    (task / "assets" / "complex.png").write_bytes(PNG)
    (task / "report.json").write_text(json.dumps(_report()), encoding="utf-8")
    (task / "research_session.json").write_text("{}", encoding="utf-8")
    (task / "paper_artifacts.json").write_text(
        json.dumps(_visual_bundle()), encoding="utf-8")
    code, body = ux.h_research_export({"task_id": "t", "format": "tex"})
    assert code == 200, body
    assert body["payload"]["paper_ready"] is True
    tex = (task / "report.tex").read_text(encoding="utf-8")
    assert "\\includegraphics" in tex and "\\begin{axis}" in tex
    if shutil.which("pdflatex"):
        code, body = ux.h_research_export({"task_id": "t", "format": "tex_pdf"})
        assert code == 200, body
        assert body["payload"]["bytes"] > 10_000
