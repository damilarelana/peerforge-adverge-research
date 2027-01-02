"""H2/H4/H5: the scene compiler and the self-contained Three.js player."""
from __future__ import annotations

import re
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

from adverge import experience_runtime  # noqa: E402


def _project():
    return {
        "title": "Two boxes",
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
    }


def test_the_scene_compiles_with_deterministic_defaults():
    scene = experience_runtime.compile_scene(_project())
    assert [row["id"] for row in scene["objects"]] == ["base", "top"]
    assert scene["objects"][1]["scale"] == [1.0, 1.0, 1.0]
    assert len(experience_runtime.scene_digest(scene)) == 64


def test_an_invalid_scene_is_refused():
    bad = _project()
    bad["scene"]["objects"].append({"id": "x", "shape": "teapot"})
    assert experience_runtime.validate_scene(bad["scene"])["ok"] is False
    bad["scene"]["objects"][-1] = {"id": "x", "shape": "box", "color": "red"}
    assert experience_runtime.validate_scene(bad["scene"])["ok"] is False


def test_the_player_is_self_contained_and_has_all_modes():
    document = experience_runtime.player_html(_project())
    assert "THREE" in document and "REVISION" in document
    assert "data-mode=\"live\"" in document and "data-mode=\"source\"" in document
    assert "data-mode=\"teardown\"" in document and "id=\"audio\"" in document
    assert "Content-Security-Policy" in document
    assert "connect-src 'none'" in document
    assert 'src="http' not in document and "href=\"http" not in document
    assert "__PF_SCENE_DIGEST__" in document


def test_the_player_wires_orbit_and_inspection_controls():
    document = experience_runtime.player_html(_project())
    assert "var orbitEnabled = true" in document
    assert 'addEventListener("pointerdown"' in document
    assert 'addEventListener("pointermove"' in document
    assert 'addEventListener("wheel"' in document
    assert "raycaster.intersectObjects(meshes, false)" in document
    assert "Inspect: click an object" in document
    assert 'paused = !animated' in document
    assert 'mode === "playback" || mode === "presentation"' in document
    assert "window.__PF_CAMERA__ = camera" in document
    disabled = _project()
    disabled["interaction"] = {"orbit": False}
    assert "var orbitEnabled = false" in experience_runtime.player_html(disabled)


def test_a_frame_renders_or_is_typed_unavailable(tmp_path):
    result = experience_runtime.render_frame(_project(), tmp_path / "frame.png")
    if not result.get("ok"):
        assert result.get("unavailable") is True
        return
    assert (tmp_path / "frame.png").read_bytes().startswith(b"\x89PNG")


def test_a_playback_clip_records_or_is_typed_unavailable(tmp_path):
    result = experience_runtime.record_video(
        _project(), tmp_path / "clip.webm", duration_ms=300)
    if not result.get("ok"):
        assert result.get("unavailable") is True
        return
    assert result["format"] == "webm"
    assert (tmp_path / "clip.webm").stat().st_size > 0


def test_the_webgpu_player_is_self_contained_and_explicit():
    document = experience_runtime.webgpu_player_html(_project())
    assert "WebGPURenderer" in document
    assert "data:text/javascript;base64," in document
    assert '__PF_RENDERER__="webgpu"' in document
    assert "script-src 'unsafe-inline' data:" in document
    assert 'src="http' not in document


def test_webgpu_render_is_typed_without_a_chrome_path(tmp_path, monkeypatch):
    monkeypatch.setattr(experience_runtime, "_chrome_path", lambda _explicit="": "")
    assert experience_runtime.probe_webgpu("")["unavailable"] is True
    result = experience_runtime.render_webgpu(_project(), tmp_path / "wg.png")
    assert result["unavailable"] is True
    assert result["reason"] == "chrome_path_missing"


def test_the_system_chrome_is_discovered_when_present():
    path = experience_runtime._chrome_path()
    if Path("/usr/bin/google-chrome").is_file():
        assert path == "/usr/bin/google-chrome"
    else:
        assert path == "" or Path(path).is_file()


def test_webgpu_renders_when_a_capable_chrome_is_configured(tmp_path):
    import os
    path = os.environ.get("PEERFORGE_CHROME", "")
    if not path:
        return
    probe = experience_runtime.probe_webgpu(path)
    if not probe.get("ok"):
        assert probe.get("unavailable") is True
        return
    result = experience_runtime.render_webgpu(_project(), tmp_path / "wg.png",
                                              chrome_path=path)
    assert result["ok"] is True
    assert result["renderer"] == "webgpu"
    assert (tmp_path / "wg.png").read_bytes().startswith(b"\x89PNG")
