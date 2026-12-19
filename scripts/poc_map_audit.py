#!/usr/bin/env python3
"""Check that the POC/evidence map describes the trees that exist.

`docs/POC_MAP.md` is the register for `design/specs/audits/*_refimpl/`. Nothing
derived it, so it drifted: PART 414 and PART 422 shipped evidence trees the map
did not name, and the map's version line said 9.10.15 while the tree was at
9.10.36. A register that is typed by hand and read by nobody is a claim, not a
check. This script reads the map and the tree and refuses the disagreement.

Usage:
    python3 scripts/poc_map_audit.py
    python3 scripts/poc_map_audit.py --json
    python3 scripts/poc_map_audit.py --root /some/checkout

Exit 0 means: every `part*_refimpl/` directory is named by the map, every named
tree exists and carries a runnable harness, every kind is one of H/F/M, the
map's terminal Part agrees with `docs/SPEC_TIP.md`, and no product module
imports an evidence tree.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]

KINDS = {"H", "F", "M"}
TREE_ROW = re.compile(r"^\|\s*`(design/specs/audits/[^`]+?)`\s*\|\s*([^|]+?)\s*\|")
VERSION_TERMINAL = re.compile(r"terminal PART (\d+)")
TIP_TERMINAL = re.compile(r"\|\s*terminal Part\s*\|\s*\*\*(\d+)\*\*")
HARNESS_SUFFIXES = (".py", ".js", ".mjs", ".sh")
PRODUCT_ROOTS = ("adverge", "gui", "peerforge", "native-gui")


def _safe_read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def check(root: Path) -> dict:
    findings = []
    map_path = root / "development" / "code" / "docs" / "POC_MAP.md"
    tip_path = root / "development" / "code" / "docs" / "SPEC_TIP.md"
    audits = root / "design" / "specs" / "audits"

    def fail(ident, detail):
        findings.append({"check": ident, "detail": detail})

    if not map_path.is_file():
        fail("map.present", "docs/POC_MAP.md is absent")
        return {"ok": False, "findings": findings}
    text = _safe_read(map_path)

    rows = {}
    for line in text.splitlines():
        match = TREE_ROW.match(line)
        if match:
            rel = match.group(1).rstrip("/")
            if rel.endswith("*_refimpl") or rel == "design/specs/audits":
                continue  # the prose that says "every tree under here"
            rows[rel] = match.group(2)

    dirs = set()
    if audits.is_dir():
        dirs = {path.name for path in audits.iterdir()
                if path.is_dir() and path.name.endswith("_refimpl")}

    mapped = {path.rsplit("/", 1)[-1] for path in rows}
    for name in sorted(dirs - mapped):
        fail("map.unmapped_tree",
             "design/specs/audits/%s exists but no row names it" % name)
    for name in sorted(mapped - dirs):
        fail("map.missing_tree",
             "the map names design/specs/audits/%s but the directory is absent"
             % name)

    for rel, kind in sorted(rows.items()):
        base_kind = kind.strip()[:1]
        if base_kind not in KINDS:
            fail("map.kind", "%s declares kind %r" % (rel, kind))
        tree = root / rel
        if not tree.is_dir():
            continue
        harnesses = [path for path in tree.rglob("*")
                     if path.is_file()
                     and path.name != "README.md"
                     and path.suffix in HARNESS_SUFFIXES]
        if not harnesses:
            fail("map.no_harness",
                 "%s carries no .py/.js/.mjs/.sh harness" % rel)

    declared = VERSION_TERMINAL.search(text)
    if not declared:
        fail("map.terminal", "the map does not state 'terminal PART N'")
    else:
        declared = int(declared.group(1))
        tip_text = _safe_read(tip_path)
        tip = TIP_TERMINAL.search(tip_text)
        if not tip:
            fail("map.tip", "docs/SPEC_TIP.md does not state a terminal Part")
        elif int(tip.group(1)) != declared:
            fail("map.terminal_disagrees",
                 "the map says PART %d, SPEC_TIP says PART %s"
                 % (declared, tip.group(1)))

    #: An evidence tree is executed, never imported. A product import would make
    #: a fixture part of the build, which is the one thing §1 says it is not.
    for base in PRODUCT_ROOTS:
        directory = next((candidate for candidate in
                          (root / base, root / "development" / "code" / base)
                          if candidate.is_dir()), None)
        if directory is None:
            continue
        for path in directory.rglob("*.py"):
            body = _safe_read(path)
            if ("design.specs.audits" in body or "design/specs/audits" in body) \
                    and re.search(r"^\s*(from|import)\s+design", body, re.M):
                fail("map.product_import",
                     "%s imports an evidence tree" % path.relative_to(root))

    return {"ok": not findings, "rows": len(rows), "trees": len(dirs),
            "findings": findings}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=_repo_root(1))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    report = check(args.root.resolve())
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for row in report["findings"]:
            print("FAIL %-26s %s" % (row["check"], row["detail"]))
        print("%s: %d row(s), %d tree(s), %d finding(s)"
              % ("PASS" if report["ok"] else "FAIL", report["rows"],
                 report["trees"], len(report["findings"])))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
