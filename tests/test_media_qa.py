"""Structural media QA (B9): decode/labels/hash, never semantic truth."""
from __future__ import annotations

import sys
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.retrieval import media_qa

SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40">'
       '<title>Figure</title><text x="4" y="20">Label</text></svg>')


def test_an_svg_with_labels_is_structure_verified(tmp_path):
    path = tmp_path / "figure.svg"
    path.write_text(SVG, encoding="utf-8")
    result = media_qa.inspect_file(path, "image/svg+xml")
    assert result["ok"] is True
    assert result["status"] == media_qa.STATUS_OK
    assert result["labels_embedded"] is True
    assert result["sha256"] and len(result["sha256"]) == 64


def test_an_svg_without_labels_or_with_external_url_fails(tmp_path):
    no_labels = tmp_path / "no-labels.svg"
    no_labels.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
    assert media_qa.inspect_file(no_labels, "image/svg+xml")["ok"] is False
    external = tmp_path / "external.svg"
    external.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><text>L</text>'
        '<use href="https://example.org/x.svg"/></svg>', encoding="utf-8")
    result = media_qa.inspect_file(external, "image/svg+xml")
    assert result["ok"] is False and result["reason"] == "external_url"


def test_a_png_decodes_and_reports_dimensions(tmp_path):
    from PIL import Image
    path = tmp_path / "image.png"
    Image.new("RGB", (12, 7), (10, 20, 30)).save(path)
    result = media_qa.inspect_file(path, "image/png")
    assert result["ok"] is True
    assert (result["width"], result["height"]) == (12, 7)


def test_a_missing_file_is_a_failure_not_an_exception(tmp_path):
    result = media_qa.inspect_file(tmp_path / "missing.mp4", "video/mp4")
    assert result["ok"] is False and result["reason"] == "missing_file"
