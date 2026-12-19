"""G10: SVG sanitization keeps shapes/SMIL and removes executable content."""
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

from adverge import svg_safety

CLEAN = ('<svg xmlns="http://www.w3.org/2000/svg"><rect width="10" height="10"/>'
         '<text x="2" y="8">Hi</text><animateTransform attributeName="transform" '
         'type="rotate" from="0" to="360" dur="1s" repeatCount="indefinite"/></svg>')


def test_clean_svg_is_unchanged_and_animation_preserved():
    result = svg_safety.sanitize(CLEAN)
    assert result["ok"] is True and result["findings"] == []
    assert "animateTransform" in result["svg"]


def test_script_foreign_object_handlers_and_external_refs_are_removed():
    dirty = ('<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)">'
             '<script>alert(2)</script>'
             '<foreignObject><div xmlns="http://www.w3.org/1999/xhtml">x</div></foreignObject>'
             '<image href="https://evil.example/x.png"/>'
             '<rect width="5" height="5" onclick="bad()"/></svg>')
    result = svg_safety.sanitize(dirty)
    assert result["ok"] is True
    for needle in ("script", "foreignObject", "onload", "onclick", "evil.example"):
        assert needle not in result["svg"], needle
    assert any("removed_tag:script" in item for item in result["findings"])
    assert any("removed_attr:href" in item for item in result["findings"])


def test_malformed_svg_is_refused():
    assert svg_safety.sanitize("<svg>")["ok"] is False
