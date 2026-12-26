#!/usr/bin/env python3
"""Generate the window's icons (PART 321 §321.1).

`tauri::generate_context!()` opens every icon named in `tauri.conf.json` at compile
time, so a missing file is a *compile* error rather than a packaging one — which is
exactly how this script came to exist. Three PNGs, written with zlib and struct
only, so the repository does not depend on ImageMagick to build.

The mark: a dark tile carrying an accent square over a lighter rule — the same
two elements the shell uses for a live panel (surface, accent, separator), at the
scale an icon is read. It is the identity of the application rather than a stand-in
for one: minimal by intent, reproducible from this file alone, and drawn from the
interface palette so the window and its icon are visibly the same product.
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

BACKGROUND = (24, 26, 32)
ACCENT = (94, 168, 255)
RULE = (140, 148, 162)


def chunk(kind: bytes, payload: bytes) -> bytes:
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))


def pixel(x: int, y: int, size: int) -> tuple:
    """Draw: inset accent square in the upper half, a rule in the lower third."""
    margin = max(2, size // 8)
    if margin <= x < size - margin and margin <= y < size // 2:
        return ACCENT
    rule_top = int(size * 0.66)
    if margin <= x < size - margin and rule_top <= y < rule_top + max(2, size // 16):
        return RULE
    return BACKGROUND


def write_png(path: Path, size: int) -> None:
    # RGBA (colour type 6), because `generate_context!()` refuses anything else:
    # "icon … is not RGBA" is a compile error, not a warning.
    rows = bytearray()
    for y in range(size):
        rows.append(0)  # filter: none
        for x in range(size):
            rows.extend(pixel(x, y, size) + (255,))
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
