"""Recorded multimodal asset ingestion with provenance and compiler inclusion."""
from __future__ import annotations

import base64
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from adverge.paper import assets, compiler, manuscript
from tests.test_paper_figures import PNG, _visual_bundle
from tests.test_paper_variants import _report, method_360_jepa_like


def _video(path: Path) -> Path:
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("ffmpeg/ffprobe are not installed on this host")
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
         "-i", "testsrc=size=64x48:rate=5", "-t", "0.4",
         "-pix_fmt", "yuv420p", str(path)],
        capture_output=True, text=True, timeout=60)
    if proc.returncode != 0 or not path.is_file():
        pytest.skip("ffmpeg cannot encode a test video: " + (proc.stderr or "")[:120])
    return path


def _bundle_with_figure(figure: dict) -> dict:
    bundle = method_360_jepa_like()
    bundle["figures"].append(figure)
    return bundle


def test_ingest_image_records_provenance_and_compiles(tmp_path):
    task = tmp_path / "tasks" / "t1"
    source = tmp_path / "screenshot.png"
    source.write_bytes(PNG)
    record = assets.ingest_asset(
        task, source, asset_id="ui_shot", kind="screenshot",
        caption="Recorded interface screenshot.",
        source_uri="https://user:secret@example.org/run/1",
        captured_at="2026-12-19T10:00:00Z", operator="Ada",
        device="desktop browser", license="CC-BY-4.0",
        notes="dashboard capture")
    digest = hashlib.sha256(PNG).hexdigest()
    assert record["synthetic"] is False
    assert record["media_type"] == "image"
    assert record["kind"] == "screenshot"
    assert record["asset"] == "assets/ui_shot.png"
    assert record["sha256"] == digest
    assert record["width"] == 8 and record["height"] == 8
    assert record["provenance"]["captured_at"] == "2026-12-19T10:00:00Z"
    assert record["provenance"]["operator"] == "Ada"
    assert "secret" not in record["provenance"]["source_uri"]
    assert "[redacted]@" in record["provenance"]["source_uri"]
    stored = task / record["asset"]
    assert stored.is_file()
    manifest = assets.load_manifest(task)
    assert manifest["schema"] == assets.SCHEMA
    assert manifest["counts"]["image"] == 1
    assert assets.get_asset(task, "ui_shot")["sha256"] == digest

    # Idempotent for the same file/id; a different file with the same id conflicts.
    assert assets.ingest_asset(task, source, asset_id="ui_shot")["sha256"] == digest
    other = tmp_path / "other.png"
    other.write_bytes(PNG + b"different")
    with pytest.raises(assets.AssetError) as exc:
        assets.ingest_asset(task, other, asset_id="ui_shot")
    assert exc.value.code == "asset_id_conflict"

    figure = assets.figure_from_asset(record, source=["exp1"])
    built = manuscript.render_manuscript(_report(), _bundle_with_figure(figure),
                                         task_dir=task)
    assert built["blockers"] == [], built["blockers"]
    rendered = next(row for row in built["checks"]["figure_provenance"]["rendered"]
                    if row.get("asset_id") == "ui_shot")
    assert rendered["synthetic"] is False
    assert rendered["kind"] == "image"
    assert rendered["provenance"]["operator"] == "Ada"
    assert "\\includegraphics" in built["tex"]
    assert "Recorded interface screenshot." in built["tex"]
    if shutil.which("pdflatex"):
        result = compiler.compile_tex(built["tex"], tmp_path / "shot.pdf",
                                      resource_dir=task)
        assert result["status"] == "built", result


def test_ingest_video_extracts_poster_records_and_compiles(tmp_path):
    task = tmp_path / "tasks" / "t2"
    source = _video(tmp_path / "rollout.mp4")
    record = assets.ingest_asset(
        task, source, asset_id="robot_run", kind="robot_capture",
        caption="Recorded robot rollout.", source_uri="s3://bucket/run-7.mp4",
        operator="Ada", device="camera rig", license="CC-BY-4.0")
    assert record["synthetic"] is False
    assert record["media_type"] == "video"
    assert record["kind"] == "robot_capture"
    assert record["asset"] == "assets/robot_run.mp4"
    assert record["width"] == 64 and record["height"] == 48
    assert record["duration_seconds"] is not None
    assert record["checks"]["poster"] == "extracted"
    assert record["poster"] and (task / record["poster"]).is_file()
    assert record["poster_sha256"] == hashlib.sha256(
        (task / record["poster"]).read_bytes()).hexdigest()
    assert assets.load_manifest(task)["counts"]["video"] == 1

    figure = assets.figure_from_asset(record, source=["exp1"])
    assert figure["kind"] == "video"
    built = manuscript.render_manuscript(_report(), _bundle_with_figure(figure),
                                         task_dir=task)
    assert built["blockers"] == [], built["blockers"]
    rendered = next(row for row in built["checks"]["figure_provenance"]["rendered"]
                    if row.get("asset_id") == "robot_run")
    assert rendered["kind"] == "video"
    assert rendered["synthetic"] is False
    assert rendered["poster"] == record["poster"]
    assert rendered["poster_sha256"] == record["poster_sha256"]
    assert "\\includegraphics" in built["tex"]
    assert "Recorded video:" in built["tex"]
    if shutil.which("pdflatex"):
        result = compiler.compile_tex(built["tex"], tmp_path / "video.pdf",
                                      resource_dir=task)
        assert result["status"] == "built", result


