"""Setup notes: one text, three places, no drift.

A desktop notification is a ping. The freedesktop specification promises no
persistence and no copyable body, so the instruction sheet also ships as a
tracked Markdown file, as a Guide section, and under `/usr/share/doc`. These
tests pin all three to `scripts/setup_notes.py`.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _module():
    spec = importlib.util.spec_from_file_location(
        "setup_notes", ROOT / "scripts" / "setup_notes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def notes():
    return _module()


def test_the_text_names_where_data_goes(notes):
    text = notes.render()
    product = notes.facts()
    assert "Where your data goes" in text
    for _label, where in product["data"]:
        assert where.strip("`") in text, where
    assert "secrets.env" in text
    assert "Nothing you add is uploaded" in text


def test_the_tracked_copy_matches_the_generator(notes):
    tracked = (ROOT / "docs" / "setup-notes.md").read_text(encoding="utf-8")
    assert tracked == notes.render()


def test_the_guide_carries_the_same_section(notes):
    guide = (ROOT / "docs" / "user-guide" / "index.html").read_text(encoding="utf-8")
    assert notes.GUIDE_BEGIN in guide and notes.GUIDE_END in guide
    head, rest = guide.split(notes.GUIDE_BEGIN, 1)
    _old, tail = rest.split(notes.GUIDE_END, 1)
    assert head + notes.html_section() + tail == guide


def test_the_check_mode_is_clean(notes):
    assert notes.check() == 0


def test_the_deb_docs_are_written(notes, tmp_path):
    written = notes.write_deb_docs(tmp_path)
    names = {path.name for path in written}
    assert names == {"README.Debian", "setup-notes.txt"}
    body = (tmp_path / "setup-notes.txt").read_text(encoding="utf-8")
    assert body == notes.render()
    assert "README.Debian" in (tmp_path / "README.Debian").read_text(encoding="utf-8")


def test_the_build_ships_the_notes(notes):
    builders = [ROOT / "scripts" / "build_deb.sh", ROOT / "packaging" / "build_deb.py"]
    build = next(path for path in builders if path.exists()).read_text(encoding="utf-8")
    assert "setup_notes.py" in build, "the build must render the notes into the package"
    assert "--write-deb" in build
    assert "setup-notes.md" in build, "the payload must carry the Markdown copy"
