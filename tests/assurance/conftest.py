"""Shared fixtures for ``tests/assurance``.

Every fixture builds a throwaway artifact under pytest's ``tmp_path``; no
test reads or writes the checkout and no test needs the network or a Lean
toolchain.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture
def artifact(tmp_path):
    """Factory: build an artifact directory under ``tmp_path``.

    ``files`` maps a relative path to text (or bytes); ``toolchain``,
    ``manifest`` and ``pinned`` optionally write the corresponding pinning
    files.  Returns the artifact root.
    """

    def _build(
        files=None,
        *,
        name="artifact",
        toolchain=None,
        manifest=None,
        pinned=None,
        directories=None,
    ) -> Path:
        root = tmp_path / name
        root.mkdir(parents=True, exist_ok=True)
        for rel, content in (files or {}).items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                target.write_bytes(content)
            else:
                target.write_text(content, encoding="utf-8")
        for rel in directories or ():
            (root / rel).mkdir(parents=True, exist_ok=True)
        if toolchain is not None:
            (root / "lean-toolchain").write_text(toolchain, encoding="utf-8")
        if manifest is not None:
            (root / "lake-manifest.json").write_text(
                manifest if isinstance(manifest, str) else json.dumps(manifest),
                encoding="utf-8")
        if pinned is not None:
            (root / "pinned_dependencies.txt").write_text(
                "\n".join(pinned) + "\n", encoding="utf-8")
        return root

    return _build


CLEAN_LEAN = """import Mathlib

/-- A tiny clean theorem. -/
theorem main_thm (s : ℂ) (hs : s.re = 1 / 2) : True := by
  trivial
"""

MAIN_STATEMENT = "theorem main_thm (s : ℂ) (hs : s.re = 1 / 2) : True"
