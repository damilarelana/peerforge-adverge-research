#!/usr/bin/env python3
"""Generate the window's icons (PART 321 §321.1).

`tauri::generate_context!()` opens every icon named in `tauri.conf.json` at compile
time, so a missing file is a *compile* error rather than a packaging one — which is
exactly how this script came to exist. Three PNGs, written with zlib and struct
only, so the repository does not depend on ImageMagick to build.

The mark is the split-diamond research glyph from
design/branding/icons/itupale.svg: an accent upper facet over a slate lower
facet on a transparent 128-unit grid. It is the identity of the application
rather than a stand-in for one: minimal by intent, reproducible from this file
alone, and drawn from the interface palette so the window and its icon are
visibly the same product.
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path


from adverge.paths import app_root

ROOT = app_root()  # the files these tools write live beside adverge/, not at the checkout
ICONS = ROOT / "native-gui/window/icons"

SIZES = {"32x32.png": 32, "128x128.png": 128, "icon.png": 256}

INK = (58, 69, 83)       # #3A4553
ACCENT = (107, 157, 246)  # #6B9DF6

# Split-diamond geometry in 128x128 space, matching
# design/branding/icons/itupale.svg.
SHAPES = [
    (ACCENT, [(64, 12), (112, 58), (16, 58)]),
    (INK, [(16, 70), (112, 70), (64, 116)]),
]


def chunk(kind: bytes, payload: bytes) -> bytes:
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))


def inside(x: float, y: float, points: list[tuple[int, int]]) -> bool:
    """Even-odd point-in-polygon test for straight-edged icon facets."""
    hit = False
    j = len(points) - 1
    for i in range(len(points)):
        xi, yi = points[i]
        xj, yj = points[j]
        if (yi > y) != (yj > y):
            x_cross = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_cross:
                hit = not hit
        j = i
    return hit


def pixel(x: int, y: int, size: int) -> tuple[int, int, int, int]:
    """4x4 supersampled RGBA pixel on a transparent background."""
    samples = 4
    hits = 0
    red = green = blue = 0
    for sy in range(samples):
        for sx in range(samples):
            px = (x + (sx + 0.5) / samples) * 128.0 / size
            py = (y + (sy + 0.5) / samples) * 128.0 / size
            for color, points in SHAPES:
                if inside(px, py, points):
                    red += color[0]
                    green += color[1]
                    blue += color[2]
                    hits += 1
                    break
    total = samples * samples
    if not hits:
        return (0, 0, 0, 0)
    alpha = round(255 * hits / total)
    return (
        round(red / hits),
        round(green / hits),
        round(blue / hits),
        alpha,
    )


def write_png(path: Path, size: int) -> None:
    # RGBA (colour type 6), because `generate_context!()` refuses anything else:
    # "icon … is not RGBA" is a compile error, not a warning.
    rows = bytearray()
    for y in range(size):
        rows.append(0)  # filter: none
        for x in range(size):
            rows.extend(pixel(x, y, size))
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", header)
           + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
           + chunk(b"IEND", b""))
    path.write_bytes(png)


def main() -> int:
    ICONS.mkdir(parents=True, exist_ok=True)
    for name, size in SIZES.items():
        write_png(ICONS / name, size)
        print("%s %d bytes" % (ICONS / name, (ICONS / name).stat().st_size))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
