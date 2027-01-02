"""G4: optional isolated renderer produces real frames/GIF/MP4."""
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

from adverge import animation, animation_render
from tests.test_animation_svg import SCENE


def test_render_returns_typed_unavailable_when_tools_absent():
    if animation_render.available()["ok"]:
        return
    result = animation_render.render(animation.render_svg(SCENE, True), "/tmp/none")
    assert result["ok"] is False
    assert result["status"] == "unavailable"


def test_render_produces_frames_gif_and_mp4(tmp_path):
    if not animation_render.available()["ok"]:
        return
    result = animation_render.render(animation.render_svg(SCENE, True), tmp_path,
                                     frames=4, fps=4)
    assert result["ok"] is True, result
    assert len(result["frames"]) == 4
    assert Path(result["gif"]).is_file()
    assert Path(result["mp4"]).is_file()
    assert Path(result["mp4"]).stat().st_size > 1000
