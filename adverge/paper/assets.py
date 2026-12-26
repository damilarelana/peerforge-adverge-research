"""Recorded multimodal asset ingestion with provenance.

This module imports *real/user-supplied* evidence assets (photographs,
screenshots, robot captures and videos) into a task directory and records their
provenance in ``assets/manifest.json``. It never invents visual content: the
caller supplies the file, and the record carries the copied asset's SHA-256,
dimensions/duration, optional poster frame and the supplied provenance fields.

The manuscript compiler resolves figures that name an ingested ``asset_id``
through this manifest, verifies the file digest inside the task directory and
embeds images directly or video poster frames via ``\\includegraphics``.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional
from urllib.parse import urlsplit

from adverge.storage import atomic as _atomic

SCHEMA = "peerforge.asset-provenance/1"
MANIFEST_REL = "assets/manifest.json"
MAX_ASSET_BYTES = 512 * 1024 * 1024
ASSET_KINDS = ("image", "screenshot", "robot_capture", "video")
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".pdf")
VIDEO_EXTENSIONS = (".mp4", ".webm", ".mov", ".m4v", ".mkv", ".avi")
MIME_BY_EXT = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".pdf": "application/pdf",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
    ".m4v": "video/x-m4v",
    ".mkv": "video/x-matroska",
    ".avi": "video/x-msvideo",
}
_SAFE_ID = re.compile(r"[^A-Za-z0-9._-]+")


class AssetError(ValueError):
    """Named refusal while ingesting or referencing a recorded asset."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _safe_text(value: Any, limit: int = 500) -> str:
    text = str(value or "").strip()
    # never copy credentials embedded in a source URL into the manifest
    text = re.sub(r"(://)[^/@\s]+@", r"\1[redacted]@", text)
    return text[:limit]


