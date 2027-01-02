"""Release assets may include a data pack, and the docs must say so.

The `.deb` is published as a Release asset because a binary in git cannot be
removed without rewriting history. A corpus has the same property, so the
uploader accepts `--extra FILE` and refuses a file git tracks. Both halves are
pinned here: a script that quietly stopped supporting extras, or a doc that
stopped mentioning them, would leave the next session guessing.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "release_assets.sh"
DOC = ROOT / "docs" / "PUBLISHING.md"


def test_the_uploader_accepts_extras() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "--extra" in text, "release_assets.sh must accept --extra FILE"
    assert "refusing to publish a tracked file" in text, (
        "a tracked extra must be refused, not uploaded")


def test_publishing_documents_the_asset_path() -> None:
    text = DOC.read_text(encoding="utf-8")
    assert "--extra" in text, "PUBLISHING.md must document attaching an extra asset"
