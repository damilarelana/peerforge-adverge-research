"""Resolve the checkout root from anywhere a tooling script runs.

Phase C moves developer trees under ``development/code`` while a compatibility
link keeps the historical path. A tool must not infer the repository from its own
directory depth: it walks up to the ``design/`` + ``development/`` markers and
falls back to the app root (``scripts``' parent) for an installed payload.
"""
from __future__ import annotations

from pathlib import Path


def app_root() -> Path:
    """The installed application root (the parent of ``scripts/``)."""

    return Path(__file__).resolve().parent.parent


def repo_root(start: Path | None = None) -> Path:
    """The checkout root, or :func:`app_root` when running from an install."""

    explicit = start is not None
    base = Path(start).resolve() if explicit else app_root()
    for candidate in (base, *base.parents):
        if (candidate / "design").is_dir() and (candidate / "development").is_dir():
            return candidate
    return base.parent if explicit else app_root()