def _safe_id(value: str) -> str:
    cleaned = _SAFE_ID.sub("-", str(value or "")).strip(".-")[:80]
    return cleaned or "asset"


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_atomic(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(
        ".%s.tmp.%d.%s" % (destination.name, os.getpid(), secrets.token_hex(4)))
    try:
        with open(source, "rb") as src, open(temp, "wb") as dst:
            shutil.copyfileobj(src, dst, length=1024 * 1024)
            dst.flush()
            os.fsync(dst.fileno())
        os.replace(temp, destination)
        _atomic.fsync_dir(destination.parent)
    finally:
        if temp.exists():
            try:
                temp.unlink()
            except OSError:
                pass


def _image_metadata(path: Path, ext: str) -> Dict[str, Any]:
    if ext == ".pdf":
        try:
            head = path.read_bytes()[:5]
        except OSError as exc:
            raise AssetError("asset_unreadable", type(exc).__name__) from exc
        if head != b"%PDF-":
            raise AssetError("asset_invalid_image", "not a PDF")
        return {"mime": "application/pdf", "width": None, "height": None,
                "format": "PDF"}
    try:
        from PIL import Image
    except Exception:  # noqa: BLE001 - decoder optional, format still validated below
        Image = None  # type: ignore[assignment]
    if Image is not None:
        try:
            with Image.open(path) as image:
                image.verify()
            with Image.open(path) as image:
                width, height = image.size
                fmt = str(image.format or ext.lstrip(".").upper())
        except Exception as exc:  # noqa: BLE001
            raise AssetError("asset_invalid_image", type(exc).__name__) from exc
        if width <= 0 or height <= 0:
            raise AssetError("asset_invalid_image", "empty_dimensions")
        return {"mime": MIME_BY_EXT[ext], "width": int(width),
                "height": int(height), "format": fmt}
    # Without Pillow, still check the common magic bytes rather than trusting
    # a filename extension.
    try:
        head = path.read_bytes()[:16]
    except OSError as exc:
        raise AssetError("asset_unreadable", type(exc).__name__) from exc
    if ext == ".png" and not head.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AssetError("asset_invalid_image", "not a PNG")
    if ext in (".jpg", ".jpeg") and not head.startswith(b"\xff\xd8\xff"):
        raise AssetError("asset_invalid_image", "not a JPEG")
    return {"mime": MIME_BY_EXT[ext], "width": None, "height": None,
            "format": ext.lstrip(".").upper()}


def _video_metadata(path: Path, mime: str) -> Dict[str, Any]:
    from adverge.retrieval.media_qa import inspect_file

    result = inspect_file(path, mime)
    status = str(result.get("status") or "")
    if status != "structure_verified" or not result.get("ok"):
        raise AssetError("asset_invalid_video",
                         str(result.get("reason") or status or "probe_failed"))
    width = result.get("width")
    height = result.get("height")
    if not width or not height:
        raise AssetError("asset_invalid_video", "no_video_stream")
    duration = result.get("duration_seconds")
    try:
        duration = float(duration) if duration not in (None, "") else None
    except (TypeError, ValueError):
        duration = None
    frames = result.get("frames")
    try:
        frames = int(frames) if frames not in (None, "") else None
    except (TypeError, ValueError):
        frames = None
    return {"mime": mime, "width": int(width), "height": int(height),
            "duration_seconds": duration, "frames": frames,
            "qa": {key: result.get(key) for key in
                   ("status", "mime", "sha256", "bytes", "reason")}}


def _extract_poster(source: Path, safe_id: str, assets_dir: Path) -> tuple[Optional[str], Optional[dict], str]:
    """Extract the first frame of a recorded video into a PNG poster.

    Returns ``(relative_path, poster_metadata, status)``; a missing ffmpeg or a
    decode failure is recorded honestly as ``unavailable`` rather than faked.
    """
    executable = shutil.which("ffmpeg")
    if not executable:
        return None, None, "unavailable:ffmpeg_missing"
    with tempfile.TemporaryDirectory(prefix="pf-poster-") as directory:
        out = Path(directory) / "poster.png"
        command = [executable, "-v", "error", "-y", "-i", str(source),
                   "-frames:v", "1", "-f", "image2", str(out)]
        try:
            proc = subprocess.run(command, capture_output=True, text=True,
                                  timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return None, None, "unavailable:%s" % type(exc).__name__
        if proc.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
            return None, None, "unavailable:ffmpeg_failed"
        meta = _image_metadata(out, ".png")
        relative = "assets/%s_poster.png" % safe_id
        destination = assets_dir / ("%s_poster.png" % safe_id)
        _copy_atomic(out, destination)
        digest = _hash_file(destination)
        return relative, {"asset": relative, "sha256": digest,
                          "bytes": destination.stat().st_size,
                          "width": meta.get("width"), "height": meta.get("height"),
                          "mime": meta.get("mime")}, "extracted"


def _manifest_path(task_dir: Path) -> Path:
    return task_dir / MANIFEST_REL


def load_manifest(task_dir: Path | str) -> Dict[str, Any]:
    """Read the task asset manifest; an absent file is an empty manifest."""
    path = _manifest_path(Path(task_dir))
    if not path.is_file():
        return {"schema": SCHEMA, "task_id": Path(task_dir).name, "assets": []}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AssetError("asset_manifest_invalid", type(exc).__name__) from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("assets"), list):
        raise AssetError("asset_manifest_invalid", "expected object with assets list")
    return raw


def list_assets(task_dir: Path | str) -> List[Dict[str, Any]]:
    manifest = load_manifest(task_dir)
    return [dict(row) for row in manifest.get("assets") or [] if isinstance(row, Mapping)]


def get_asset(task_dir: Path | str, asset_id: str) -> Optional[Dict[str, Any]]:
    wanted = str(asset_id or "").strip()
    if not wanted:
        return None
    for row in list_assets(task_dir):
        if str(row.get("id") or "") == wanted:
            return row
    return None


def _write_manifest(task_dir: Path, manifest: Mapping[str, Any]) -> None:
    payload = dict(manifest)
    payload["schema"] = SCHEMA
    payload["task_id"] = task_dir.name
    assets = [dict(row) for row in payload.get("assets") or [] if isinstance(row, Mapping)]
    counts = {"total": len(assets)}
    for row in assets:
        media = str(row.get("media_type") or "unknown")
        counts[media] = counts.get(media, 0) + 1
    payload["assets"] = assets
    payload["counts"] = counts
    payload["updated_at"] = _now()
    _atomic.atomic_write_json(_manifest_path(task_dir), payload, sort_keys=True)


def _figure_asset_path(task_dir: Path, relative: str) -> Path:
    root = Path(task_dir).resolve()
    candidate = Path(str(relative or ""))
    if candidate.is_absolute() or any(ch in str(relative) for ch in "{}\n\r"):
        raise AssetError("asset_outside_task", str(relative))
    resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise AssetError("asset_outside_task", str(relative)) from exc
    return resolved


def ingest_asset(task_dir: Path | str, source: Path | str, *,
                 asset_id: Optional[str] = None,
                 kind: Optional[str] = None,
                 caption: str = "",
                 source_uri: str = "",
                 captured_at: str = "",
                 operator: str = "",
                 device: str = "",
                 license: str = "",
                 notes: str = "",
                 poster_source: Optional[Path | str] = None,
                 capture: Optional[Mapping[str, Any]] = None,
                 max_bytes: int = MAX_ASSET_BYTES) -> Dict[str, Any]:
    """Copy one real image/video into ``task_dir/assets`` with provenance.

    Raises :class:`AssetError` with a named code for an unsupported, invalid,
    oversized, duplicate-conflicting or outside-task asset. The record is
    written atomically to ``assets/manifest.json`` and returned.
    """
    root = Path(task_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    source_path = Path(source).expanduser()
    if not source_path.is_file():
        raise AssetError("asset_source_missing", str(source_path))
    size = source_path.stat().st_size
    if size <= 0:
        raise AssetError("asset_empty", source_path.name)
    if size > int(max_bytes):
        raise AssetError("asset_too_large", "%d > %d bytes" % (size, int(max_bytes)))
    ext = source_path.suffix.lower()
    if ext in IMAGE_EXTENSIONS:
        media_type = "image"
        metadata = _image_metadata(source_path, ext)
    elif ext in VIDEO_EXTENSIONS:
        media_type = "video"
        metadata = _video_metadata(source_path, MIME_BY_EXT[ext])
    else:
        raise AssetError("asset_unsupported", ext or "(no extension)")

    requested_kind = str(kind or "").strip().lower()
    if requested_kind and requested_kind not in ASSET_KINDS:
        raise AssetError("asset_kind_unsupported", requested_kind)
    if requested_kind == "video" and media_type != "video":
        raise AssetError("asset_kind_mismatch", "video kind requires a video file")
    if media_type == "video":
        resolved_kind = requested_kind or "video"
    else:
        resolved_kind = requested_kind or "image"

    digest = _hash_file(source_path)
    manifest = load_manifest(root)
    entries = [dict(row) for row in manifest.get("assets") or [] if isinstance(row, Mapping)]
    safe_id = _safe_id(asset_id or source_path.stem)
    for existing in entries:
        if str(existing.get("id") or "") == safe_id:
            if str(existing.get("sha256") or "") == digest:
                return existing
            raise AssetError("asset_id_conflict", safe_id)

    assets_dir = root / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    relative = "assets/%s%s" % (safe_id, ext)
    destination = root / relative
    if destination.exists() and _hash_file(destination) != digest:
        relative = "assets/%s-%s%s" % (safe_id, digest[:8], ext)
        destination = root / relative
    if not destination.exists():
        _copy_atomic(source_path, destination)
    copied_digest = _hash_file(destination)
    if copied_digest != digest:
        raise AssetError("asset_copy_hash_mismatch", safe_id)

    poster_relative: Optional[str] = None
    poster_meta: Optional[Dict[str, Any]] = None
    poster_status = "not_applicable"
    if media_type == "video":
        if poster_source:
            poster_path = Path(poster_source).expanduser()
            if not poster_path.is_file():
                raise AssetError("asset_poster_missing", str(poster_path))
            poster_ext = poster_path.suffix.lower()
            if poster_ext not in (".png", ".jpg", ".jpeg"):
                raise AssetError("asset_poster_unsupported", poster_ext or "(none)")
            poster_meta_local = _image_metadata(poster_path, poster_ext)
            poster_relative = "assets/%s_poster%s" % (safe_id, poster_ext)
            poster_dest = root / poster_relative
            if not poster_dest.exists() or _hash_file(poster_dest) != _hash_file(poster_path):
                _copy_atomic(poster_path, poster_dest)
            poster_meta = {
                "asset": poster_relative,
                "sha256": _hash_file(poster_dest),
                "bytes": poster_dest.stat().st_size,
                "width": poster_meta_local.get("width"),
                "height": poster_meta_local.get("height"),
                "mime": poster_meta_local.get("mime"),
            }
            poster_status = "provided"
        else:
            poster_relative, poster_meta, poster_status = _extract_poster(
                source_path, safe_id, assets_dir)

    record: Dict[str, Any] = {
        "schema": SCHEMA,
        "id": safe_id,
        "kind": resolved_kind,
        "media_type": media_type,
        "asset": relative,
        "sha256": digest,
        "bytes": size,
        "mime": metadata.get("mime") or MIME_BY_EXT[ext],
        "width": metadata.get("width"),
        "height": metadata.get("height"),
        "duration_seconds": metadata.get("duration_seconds"),
        "frames": metadata.get("frames"),
        "poster": poster_relative,
        "poster_sha256": (poster_meta or {}).get("sha256"),
        "poster_bytes": (poster_meta or {}).get("bytes"),
        "poster_width": (poster_meta or {}).get("width"),
        "poster_height": (poster_meta or {}).get("height"),
        "caption": _safe_text(caption),
        "synthetic": False,
        "checks": {
            "structure": "verified",
            "poster": poster_status,
            "video_qa": metadata.get("qa"),
        },
        "provenance": {
            "original_filename": source_path.name,
            "source_uri": _safe_text(source_uri),
            "captured_at": _safe_text(captured_at, 120),
            "operator": _safe_text(operator, 200),
            "device": _safe_text(device, 200),
            "license": _safe_text(license, 200),
            "notes": _safe_text(notes, 1000),
        },
        "capture": {
            str(key): _safe_text(value, 300)
            for key, value in (capture or {}).items()
            if value is not None and str(value) != ""
        },
        "ingested_at": _now(),
    }
    entries.append(record)
    manifest["assets"] = entries
    _write_manifest(root, manifest)
    return dict(record)


def _capture_executable(explicit: str, candidates: tuple, env_key: str) -> str:
    """Resolve a capture binary without shell expansion or network access.

    An explicit path/env override is authoritative: if it is missing or not
    executable, the capture fails closed instead of silently falling through to
    a different tool.
    """
    names = []
    if explicit:
        names.append(str(explicit))
    env_value = os.environ.get(env_key, "").strip()
    if env_value:
        names.append(env_value)
    if not names:
        names.extend(candidates)
    for name in names:
        found = shutil.which(name) if "/" not in str(name) else str(name)
        if found and Path(found).is_file() and os.access(found, os.X_OK):
            return str(found)
    return ""


def _capture_run(command: List[str], *, timeout: int = 60) -> None:
    try:
        proc = subprocess.run(command, capture_output=True, text=True,
                              timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AssetError("capture_failed", "%s:%s" % (type(exc).__name__, str(exc)[:160])) from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise AssetError("capture_failed", (detail[-1] if detail else "exit_%d" % proc.returncode)[:300])


def _capture_screen_file(output: Path, *, tool: str = "") -> Dict[str, Any]:
    executable = _capture_executable(
        tool, ("gnome-screenshot", "grim", "scrot", "import"),
        "PEERFORGE_SCREENSHOT_BIN")
    if not executable:
        raise AssetError("capture_tool_unavailable", "screenshot")
    name = Path(executable).name
    if name == "gnome-screenshot":
        command = [executable, "-f", str(output)]
    elif name == "import":
        command = [executable, "-window", "root", str(output)]
    else:
        command = [executable, str(output)]
    _capture_run(command, timeout=30)
    if not output.is_file() or output.stat().st_size == 0:
        raise AssetError("capture_failed", "screenshot output missing")
    return {"method": "screen", "tool": executable, "device": os.environ.get("DISPLAY", "")}


def _capture_camera_file(output: Path, *, device: str = "/dev/video0",
                         video: bool = False, seconds: float = 3.0,
                         ffmpeg_bin: str = "") -> Dict[str, Any]:
    executable = _capture_executable(
        ffmpeg_bin, ("ffmpeg",), "PEERFORGE_FFMPEG_BIN")
    if not executable:
        raise AssetError("capture_tool_unavailable", "ffmpeg")
    command = [executable, "-v", "error", "-y", "-f", "v4l2", "-i", str(device or "/dev/video0")]
    if video:
        command += ["-t", "%.2f" % max(0.1, float(seconds)), "-an", str(output)]
    else:
        command += ["-frames:v", "1", str(output)]
    _capture_run(command, timeout=max(30, int(float(seconds) * 4) + 10))
    if not output.is_file() or output.stat().st_size == 0:
        raise AssetError("capture_failed", "camera output missing")
    return {"method": "camera_video" if video else "camera",
            "tool": executable, "device": str(device or "/dev/video0"),
            "seconds": float(seconds) if video else None}


def _capture_url_file(output: Path, url: str, *, chrome_bin: str = "",
                      width: int = 1280, height: int = 800) -> Dict[str, Any]:
    parsed = urlsplit(str(url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise AssetError("capture_url_invalid", "http(s) URL with host required")
    executable = _capture_executable(
        chrome_bin,
        ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"),
        "PEERFORGE_CHROME")
    if not executable:
        raise AssetError("capture_tool_unavailable", "chrome")
    command = [executable, "--headless=new", "--disable-gpu", "--no-sandbox",
               "--hide-scrollbars", "--window-size=%d,%d" % (int(width), int(height)),
               "--screenshot=%s" % output, str(url)]
    _capture_run(command, timeout=60)
    if not output.is_file() or output.stat().st_size == 0:
        raise AssetError("capture_failed", "url screenshot output missing")
    return {"method": "url_screenshot", "tool": executable,
            "url_host": parsed.hostname or "", "width": int(width), "height": int(height)}


def capture_asset(task_dir: Path | str, mode: str, *,
                  target: str = "", name: str = "",
                  device: str = "/dev/video0", duration: float = 3.0,
                  width: int = 1280, height: int = 800,
                  tool: str = "", chrome_bin: str = "", ffmpeg_bin: str = "",
                  asset_id: Optional[str] = None, kind: Optional[str] = None,
                  caption: str = "", operator: str = "", license: str = "",
                  notes: str = "", add_figure: bool = False,
                  figure_id: Optional[str] = None, section: str = "experiments",
                  source_refs: Optional[List[str]] = None,
                  max_bytes: int = MAX_ASSET_BYTES) -> Dict[str, Any]:
    """Record a real screen/camera/URL capture and ingest it with provenance."""
    mode = str(mode or "").strip().lower()
    if mode not in ("screen", "camera", "camera_video", "url"):
        raise AssetError("capture_mode_unsupported", mode or "(none)")
    default_name = {
        "screen": "screen.png", "camera": "camera.png",
        "camera_video": "camera.mp4", "url": "page.png",
    }[mode]
    filename = _safe_id(Path(str(name or default_name)).stem) + Path(str(name or default_name)).suffix.lower()
    if not Path(filename).suffix:
        filename += Path(default_name).suffix
    with tempfile.TemporaryDirectory(prefix="pf-capture-") as directory:
        output = Path(directory) / filename
        if mode == "screen":
            meta = _capture_screen_file(output, tool=tool)
            capture_kind = "screenshot"
        elif mode in ("camera", "camera_video"):
            meta = _capture_camera_file(
                output, device=device, video=(mode == "camera_video"),
                seconds=duration, ffmpeg_bin=ffmpeg_bin)
            capture_kind = "video" if mode == "camera_video" else "robot_capture"
        else:
            meta = _capture_url_file(output, target, chrome_bin=chrome_bin,
                                     width=width, height=height)
            capture_kind = "screenshot"
        captured_at = _now()
        if mode == "url":
            source_uri = "capture://url/%s" % target
        elif mode == "screen":
            source_uri = "capture://screen"
        else:
            source_uri = "capture://%s/%s" % (mode, device)
        record = ingest_asset(
            task_dir, output, asset_id=asset_id, kind=kind or capture_kind,
            caption=caption, source_uri=source_uri,
            captured_at=captured_at, operator=operator,
            device=str(meta.get("device") or device or ""),
            license=license, notes=notes, capture=meta, max_bytes=max_bytes)
    if add_figure:
        if not source_refs:
            raise AssetError("figure_source_required",
                             "pass source_refs with add_figure")
        figure = figure_from_asset(record, figure_id=figure_id, caption=caption,
                                   section=section, source=source_refs)
        add_figure_to_bundle(task_dir, figure)
        record = dict(record)
        record["figure"] = figure
    return record


def figure_from_asset(record: Mapping[str, Any], *,
                      figure_id: Optional[str] = None,
                      caption: Optional[str] = None,
                      section: str = "experiments",
                      source: Optional[List[str]] = None) -> Dict[str, Any]:
    """Build a compiler figure spec that references an ingested asset."""
    asset_id = str(record.get("id") or "").strip()
    if not asset_id:
        raise AssetError("asset_record_missing_id")
    media_type = str(record.get("media_type") or "image").lower()
    figure: Dict[str, Any] = {
        "id": str(figure_id or asset_id),
        "kind": "video" if media_type == "video" else "image",
        "asset_id": asset_id,
        "asset": str(record.get("asset") or ""),
        "sha256": str(record.get("sha256") or ""),
        "caption": str(caption or record.get("caption") or "Recorded asset."),
        "section": str(section or "experiments"),
        "source": list(source or []),
    }
    if media_type == "video":
        figure["poster"] = record.get("poster")
        figure["poster_sha256"] = record.get("poster_sha256")
    if record.get("width") and record.get("height"):
        figure["width"] = "0.88\\linewidth"
    return figure


def add_figure_to_bundle(task_dir: Path | str, figure: Mapping[str, Any]) -> Path:
    """Insert/replace one figure in the task's ``paper_artifacts.json``."""
    root = Path(task_dir)
    bundle_path = root / "paper_artifacts.json"
    if not bundle_path.is_file():
        raise AssetError("paper_artifacts_missing", str(bundle_path))
    try:
        bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AssetError("paper_artifacts_invalid", type(exc).__name__) from exc
    if not isinstance(bundle, dict):
        raise AssetError("paper_artifacts_invalid", "expected JSON object")
    figures = [row for row in (bundle.get("figures") or []) if isinstance(row, Mapping)]
    ident = str(figure.get("id") or "")
    replaced = False
    updated: List[Dict[str, Any]] = []
    for row in figures:
        if str(row.get("id") or "") == ident:
            updated.append(dict(figure))
            replaced = True
        else:
            updated.append(dict(row))
    if not replaced:
        updated.append(dict(figure))
    bundle["figures"] = updated
    _atomic.atomic_write_json(bundle_path, bundle, sort_keys=False)
    return bundle_path


__all__ = [
    "ASSET_KINDS", "AssetError", "IMAGE_EXTENSIONS", "MANIFEST_REL",
    "MAX_ASSET_BYTES", "SCHEMA", "VIDEO_EXTENSIONS", "add_figure_to_bundle",
    "capture_asset", "figure_from_asset", "get_asset", "ingest_asset",
    "list_assets", "load_manifest",
]
