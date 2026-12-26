# adverge/animation_render.py
"""Isolated SVG animation renderer (G4).

The renderer is optional: it requires Playwright + a Chromium build. When the
dependency is absent it returns ``unavailable`` instead of pretending to render.
It pauses SMIL, seeks ``svg.setCurrentTime(t)`` and captures frames, then encodes
GIF (Pillow) or MP4 (ffmpeg). No model-generated source executes in the console
origin; the render happens in a separate browser page/context.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from .toolchain import ensure_env

WIDTH, HEIGHT = 640, 420


def available() -> Dict[str, Any]:
    ensure_env()
    try:
        import playwright  # noqa: F401
    except Exception:
        return {"ok": False, "reason": "playwright_missing"}
    if not shutil.which("ffmpeg"):
        return {"ok": False, "reason": "ffmpeg_missing"}
    # A Playwright install without its browser cache reports "available" and then
    # fails every render; name the missing piece instead of pretending it works.
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            executable = playwright.chromium.executable_path
        if not Path(executable).is_file():
            return {"ok": False, "reason": "chromium_missing"}
    except Exception:  # noqa: BLE001 - a missing browser is a typed unavailability
        return {"ok": False, "reason": "playwright_browser_missing"}
    return {"ok": True, "reason": ""}


def _capture(svg: str, frames: int, fps: int, out_dir: Path) -> List[Path]:
    ensure_env()
    from playwright.sync_api import sync_playwright
    from .svg_safety import sanitize

    clean = sanitize(svg)
    if not clean["ok"]:
        raise ValueError("unsafe or malformed SVG")
    svg = clean["svg"]
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        page.set_content(svg, wait_until="load")
        page.evaluate("""() => {
            const svg = document.querySelector('svg');
            if (svg && svg.pauseAnimations) { svg.pauseAnimations(); }
        }""")
        for index in range(frames):
            t = index / float(fps)
            page.evaluate("t => { const s = document.querySelector('svg'); if (s && s.setCurrentTime) s.setCurrentTime(t); }", t)
            path = out_dir / ("frame-%03d.png" % index)
            page.screenshot(path=str(path))
            paths.append(path)
        browser.close()
    return paths


def render(svg: str, out_dir: Path | str, frames: int = 12, fps: int = 12,
           make_mp4: bool = True) -> Dict[str, Any]:
    """Render an animated SVG to PNG frames + GIF/MP4; never raises for absence.

    Returns a bounded result: ``status`` is ``rendered`` or ``unavailable``;
    ``frames``/``gif``/``mp4`` are paths when produced.
    """
    root = Path(out_dir)
    check = available()
    if not check["ok"]:
        return {"ok": False, "status": "unavailable", "reason": check["reason"]}
    try:
        frame_paths = _capture(str(svg), max(2, int(frames)), max(1, int(fps)), root)
        result: Dict[str, Any] = {"ok": True, "status": "rendered",
                                  "frames": [str(p) for p in frame_paths]}
        from PIL import Image
        images = [Image.open(path).convert("RGB") for path in frame_paths]
        gif = root / "animation.gif"
        images[0].save(gif, save_all=True, append_images=images[1:],
                       duration=max(20, int(1000 / fps)), loop=0)
        result["gif"] = str(gif)
        if make_mp4:
            mp4 = root / "animation.mp4"
            proc = subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps),
                 "-i", str(root / "frame-%03d.png"), "-c:v", "libx264",
                 "-pix_fmt", "yuv420p", str(mp4)],
                capture_output=True, text=True, timeout=120)
            if proc.returncode == 0 and mp4.is_file():
                result["mp4"] = str(mp4)
        result["metadata"] = {"width": WIDTH, "height": HEIGHT,
                              "frames": len(frame_paths), "fps": fps}
        return result
    except Exception as exc:  # noqa: BLE001 - renderer failure is typed
        return {"ok": False, "status": "failed", "reason": type(exc).__name__ + ": " + str(exc)[:200]}
