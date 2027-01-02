#!/usr/bin/env python3
"""Generate a Pandoc-free man page from the shipped feature ledger.

The source is ``docs/user-guide/features.json``: the same rows the reference
shows. No network, no Pandoc, no model. ``sources.json`` names the man page
(``man.name``) and its section (default 1).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from typing import Any, Dict, Optional

ROOT = _repo_root(1)
GUIDE = ROOT / "development" / "code" / "docs" / "user-guide"
FEATURES = GUIDE / "features.json"
CONFIG = GUIDE / "sources.json"


def _config() -> Dict[str, Any]:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def _escape(text: Any) -> str:
    value = str(text or "")
    value = value.replace("\\", "\\\\").replace("-", "\\-")
    return re.sub(r"\s+", " ", value).strip()


def _version() -> str:
    for name in ("VERSION",):
        path = ROOT / name
        if path.is_file() and path.read_text(encoding="utf-8").strip():
            return path.read_text(encoding="utf-8").strip()
    pyproject = ROOT / "pyproject.toml"
    if pyproject.is_file():
        m = re.search(r'^version\s*=\s*"([^"]+)"', pyproject.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1)
    return ""


def render() -> str:
    cfg = _config()
    man = cfg.get("man") or {}
    name = str(man.get("name") or cfg.get("repo", "guide")).replace(" ", "-")
    section = str(man.get("section") or "1")
    features = json.loads(FEATURES.read_text(encoding="utf-8"))
    title = features.get("title", name)
    rows = features.get("features", [])
    lines = [
        '.TH "%s" "%s" "%s" "%s" "User Commands"' % (
            name.upper(), section,
            dt.date.fromtimestamp(FEATURES.stat().st_mtime).isoformat(),
            _escape(_version())),
        ".SH NAME",
        "%s \\- %s" % (_escape(name), _escape(title)),
        ".SH DESCRIPTION",
        "Generated from the shipped feature ledger. Every entry names its source file.",
        ".SH COMMANDS AND SURFACES",
    ]
    groups = {}
    for row in rows:
        groups.setdefault(str(row.get("kind") or "other"), []).append(row)
    for kind in ("cli", "api", "ui", "mode", "capability", "guide"):
        items = groups.get(kind, [])
        if not items:
            continue
        lines += [".SS %s" % kind.upper()]
        for row in items:
            lines += [".TP", ".B %s" % _escape(row.get("name")),
                      "%s (source: %s)" % (_escape(row.get("detail") or ""),
                                           _escape(row.get("source")))]
    lines += [".SH FILES",
              "%s/docs/user-guide/REFERENCE.md" % _escape(ROOT.name),
              "%s/docs/user-guide/user-guide.pdf" % _escape(ROOT.name),
              ".SH SEE ALSO",
              "The application's Guide menu, and the installed docs/user-guide tree."]
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    cfg = _config()
    man = cfg.get("man") or {}
    name = str(man.get("name") or cfg.get("repo", "guide")).replace(" ", "-")
    out = GUIDE / ("%s.%s" % (name, man.get("section") or "1"))
    expected = render()
    if args.check:
        if not out.is_file() or out.read_text(encoding="utf-8") != expected:
            print("FAIL drifted man page: %s" % out.relative_to(ROOT))
            return 1
        return 0
    out.write_text(expected, encoding="utf-8")
    print("wrote %s" % out.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