def test_asset_validation_and_figure_blockers(tmp_path):
    task = tmp_path / "tasks" / "t3"
    bad = tmp_path / "notes.txt"
    bad.write_text("not media", encoding="utf-8")
    with pytest.raises(assets.AssetError) as exc:
        assets.ingest_asset(task, bad)
    assert exc.value.code == "asset_unsupported"
    with pytest.raises(assets.AssetError) as exc:
        assets.ingest_asset(task, tmp_path / "missing.png")
    assert exc.value.code == "asset_source_missing"
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"\x89PNG\r\n\x1a\nnot-a-real-png")
    with pytest.raises(assets.AssetError) as exc:
        assets.ingest_asset(task, broken)
    assert exc.value.code == "asset_invalid_image"

    source = tmp_path / "shot.png"
    source.write_bytes(PNG)
    record = assets.ingest_asset(task, source, asset_id="shot", kind="image")
    figure = assets.figure_from_asset(record, source=["exp1"])
    # Direct path-only video without a poster is blocked, not rendered blank.
    video = _video(tmp_path / "clip.mp4")
    clip_dir = task / "assets"
    shutil.copyfile(video, clip_dir / "clip.mp4")
    no_poster = _bundle_with_figure({
        "id": "vid", "kind": "video", "asset": "assets/clip.mp4",
        "caption": "Video without poster.", "source": ["exp1"],
        "section": "experiments"})
    built = manuscript.render_manuscript(_report(), no_poster, task_dir=task)
    assert "figure_video_no_poster:vid" in built["blockers"]

    # Unknown asset_id and tampered manifest asset are blockers.
    unknown = _bundle_with_figure({"id": "u1", "kind": "image",
                                   "asset_id": "nope", "caption": "Unknown.",
                                   "source": ["exp1"], "section": "experiments"})
    built = manuscript.render_manuscript(_report(), unknown, task_dir=task)
    assert "figure_asset_id_unknown:u1:nope" in built["blockers"]

    (task / record["asset"]).write_bytes(PNG + b"tamper")
    built = manuscript.render_manuscript(_report(), _bundle_with_figure(figure),
                                         task_dir=task)
    assert "figure_asset_hash_mismatch:shot" in built["blockers"]

    # add_figure_to_bundle requires an existing valid bundle.
    with pytest.raises(assets.AssetError) as exc:
        assets.add_figure_to_bundle(tmp_path / "empty", figure)
    assert exc.value.code == "paper_artifacts_missing"
    (task / "paper_artifacts.json").write_text(
        json.dumps(method_360_jepa_like()), encoding="utf-8")
    assets.add_figure_to_bundle(task, figure)
    bundle = json.loads((task / "paper_artifacts.json").read_text(encoding="utf-8"))
    assert any(row.get("asset_id") == "shot" for row in bundle["figures"])


def test_asset_routes_ingest_list_and_export(tmp_path, monkeypatch):
    import research_ux_routes as ux

    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    (task / "report.json").write_text(json.dumps(_report()), encoding="utf-8")
    (task / "research_session.json").write_text("{}", encoding="utf-8")
    (task / "paper_artifacts.json").write_text(
        json.dumps(method_360_jepa_like()), encoding="utf-8")
    code, body = ux.h_research_asset_ingest({
        "task_id": "t", "name": "screenshot.png",
        "content_b64": base64.b64encode(PNG).decode("ascii"),
        "asset_id": "ui_shot", "kind": "screenshot",
        "caption": "Recorded GUI capture.",
        "source_uri": "https://example.org/run/2",
        "captured_at": "2026-12-19T10:00:00Z", "operator": "Ada",
        "add_figure": True, "source_refs": ["exp1"],
        "section": "experiments"})
    assert code == 200, body
    payload = body["payload"]
    assert payload["asset"]["id"] == "ui_shot"
    assert payload["figure"]["asset_id"] == "ui_shot"
    assert (task / "assets" / "ui_shot.png").is_file()

    code, listed = ux.h_research_assets({"task_id": "t"})
    assert code == 200
    assert listed["payload"]["counts"]["total"] == 1
    assert listed["payload"]["assets"][0]["provenance"]["operator"] == "Ada"

    code, exported = ux.h_research_export({"task_id": "t", "format": "tex"})
    assert code == 200, exported
    tex = (task / "report.tex").read_text(encoding="utf-8")
    assert "\\includegraphics" in tex
    assert "Recorded GUI capture." in tex


