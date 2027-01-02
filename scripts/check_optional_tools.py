#!/usr/bin/env python3
"""Print the optional-tool matrix for this host; never installs anything."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
from pathlib import Path


def main() -> int:
    rows = {}
    for name in ("playwright", "PIL", "openpyxl"):
        rows[name] = {"importable": bool(importlib.util.find_spec(name))}
    for command in ("manim", "manimgl", "z3", "cvc5", "lean", "ffmpeg", "ffprobe"):
        path = shutil.which(command)
        rows[command] = {"path": path or None, "present": bool(path)}
    cache = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or
                 Path.home() / ".cache" / "ms-playwright")
    rows["playwright_browsers"] = {"path": str(cache), "present": cache.is_dir()}
    rows["user"] = os.environ.get("USER") or os.environ.get("LOGNAME") or ""
    print(json.dumps(rows, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
