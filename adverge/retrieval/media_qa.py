# adverge/retrieval/media_qa.py
"""Structural QA for a generated artifact (B9).

This is not a vision model and does not claim semantic truth. It answers the
questions a file can answer about itself: does it decode, what are its
dimensions/duration/frames, does an SVG carry embedded labels and no external
URL, and what is its hash. The result is a separate status; a structurally valid
video may still be a bad explanation.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict

STATUS_OK = "structure_verified"
STATUS_FAILED = "structure_failed"
STATUS_UNAVAILABLE = "unavailable"


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect_file(path: Path | str, mime: str = "") -> Dict[str, Any]:
    path = Path(path)
    if not path.is_file():
        return {"ok": False, "status": STATUS_FAILED, "reason": "missing_file"}
    out: Dict[str, Any] = {"ok": True, "status": STATUS_OK, "mime": mime,
                           "sha256": _hash(path), "bytes": path.stat().st_size,
                           "reason": ""}
    kind = str(mime or "").lower()
    if "svg" in kind:
        try:
            root = ET.fromstring(path.read_text(encoding="utf-8"))
        except (OSError, ET.ParseError) as exc:
            return {**out, "ok": False, "status": STATUS_FAILED,
                    "reason": "svg_parse:" + type(exc).__name__}
        tag = root.tag.rsplit("}", 1)[-1]
        if tag != "svg":
            return {**out, "ok": False, "status": STATUS_FAILED,
                    "reason": "not_an_svg_root"}
        texts = root.findall(".//{http://www.w3.org/2000/svg}text")
        external = []
        for node in root.iter():
            for key, value in node.attrib.items():
                text = str(value)
                if text.startswith(("http://", "https://")) and "w3.org/2000/svg" not in text:
                    external.append(text[:120])
        out.update({"width": root.get("width"), "height": root.get("height"),
                    "labels": [("".join(t.itertext()) or "").strip() for t in texts][:20],
                    "labels_embedded": bool(texts), "external_urls": external})
        if not texts:
            out.update({"ok": False, "status": STATUS_FAILED,
                        "reason": "no_embedded_labels"})
        if external:
            out.update({"ok": False, "status": STATUS_FAILED,
                        "reason": "external_url"})
        return out
    if "gif" in kind or "png" in kind or "jpeg" in kind or "jpg" in kind:
        try:
            from PIL import Image
            with Image.open(path) as image:
                out.update({"width": image.width, "height": image.height,
                            "format": image.format, "frames": getattr(image, "n_frames", 1)})
                image.verify()
        except Exception as exc:  # noqa: BLE001 - a decode failure is a QA failure
            return {**out, "ok": False, "status": STATUS_FAILED,
                    "reason": "decode:" + type(exc).__name__}
        return out
    if "video" in kind or "mp4" in kind:
        try:
            proc = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=width,height,duration,nb_frames",
                 "-of", "json", str(path)],
                capture_output=True, text=True, timeout=30)
        except FileNotFoundError:
            return {**out, "ok": False, "status": STATUS_UNAVAILABLE,
                    "reason": "ffprobe_missing"}
        except subprocess.TimeoutExpired:
            return {**out, "ok": False, "status": STATUS_FAILED, "reason": "ffprobe_timeout"}
        if proc.returncode != 0:
            return {**out, "ok": False, "status": STATUS_FAILED,
                    "reason": "ffprobe_failed"}
        try:
            stream = (json.loads(proc.stdout or "{}").get("streams") or [{}])[0]
        except ValueError:
            return {**out, "ok": False, "status": STATUS_FAILED, "reason": "ffprobe_json"}
        out.update({"width": stream.get("width"), "height": stream.get("height"),
                    "duration_seconds": stream.get("duration"),
                    "frames": stream.get("nb_frames")})
        if not out["width"] or not out["height"]:
            out.update({"ok": False, "status": STATUS_FAILED, "reason": "no_video_stream"})
        return out
    return out
