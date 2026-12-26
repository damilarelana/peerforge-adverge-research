"""PART 474 — the construction benchmark's composition and honest absences.

The benchmark's deterministic half is the gate; the vision block is advisory. A
missing renderer or engine is `unavailable`, never a zero score, and a missing
motion artifact fails the deterministic half because motion evidence is part of
G3. These tests keep the composition hermetic: no browser, no model.
"""
import sys
from pathlib import Path

from PIL import Image

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
sys.path.insert(0, str(ROOT / "development" / "code" / "scripts"))

import benchmark_visual_construction as bench  # noqa: E402


def _frames(tmp_path, count=3):
    paths = []
    for index in range(count):
        path = tmp_path / ("f-%02d.png" % index)
        image = Image.new("RGB", (64, 64), (250, 250, 252))
        from PIL import ImageDraw

        draw = ImageDraw.Draw(image)
        draw.rectangle((8, 8, 56, 56), fill=(29, 38, 48))
        draw.rectangle((16, 40, 48, 48), fill=(255, 138, 61))
        image.save(path)
        paths.append(str(path))
    return paths


def test_t474_14_a_missing_renderer_fails_the_deterministic_half(tmp_path, monkeypatch):
    monkeypatch.setattr(bench.animation_render, "render",
                        lambda *a, **k: {"ok": False, "status": "unavailable",
                                         "reason": "playwright_missing"})
    monkeypatch.setattr(bench.OllamaTypedBackend, "available",
                        lambda self: {"ok": False, "reason": "engine_missing"})
    report = bench.run(4, tmp_path)
    assert report["ok"] is False
    assert report["motion"]["status"] == "unavailable"
    assert report["vision"]["unavailable"] is True
    assert "accuracy" not in report["vision"]


def test_t474_15_rendered_frames_plus_an_absent_engine_pass_the_deterministic_half(tmp_path, monkeypatch):
    frames = _frames(tmp_path)
    gif = tmp_path / "animation.gif"
    Image.open(frames[0]).save(gif, save_all=True, append_images=[Image.open(f) for f in frames[1:]])
    mp4 = tmp_path / "animation.mp4"
    mp4.write_bytes(b"fake")
    monkeypatch.setattr(bench.animation_render, "render",
                        lambda *a, **k: {"ok": True, "status": "rendered",
                                         "frames": frames, "gif": str(gif),
                                         "mp4": str(mp4),
                                         "metadata": {"frames": len(frames), "fps": 12}})
    monkeypatch.setattr(bench.media_qa, "inspect_file",
                        lambda path, mime="": {"ok": True, "status": "structure_verified",
                                               "mime": mime})
    monkeypatch.setattr(bench.OllamaTypedBackend, "available",
                        lambda self: {"ok": False, "reason": "engine_missing"})
    report = bench.run(4, tmp_path)
    assert report["ok"] is True, report
    assert report["motion"]["ok"] is True
    assert report["vision"]["unavailable"] is True
    assert report["vision"]["advisory"] is True
