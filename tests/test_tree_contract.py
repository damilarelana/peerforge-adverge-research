"""Phase A boundary: runtime code never reads the design tree.

The clean-up separates `design/` (design decisions/specs) from the runtime. This
test freezes the boundary before any directory is moved: production code may not
open, import or reference files under `design/`/`guidelines/` from code (comments
and docstrings are fine), the private preservation vault stays ignored, and the
packaging allowlist test exists to keep future payloads clean.
"""
from __future__ import annotations

import re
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
RUNTIME_ROOTS = ('adverge', 'peerforge', 'gui')
EXTRA_JSON = ('config/*.json',)
MARKERS = ("design/", "guidelines/")
SUFFIXES = {".py", ".js", ".ts", ".tsx", ".json", ".yaml", ".yml", ".toml"}


def _code_without_comments(path: Path) -> str:
    """Return the file with comments and Python docstrings removed."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix == ".py":
        out = []
        in_triple = None
        for line in text.splitlines():
            stripped = line.strip()
            if in_triple:
                if in_triple in stripped:
                    in_triple = None
                continue
            for quote in (chr(34) * 3, chr(39) * 3):
                if stripped.count(quote) == 1:
                    in_triple = quote
                    break
            if in_triple:
                continue
            out.append(line.split("#", 1)[0])
        return "\n".join(out)
    if path.suffix in {".js", ".ts", ".tsx"}:
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        lines = []
        for line in text.splitlines():
            lines.append(line.split("//", 1)[0])
        return "\n".join(lines)
    return text


def test_runtime_code_does_not_reference_the_design_tree():
    offenders = []
    for root_name in RUNTIME_ROOTS:
        root = (ROOT / root_name).resolve()
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix not in SUFFIXES:
                continue
            if "__pycache__" in path.parts or "node_modules" in path.parts:
                continue
            code = _code_without_comments(path)
            if any(marker in code for marker in MARKERS):
                offenders.append(path.relative_to(ROOT).as_posix())
    assert not offenders, offenders


def test_runtime_json_configs_do_not_point_at_design():
    offenders = []
    for pattern in EXTRA_JSON:
        for path in ROOT.glob(pattern):
            if path.is_file() and any(marker in path.read_text(encoding="utf-8", errors="ignore")
                                      for marker in MARKERS):
                offenders.append(path.relative_to(ROOT).as_posix())
    assert not offenders, offenders


def test_the_private_preservation_vault_stays_gitignored():
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "design/data/historical/" in ignored


def test_the_packaging_allowlist_test_exists():
    assert (ROOT / "development" / "code" / "tests" / "test_deb_payload_allowlist.py").is_file()