def test_cli_ingest_asset_adds_figure(tmp_path, monkeypatch, capsys):
    from adverge.retrieval import cli as cli_mod

    task = tmp_path / "t"
    task.mkdir()
    (task / "paper_artifacts.json").write_text(
        json.dumps(method_360_jepa_like()), encoding="utf-8")
    source = tmp_path / "shot.png"
    source.write_bytes(PNG)
    monkeypatch.setattr(cli_mod, "_task_dir_or_none", lambda task_id: task)
    rc = cli_mod.main([
        "ingest-asset", "t", str(source), "--id", "cli_shot",
        "--kind", "screenshot", "--caption", "CLI capture.",
        "--add-figure", "--source-ref", "exp1", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["asset"]["id"] == "cli_shot"
    assert payload["figure"]["asset_id"] == "cli_shot"
    bundle = json.loads((task / "paper_artifacts.json").read_text(encoding="utf-8"))
    assert any(row.get("id") == "cli_shot" for row in bundle["figures"])
    manifest = assets.load_manifest(task)
    assert manifest["assets"][0]["sha256"] == hashlib.sha256(PNG).hexdigest()


def _capture_fixture(tmp_path, name, body):
    path = tmp_path / name
    path.write_text("#!/usr/bin/env python3\n" + body, encoding="utf-8")
    path.chmod(0o755)
    return path


def test_capture_screen_camera_and_url_record_real_provenance(tmp_path):
    task = tmp_path / "tasks" / "capture"
    import base64
    raw = base64.b64encode(PNG).decode("ascii")
    screen = _capture_fixture(
        tmp_path, "screen-tool",
        "import sys, pathlib, base64\n"
        "pathlib.Path(sys.argv[1]).write_bytes(base64.b64decode(%r))\n" % raw)
    record = assets.capture_asset(
        task, "screen", name="desktop.png", tool=str(screen),
        asset_id="screen1", caption="Recorded desktop.", operator="Ada")
    assert record["kind"] == "screenshot"
    assert record["synthetic"] is False
    assert record["capture"]["method"] == "screen"
    assert record["capture"]["tool"] == str(screen)
    assert record["width"] == 8 and record["height"] == 8
    assert (task / record["asset"]).is_file()

    ffmpeg = _capture_fixture(
        tmp_path, "ffmpeg-tool",
        "import sys, pathlib, base64\n"
        "pathlib.Path(sys.argv[-1]).write_bytes(base64.b64decode(%r))\n" % raw)
    camera = assets.capture_asset(
        task, "camera", name="camera.png", ffmpeg_bin=str(ffmpeg),
        asset_id="cam1", caption="Recorded camera frame.")
    assert camera["kind"] == "robot_capture"
    assert camera["capture"]["method"] == "camera"
    assert camera["capture"]["device"] == "/dev/video0"

    chrome = _capture_fixture(
        tmp_path, "chrome-tool",
        "import sys, pathlib, base64\n"
        "out = [a.split('=', 1)[1] for a in sys.argv if a.startswith('--screenshot=')][0]\n"
        "pathlib.Path(out).write_bytes(base64.b64decode(%r))\n" % raw)
    web = assets.capture_asset(
        task, "url", target="https://user:secret@example.org/page",
        name="page.png", chrome_bin=str(chrome), asset_id="web1",
        caption="Recorded page screenshot.")
    assert web["kind"] == "screenshot"
    assert web["capture"]["method"] == "url_screenshot"
    assert web["capture"]["url_host"] == "example.org"
    assert "secret" not in web["provenance"]["source_uri"]
    assert assets.get_asset(task, "web1")["capture"]["method"] == "url_screenshot"


def test_capture_reports_missing_tool_and_invalid_url(tmp_path):
    task = tmp_path / "tasks" / "capture-errors"
    with pytest.raises(assets.AssetError) as exc:
        assets.capture_asset(task, "screen", tool="/definitely/no/such/tool")
    assert exc.value.code == "capture_tool_unavailable"
    with pytest.raises(assets.AssetError) as exc:
        assets.capture_asset(task, "url", target="file:///etc/passwd")
    assert exc.value.code == "capture_url_invalid"
    with pytest.raises(assets.AssetError) as exc:
        assets.capture_asset(task, "bogus")
    assert exc.value.code == "capture_mode_unsupported"


def test_asset_capture_route_uses_capture_and_returns_record(tmp_path, monkeypatch):
    import research_ux_routes as ux

    monkeypatch.setattr(ux, "_task_dir", lambda task_id: tmp_path)
    monkeypatch.setattr(
        assets, "capture_asset",
        lambda task_dir, mode, **kwargs: {"id": "cap1", "kind": "screenshot",
                                          "capture": {"method": mode}})
    code, body = ux.h_research_asset_capture(
        {"task_id": "task", "mode": "screen", "name": "shot.png"})
    assert code == 200
    assert body["payload"]["asset"]["id"] == "cap1"
    assert body["payload"]["asset"]["capture"]["method"] == "screen"
