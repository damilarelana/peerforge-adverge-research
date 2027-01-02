#!/usr/bin/env python3
"""Fail when product code names the excluded post's benchmarks.

Absolute path:
    /opt/peerforge

`docs/BANNED_AGENTS.md` cites a practitioner's screenshot for six failure shapes.
The post's numbers (bluff rates, benchmark names, cost per run) are the post's,
are not reproduced in this repository, and no gate may read them. That was a
paragraph of prose. This script makes it a check: if any module under the product
roots names one of the post's benchmarks, the audit fails.

The numeric figures are **not** in the target list on purpose. "84.2" and
"27.1" occur in ordinary retrieval data, and a grep for a numeral is a grep for
noise. The names are the identifiers; the numbers travel with them.

    python3 scripts/benchmark_provenance_audit.py            # exit 0 when clean
    python3 scripts/benchmark_provenance_audit.py --json     # the report
    python3 scripts/benchmark_provenance_audit.py --root DIR # scan another tree

Stdlib only. No network.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from typing import Any, Dict, Iterable, Sequence

ROOT = _repo_root(1)
#: The identifiers the post uses. A gate that named one of these would be reading
#: the post as a result table rather than as a taxonomy.
TARGETS = ("AA-Omniscience", "HALVALS", "GraphWaks", "Vals Tax Agent",
           "Terminal-Bench", "SWE-bench")
#: Product code only. Docs and tests may cite the provenance; the run path may not.
ROOTS = ("adverge", "gui", "native-gui", "peerforge", "scripts")
SUFFIXES = (".py", ".js", ".css", ".html", ".json", ".jsonl", ".yaml", ".yml",
            ".toml", ".sh", ".md")
#: This file is the audit; it must name what it looks for.
EXEMPT = frozenset({"scripts/benchmark_provenance_audit.py"})


def scan(root: Path, roots: Sequence[str] = ROOTS,
         targets: Sequence[str] = TARGETS) -> Dict[str, Any]:
    """Every product file that names a target, plus what was scanned."""
    base = Path(root).resolve()
    findings = []
    scanned = 0
    for name in roots:
        folder = base / name
        if not folder.is_dir():
            findings.append({"path": name, "reason": "scan root is missing"})
            continue
        for path in sorted(folder.rglob("*")):
            if not path.is_file() or path.suffix not in SUFFIXES:
                continue
            relative = path.relative_to(base).as_posix()
            if relative in EXEMPT:
                continue
            scanned += 1
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                findings.append({"path": relative, "reason": "unreadable"})
                continue
            for target in targets:
                if target in text:
                    findings.append({"path": relative, "target": target})
    return {"ok": not findings, "scanned": scanned, "roots": list(roots),
            "targets": list(targets), "findings": findings[:50]}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = scan(Path(args.root))
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    elif report["ok"]:
        print("PASS: %d product file(s) scanned; no post benchmark is named"
              % report["scanned"])
    else:
        print("FAIL: %d finding(s) across %d scanned file(s)"
              % (len(report["findings"]), report["scanned"]))
        for row in report["findings"]:
            print("  %s  %s" % (row.get("path"), row.get("target") or row.get("reason")))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
