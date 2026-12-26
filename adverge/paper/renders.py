"""Deterministic procedural renderers for figures that do not arrive as assets.

The manuscript compiler distinguishes:

* ``image`` — a recorded real/qualitative asset supplied by the task;
* ``render`` — a deterministic synthetic visual generated from a declarative
  spec recorded in the paper bundle (``scene3d``, ``panorama``, ``rollout``).

Generated renders are visibly synthetic, never presented as captured data. The
output PNG is written inside the task directory, hashed, and recorded in
``checks.figure_provenance.rendered`` together with the generator version and
spec digest so every visual can be reproduced. No code is executed from the
bundle; only bounded numeric parameters are accepted.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from adverge.storage import atomic

GENERATOR_VERSION = "peerforge-procedural-render/1"
GENERATORS = ("scene3d", "panorama", "rollout")
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")
MAX_PIXELS = 4_000_000


def _blocker(blockers: List[str], code: str) -> None:
    blockers.append(code)


def _num(value: Any, default: float, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return float(default)
    if number != number or number in (float("inf"), float("-inf")):
        return float(default)
    return max(low, min(high, number))


def _int(value: Any, default: int, low: int, high: int) -> int:
    return int(_num(value, default, low, high))


def _vec3(value: Any, default: Sequence[float]) -> List[float]:
    if isinstance(value, (list, tuple)) and len(value) == 3:
        try:
            return [float(value[0]), float(value[1]), float(value[2])]
        except (TypeError, ValueError):
            return list(default)
    return list(default)


def _rgb(value: Any, default: Sequence[float]) -> List[float]:
    result = _vec3(value, default)
    return [max(0.0, min(255.0, item)) for item in result]


def _generator_name(figure: Mapping[str, Any], spec: Mapping[str, Any]) -> str:
    raw = str(figure.get("generator") or spec.get("generator") or "scene3d").strip().lower()
    aliases = {
        "scene": "scene3d", "3d": "scene3d", "render3d": "scene3d",
        "360": "panorama", "equirectangular": "panorama", "pano": "panorama",
        "robot_rollout": "rollout", "trajectory": "rollout",
    }
    return aliases.get(raw, raw)


def _image_bytes_scene(spec: Mapping[str, Any], blockers: List[str],
                       ident: str) -> Optional[bytes]:
    try:
        import numpy as np
        from PIL import Image
    except Exception:  # noqa: BLE001 - optional rendering dependency
        _blocker(blockers, "figure_renderer_unavailable:%s" % ident)
        return None
    width = _int(spec.get("width"), 640, 64, 4096)
    height = _int(spec.get("height"), 400, 64, 4096)
    if width * height > MAX_PIXELS:
        _blocker(blockers, "figure_render_too_large:%s" % ident)
        return None
    objects = spec.get("objects")
    if not isinstance(objects, list) or not objects:
        _blocker(blockers, "figure_render_spec_missing:%s:objects" % ident)
        return None
    camera = np.array(_vec3(spec.get("camera"), [0.0, 1.35, 4.8]), dtype=np.float64)
    target = np.array(_vec3(spec.get("target"), [0.0, 0.0, 0.0]), dtype=np.float64)
    up = np.array(_vec3(spec.get("up"), [0.0, 1.0, 0.0]), dtype=np.float64)
    forward = target - camera
    forward /= np.linalg.norm(forward) or 1.0
    right = np.cross(forward, up)
    right /= np.linalg.norm(right) or 1.0
    true_up = np.cross(right, forward)
    yy, xx = np.mgrid[0:height, 0:width]
    aspect = width / height
    scale = math.tan(math.radians(_num(spec.get("fov"), 45.0, 10.0, 120.0)) / 2.0)
    px = (2.0 * (xx + 0.5) / width - 1.0) * aspect * scale
    py = (1.0 - 2.0 * (yy + 0.5) / height) * scale
    dirs = (forward[None, None, :] + px[..., None] * right +
            py[..., None] * true_up)
    dirs /= np.linalg.norm(dirs, axis=-1, keepdims=True) + 1e-12
    t_best = np.full((height, width), np.inf, dtype=np.float64)
    hit = np.zeros((height, width), dtype=bool)
    normal = np.zeros((height, width, 3), dtype=np.float64)
    base_color = np.zeros((height, width, 3), dtype=np.float64)
    shininess = np.full((height, width), 32.0, dtype=np.float64)
    emissive = np.zeros((height, width), dtype=bool)
    parsed: List[Dict[str, Any]] = []
    for raw in objects:
        if not isinstance(raw, Mapping):
            continue
        kind = str(raw.get("type") or "sphere").lower()
        color = np.array(_rgb(raw.get("color"), [220.0, 120.0, 60.0]), dtype=np.float64)
        if kind == "sphere":
            center = np.array(_vec3(raw.get("center"), [0.0, 0.0, 0.0]), dtype=np.float64)
            radius = _num(raw.get("radius"), 0.5, 0.01, 20.0)
            oc = camera - center
            b = 2.0 * np.sum(oc[None, None, :] * dirs, axis=-1)
            c = float(np.dot(oc, oc) - radius * radius)
            disc = b * b - 4.0 * c
            root = np.sqrt(np.maximum(0.0, disc))
            t0 = (-b - root) / 2.0
            t1 = (-b + root) / 2.0
            t = np.where(t0 > 1e-6, t0, t1)
            mask = (disc > 0.0) & (t > 1e-6) & (t < t_best)
            if np.any(mask):
                p = camera[None, None, :] + dirs * t[..., None]
                n = (p - center[None, None, :]) / radius
                t_best = np.where(mask, t, t_best)
                normal = np.where(mask[..., None], n, normal)
                base_color = np.where(mask[..., None], color, base_color)
                shininess = np.where(mask, _num(raw.get("shininess"), 40.0, 1.0, 512.0), shininess)
                emissive = np.where(mask, bool(raw.get("emissive")), emissive)
                hit = hit | mask
            parsed.append({"type": "sphere", "center": center, "radius": radius})
        elif kind == "plane":
            plane_y = _num(raw.get("y"), -1.0, -50.0, 50.0)
            denom = dirs[..., 1]
            t = np.where(np.abs(denom) > 1e-8, (plane_y - camera[1]) / denom, np.inf)
            mask = (t > 1e-6) & (t < t_best)
            if np.any(mask):
                p = camera[None, None, :] + dirs * t[..., None]
                checker = bool(raw.get("checker"))
                if checker:
                    ix = np.floor(p[..., 0] * 1.2).astype(np.int64)
                    iz = np.floor(p[..., 2] * 1.2).astype(np.int64)
                    tile = ((ix + iz) & 1) == 0
                    color_grid = np.where(tile[..., None], color, color * 0.62)
                else:
                    color_grid = np.broadcast_to(color, (height, width, 3))
                t_best = np.where(mask, t, t_best)
                normal = np.where(mask[..., None], np.array([0.0, 1.0, 0.0]), normal)
                base_color = np.where(mask[..., None], color_grid, base_color)
                shininess = np.where(mask, 18.0, shininess)
                hit = hit | mask
            parsed.append({"type": "plane", "y": plane_y})
    if not np.any(hit):
        _blocker(blockers, "figure_render_empty:%s" % ident)
        return None
    light = spec.get("light") if isinstance(spec.get("light"), Mapping) else {}
    light_pos = np.array(_vec3(light.get("position"), [3.5, 4.5, 3.0]), dtype=np.float64)
    light_color = np.array(_rgb(light.get("color"), [255.0, 245.0, 225.0]), dtype=np.float64)
    ambient = _num(light.get("ambient"), 0.16, 0.0, 1.0)
    hit_t = np.where(hit, t_best, 0.0)
    p = camera[None, None, :] + dirs * hit_t[..., None]
    n = normal / (np.linalg.norm(normal, axis=-1, keepdims=True) + 1e-12)
    light_vec = light_pos[None, None, :] - p
    light_dist = np.linalg.norm(light_vec, axis=-1, keepdims=True) + 1e-12
    light_dir = light_vec / light_dist
    diffuse = np.clip(np.sum(n * light_dir, axis=-1), 0.0, 1.0)
    shadow = np.ones((height, width), dtype=np.float64)
    for obj in parsed:
        if obj["type"] == "sphere":
            oc = (p + n * 1e-4) - obj["center"][None, None, :]
            b = 2.0 * np.sum(oc * light_dir, axis=-1)
            c = np.sum(oc * oc, axis=-1) - obj["radius"] * obj["radius"]
            disc = b * b - 4.0 * c
            root = np.sqrt(np.maximum(0.0, disc))
            t0 = (-b - root) / 2.0
            blocked = (disc > 0.0) & (t0 > 1e-4)
            shadow = np.where(blocked, 0.0, shadow)
    view_dir = -dirs
    half_vec = light_dir + view_dir
    half_vec /= np.linalg.norm(half_vec, axis=-1, keepdims=True) + 1e-12
    specular = np.power(np.clip(np.sum(n * half_vec, axis=-1), 0.0, 1.0), shininess)
    lit = base_color * (ambient + 0.95 * diffuse[..., None] * shadow[..., None])
    lit += light_color[None, None, :] * (0.22 * specular[..., None] * shadow[..., None])
    lit = np.where(emissive[..., None], base_color * 1.15, lit)
    background = spec.get("background") if isinstance(spec.get("background"), Mapping) else {}
    top = np.array(_rgb(background.get("top"), [8.0, 16.0, 38.0]), dtype=np.float64)
    bottom = np.array(_rgb(background.get("bottom"), [22.0, 42.0, 68.0]), dtype=np.float64)
    t_bg = (yy / max(1, height - 1))[..., None]
    bg = top[None, None, :] * (1.0 - t_bg) + bottom[None, None, :] * t_bg
    image = np.where(hit[..., None], lit, bg)
    image = np.clip(np.power(np.clip(image, 0.0, 255.0) / 255.0, 1.0 / 1.15) * 255.0, 0.0, 255.0)
    pil = Image.fromarray(image.astype(np.uint8), mode="RGB")
    buffer = io.BytesIO()
    pil.save(buffer, format="PNG")
    return buffer.getvalue()


def _image_bytes_panorama(spec: Mapping[str, Any], blockers: List[str],
                          ident: str) -> Optional[bytes]:
    try:
        import numpy as np
        from PIL import Image, ImageDraw
    except Exception:  # noqa: BLE001
        _blocker(blockers, "figure_renderer_unavailable:%s" % ident)
        return None
    width = _int(spec.get("width"), 1024, 128, 4096)
    height = _int(spec.get("height"), 512, 64, 2048)
    if width * height > MAX_PIXELS:
        _blocker(blockers, "figure_render_too_large:%s" % ident)
        return None
    seed = _int(spec.get("seed"), 7, -100000, 100000)
    yy, xx = np.mgrid[0:height, 0:width]
    lon = ((xx + 0.5) / width) * 2.0 * math.pi - math.pi
    lat = math.pi / 2.0 - ((yy + 0.5) / height) * math.pi
    horizon = _num(spec.get("horizon"), 0.02, -1.0, 1.0)
    ridge = (horizon + 0.045 * np.sin(lon * 3.0 + seed * 0.13) +
             0.025 * np.sin(lon * 8.0 - seed * 0.27) +
             0.012 * np.sin(lon * 19.0 + seed * 0.41))
    ground = lat < ridge
    sky_top = np.array(_rgb(spec.get("sky_top"), [8.0, 18.0, 48.0]), dtype=np.float64)
    sky_bottom = np.array(_rgb(spec.get("sky_bottom"), [70.0, 125.0, 170.0]), dtype=np.float64)
    ground_color = np.array(_rgb(spec.get("ground"), [10.0, 30.0, 38.0]), dtype=np.float64)
    t_sky = np.clip((lat / (math.pi / 2.0) + 1.0) / 2.0, 0.0, 1.0)
    sky = sky_top[None, None, :] * t_sky[..., None] + sky_bottom[None, None, :] * (1.0 - t_sky[..., None])
    g_t = np.clip((ridge - lat) * 2.5, 0.0, 1.0)
    ground_rgb = ground_color[None, None, :] * (1.0 - 0.45 * g_t[..., None])
    img = np.where(ground[..., None], ground_rgb, sky)
    sun = spec.get("sun") if isinstance(spec.get("sun"), Mapping) else {}
    sun_lon = _num(sun.get("lon"), 0.55, -math.pi, math.pi)
    sun_lat = _num(sun.get("lat"), 0.24, -1.2, 1.2)
    dot = (np.cos(lat) * np.cos(lon) * math.cos(sun_lat) * math.cos(sun_lon) +
           np.cos(lat) * np.sin(lon) * math.cos(sun_lat) * math.sin(sun_lon) +
           np.sin(lat) * math.sin(sun_lat))
    glow = np.clip((dot - 0.55) / 0.45, 0.0, 1.0)
    sun_color = np.array(_rgb(sun.get("color"), [255.0, 190.0, 90.0]), dtype=np.float64)
    img = np.clip(img + (glow[..., None] ** 2.5) * sun_color[None, None, :] * 0.95, 0.0, 255.0)
    # Spherical coordinate grid.
    grid = np.zeros((height, width), dtype=bool)
    for lat_line in (-0.6, -0.3, 0.0, 0.3, 0.6):
        grid |= np.abs(lat - lat_line) < (math.pi / height) * 0.55
    for lon_line in range(-3, 4):
        grid |= np.abs(lon - lon_line * math.pi / 4.0) < (2.0 * math.pi / width) * 0.35
    grid_color = np.array(_rgb(spec.get("grid_color"), [90.0, 190.0, 220.0]), dtype=np.float64)
    img = np.where(grid[..., None], img * 0.58 + grid_color[None, None, :] * 0.42, img)
    pil = Image.fromarray(np.clip(img, 0.0, 255.0).astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(pil)
    # Deterministic star field above the horizon.
    for i in range(160):
        angle = (i * 2.399963229728653 + seed * 0.17) % (2.0 * math.pi)
        altitude = 0.08 + ((i * 0.61803398875 + seed * 0.031) % 1.0) * 1.35
        px = int((angle / (2.0 * math.pi)) * width) % width
        py = int((math.pi / 2.0 - altitude) / math.pi * height)
        if 0 <= py < height and not bool(ground[py, px]):
            radius = 1 if i % 7 else 2
            draw.ellipse((px - radius, py - radius, px + radius, py + radius),
                         fill=(220 - (i % 5) * 12, 230 - (i % 3) * 10, 245))
    buffer = io.BytesIO()
    pil.save(buffer, format="PNG")
    return buffer.getvalue()


def _image_bytes_rollout(spec: Mapping[str, Any], blockers: List[str],
                         ident: str) -> Optional[bytes]:
    try:
        from PIL import Image, ImageDraw
    except Exception:  # noqa: BLE001
        _blocker(blockers, "figure_renderer_unavailable:%s" % ident)
        return None
    poses = spec.get("poses")
    if not isinstance(poses, list) or len(poses) < 2:
        _blocker(blockers, "figure_render_spec_missing:%s:poses" % ident)
        return None
    parsed: List[Tuple[float, float, float]] = []
    for row in poses:
        if not isinstance(row, Mapping):
            _blocker(blockers, "figure_render_invalid:%s:poses" % ident)
            return None
        x = _num(row.get("x"), float("nan"), -1e6, 1e6)
        y = _num(row.get("y"), float("nan"), -1e6, 1e6)
        theta = _num(row.get("theta", row.get("heading")), 0.0, -3600.0, 3600.0)
        if x != x or y != y:
            _blocker(blockers, "figure_render_invalid:%s:poses" % ident)
            return None
        parsed.append((x, y, theta))
    max_frames = _int(spec.get("frames"), 8, 2, 16)
    if len(parsed) > max_frames:
        step = (len(parsed) - 1) / (max_frames - 1)
        parsed = [parsed[int(round(i * step))] for i in range(max_frames)]
    cols = _int(spec.get("columns"), min(4, len(parsed)), 1, 6)
    rows = (len(parsed) + cols - 1) // cols
    panel_w = _int(spec.get("panel_width"), 240, 120, 480)
    panel_h = _int(spec.get("panel_height"), 180, 90, 360)
    margin = 18
    width = cols * panel_w + (cols + 1) * margin
    height = rows * panel_h + (rows + 1) * margin
    if width * height > MAX_PIXELS:
        _blocker(blockers, "figure_render_too_large:%s" % ident)
        return None
    xs = [row[0] for row in parsed]
    ys = [row[1] for row in parsed]
    obstacles = spec.get("obstacles") if isinstance(spec.get("obstacles"), list) else []
    obs: List[Tuple[float, float, float, Tuple[int, int, int]]] = []
    for item in obstacles:
        if isinstance(item, Mapping):
            obs.append((_num(item.get("x"), 0.0, -1e6, 1e6),
                        _num(item.get("y"), 0.0, -1e6, 1e6),
                        _num(item.get("r", item.get("radius")), 0.15, 0.0, 1e6),
                        tuple(int(v) for v in _rgb(item.get("color"), [210.0, 80.0, 70.0]))))
    all_x = xs + [item[0] + item[2] for item in obs] + [item[0] - item[2] for item in obs]
    all_y = ys + [item[1] + item[2] for item in obs] + [item[1] - item[2] for item in obs]
    min_x, max_x = min(all_x), max(all_x)
    min_y, max_y = min(all_y), max(all_y)
    span = max(max_x - min_x, max_y - min_y, 1e-6)
    center_x, center_y = (min_x + max_x) / 2.0, (min_y + max_y) / 2.0
    min_x, max_x = center_x - span / 2.0, center_x + span / 2.0
    min_y, max_y = center_y - span / 2.0, center_y + span / 2.0
    pil = Image.new("RGB", (width, height), (12, 18, 30))
    draw = ImageDraw.Draw(pil)
    trail_color = tuple(int(v) for v in _rgb(spec.get("trail_color"), [70.0, 220.0, 190.0]))
    pose_color = tuple(int(v) for v in _rgb(spec.get("pose_color"), [255.0, 165.0, 55.0]))
    for index, (px, py, theta) in enumerate(parsed):
        col = index % cols
        row = index // cols
        ox = margin + col * (panel_w + margin)
        oy = margin + row * (panel_h + margin)
        draw.rectangle((ox, oy, ox + panel_w, oy + panel_h), fill=(18, 27, 44),
                       outline=(60, 85, 115), width=1)
        for gx in range(1, 5):
            draw.line((ox + gx * panel_w / 5, oy, ox + gx * panel_w / 5, oy + panel_h),
                      fill=(30, 45, 65), width=1)
        for gy in range(1, 4):
            draw.line((ox, oy + gy * panel_h / 4, ox + panel_w, oy + gy * panel_h / 4),
                      fill=(30, 45, 65), width=1)
        def to_panel(wx: float, wy: float) -> Tuple[int, int]:
            sx = ox + 6 + (wx - min_x) / max(span, 1e-6) * (panel_w - 12)
            sy = oy + panel_h - 6 - (wy - min_y) / max(span, 1e-6) * (panel_h - 12)
            return int(sx), int(sy)
        for obx, oby, obr, obcolor in obs:
            cx, cy = to_panel(obx, oby)
            radius = max(2, int(obr / max(span, 1e-6) * (panel_w - 12)))
            draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius),
                         fill=obcolor, outline=(240, 240, 240))
        points = [to_panel(x, y) for x, y in zip(xs, ys)]
        if len(points) > 1:
            draw.line(points, fill=trail_color, width=2)
        cx, cy = to_panel(px, py)
        draw.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=pose_color, outline=(255, 255, 255))
        radians = math.radians(theta)
        draw.line((cx, cy, cx + math.cos(radians) * 16, cy - math.sin(radians) * 16),
                  fill=(255, 240, 200), width=2)
        draw.text((ox + 7, oy + 6), "frame %d  x=%.2f y=%.2f" % (index + 1, px, py),
                  fill=(200, 215, 235))
    buffer = io.BytesIO()
    pil.save(buffer, format="PNG")
    return buffer.getvalue()


def generate_render(figure: Mapping[str, Any], *, task_dir: Optional[Path | str],
                    blockers: List[str], records: List[Dict[str, Any]]) -> Optional[str]:
    """Generate a deterministic PNG under ``task_dir`` and return its relative path."""
    ident = str(figure.get("id") or "figure")
    spec = figure.get("spec")
    if not isinstance(spec, Mapping):
        _blocker(blockers, "figure_render_spec_missing:%s:spec" % ident)
        return None
    if task_dir is None:
        _blocker(blockers, "figure_render_no_task_dir:%s" % ident)
        return None
    root = Path(task_dir).resolve()
    raw = str(figure.get("asset") or "").strip()
    if not raw:
        raw = "generated_figures/%s.png" % (_SAFE_NAME.sub("-", ident).strip("-") or "figure")
    candidate = Path(raw)
    if candidate.is_absolute() or any(ch in raw for ch in "{}\n\r"):
        _blocker(blockers, "figure_render_outside_task:%s" % ident)
        return None
    target = (root / candidate).resolve()
    try:
        relative = target.relative_to(root).as_posix()
    except ValueError:
        _blocker(blockers, "figure_render_outside_task:%s" % ident)
        return None
    if target.suffix.lower() != ".png":
        _blocker(blockers, "figure_render_unsupported_output:%s" % ident)
        return None
    generator = _generator_name(figure, spec)
    if generator not in GENERATORS:
        _blocker(blockers, "figure_render_unknown_generator:%s:%s" % (ident, generator))
        return None
    if generator == "scene3d":
        payload = _image_bytes_scene(spec, blockers, ident)
    elif generator == "panorama":
        payload = _image_bytes_panorama(spec, blockers, ident)
    else:
        payload = _image_bytes_rollout(spec, blockers, ident)
    if payload is None:
        return None
    digest = hashlib.sha256(payload).hexdigest()
    expected = str(figure.get("sha256") or "").strip().lower()
    if expected and expected != digest:
        _blocker(blockers, "figure_render_hash_mismatch:%s" % ident)
        return None
    try:
        atomic.atomic_write_bytes(target, payload)
    except OSError as exc:
        _blocker(blockers, "figure_render_write_failed:%s:%s" % (ident, type(exc).__name__))
        return None
    spec_digest = hashlib.sha256(json.dumps(
        {"generator": generator, "generator_version": GENERATOR_VERSION, "spec": spec},
        sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()
    records.append({
        "id": ident, "kind": "render", "generator": generator,
        "generator_version": GENERATOR_VERSION, "spec_sha256": spec_digest,
        "asset": relative, "sha256": digest, "bytes": len(payload),
        "synthetic": True,
        "source": [str(item) for item in (figure.get("source") or [])],
    })
    return relative


__all__ = ["GENERATORS", "GENERATOR_VERSION", "generate_render"]
