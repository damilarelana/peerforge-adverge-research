"""Resolve the shared auto-provisioned workflow toolchain.

The heavy optional tools live outside the package under ``/opt/peerforge-tools``
(populated asynchronously by the package's root provision unit).  This helper
keeps the runtime lookup deterministic for both user commands and services and
never downloads anything itself.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

DEFAULT_TOOL_ROOT = Path("/opt/peerforge-tools")


def tool_root() -> Path:
    return Path(os.environ.get("PEERFORGE_TOOLS_DIR") or DEFAULT_TOOL_ROOT)


def ensure_env() -> Optional[Path]:
    """Put the shared Playwright browser path and Python package on this process."""
    root = tool_root()
    browsers = root / "playwright-browsers"
    if browsers.is_dir():
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(browsers))
    for site_packages in sorted((root / "playwright").glob("lib/python*/site-packages")):
        value = str(site_packages)
        if value not in sys.path:
            sys.path.insert(0, value)
    return root if root.is_dir() else None


def tool_path(name: str) -> str:
    """Resolve a provisioned executable, falling back to PATH."""
    import shutil

    candidate = tool_root() / name / "bin" / name
    if candidate.is_file():
        return str(candidate)
    return shutil.which(name) or ""


ensure_env()
