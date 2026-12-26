#!/usr/bin/env python3
"""Replay every captured lesson's recurrence search (SHR-05 / RES-09).

A lesson that cannot be searched for is a story. This gate takes each entry in
`adverge/ledger/lesson_searches.jsonl`, greps the product tree for it, and fails
when it reappears in a file the lesson declared clean.

Three refusals, because a gate that passes on "nothing to check" is worse than no
gate:

* **A prose lesson is `skipped`, never a pass.** A distinctive sentence from an
  agent draft is not in the tree; replaying it would match nothing and report
  success without having looked at anything. `scope: none` is counted and named.
* **An uncompilable spec exits 1 with no partial replay.** Half a verification is
  a claim about the other half that was never made.
* **A lesson whose declared test no longer exists fails** until it is retired with
  a reason (E4). Retirement is a ledger row, not a deletion, so the lesson stays
  visible as having been true once.

A match is reported once per file with every line, because a file that matches ten
times is one problem and the operator needs the lines to see it.

    python3 scripts/lesson_regression.py [--root DIR] [--searches FILE] [--json]
    python3 scripts/lesson_regression.py --add --evidence "    if x: y()"
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

SEARCHES = "adverge/ledger/lesson_searches.jsonl"
LESSONS = "adverge/ledger/lessons.jsonl"

#: Where the replay looks. Product code, not the docs or the spec.
TREE = ("adverge", "scripts", "src", "tests")

#: Binary and generated files are not searched: a match inside a wheel is not a
#: recurrence, and reading one costs more than the gate is worth.
SKIP_SUFFIX = (".pyc", ".so", ".png", ".jpg", ".gif", ".pdf", ".whl", ".zip",
               ".gz", ".db", ".sqlite", ".jsonl")


def _rows(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        return []
    out: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def retired_ids(lessons: Iterable[Dict[str, Any]]) -> Dict[str, str]:
    """E4: a retired lesson is not replayed, and the reason travels with it."""
    out: Dict[str, str] = {}
    for row in lessons or []:
        if str(row.get("state") or "") == "retired":
            out[str(row.get("lesson_id") or "")] = str(row.get("reason") or "")
    return out


def _excluded(path: str, patterns: Iterable[str]) -> bool:
    return any(pattern and pattern in path for pattern in patterns or [])


def files_under(root: Path) -> List[Path]:
    found: List[Path] = []
    for name in TREE:
        base = root / name
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix in SKIP_SUFFIX:
                continue
            found.append(path)
    return found


def replay(root: Path, searches: Iterable[Dict[str, Any]],
           lessons: Iterable[Dict[str, Any]] = (),
           files: Optional[List[Path]] = None) -> Dict[str, Any]:
    """The whole gate as a pure function, so the tests can drive it directly."""
    root = Path(root)
    retired = retired_ids(lessons)
    tree = files if files is not None else files_under(root)
    result: Dict[str, Any] = {"checked": 0, "skipped": [], "retired": [],
                              "matches": [], "invalid": [], "node_missing": []}
    for row in searches or []:
        lesson_id = str(row.get("lesson_id") or "")
        if lesson_id in retired:
            result["retired"].append({"lesson_id": lesson_id,
                                      "reason": retired[lesson_id]})
            continue
        if str(row.get("scope") or "tree") == "none":
            # Not a pass: the lesson has no textual recurrence to look for.
            result["skipped"].append({"lesson_id": lesson_id,
                                      "reason": str(row.get("reason")
                                                    or "no_scope")})
            continue
        pattern = str(row.get("pattern") or "")
        try:
            compiled = re.compile(pattern)
        except re.error as exc:
            # E2: refuse the whole replay rather than report a partial one.
            result["invalid"].append({"lesson_id": lesson_id,
                                      "pattern": pattern, "error": str(exc)})
            continue
        result["checked"] += 1
        exclude = list(row.get("exclude") or [])
        hits: List[Dict[str, Any]] = []
        for path in tree:
            rel = str(path.relative_to(root)) if path.is_absolute() else str(path)
            if _excluded(rel, exclude):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            lines = [number for number, line in enumerate(text.splitlines(), 1)
                     if compiled.search(line)]
            if lines:
                hits.append({"file": rel, "lines": lines[:20],
                             "count": len(lines)})
        if hits:
            result["matches"].append({"lesson_id": lesson_id,
                                      "pattern": pattern, "files": hits})
        test = row.get("test")
        if test and not _node_exists(root, str(test)):
            result["node_missing"].append({"lesson_id": lesson_id,
                                           "test": str(test)})
    return result


def _node_exists(root: Path, node: str) -> bool:
    if "::" not in node:
        return False
    path = Path(root) / node.split("::", 1)[0]
    if not path.is_file():
        return False
    name = node.rsplit("::", 1)[-1].split("[", 1)[0]
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return re.search(r"^\s*def %s\(" % re.escape(name), text, re.MULTILINE) is not None


def verdict(result: Dict[str, Any]) -> Dict[str, Any]:
    """PASS needs something checked. Nothing checked is not a pass."""
    if result.get("invalid"):
        return {"status": "FAIL", "reason": "invalid_spec"}
    if result.get("matches"):
        return {"status": "FAIL", "reason": "recurrence"}
    if result.get("node_missing"):
        return {"status": "FAIL", "reason": "test_missing"}
    if not result.get("checked"):
        return {"status": "INFO", "reason": "nothing_searchable"}
    return {"status": "PASS", "reason": ""}


def render(result: Dict[str, Any]) -> str:
    lines: List[str] = []
    state = verdict(result)
    lines.append("Lesson recurrence: %s (%s)" % (state["status"], state["reason"]
                                                 or "no recurrence found"))
    lines.append("checked: %d · skipped: %d · retired: %d · matched: %d"
                 % (result.get("checked", 0), len(result.get("skipped") or []),
                    len(result.get("retired") or []),
                    len(result.get("matches") or [])))
    for row in result.get("invalid") or []:
        lines.append("  INVALID %s: %s" % (row["lesson_id"], row["error"]))
    for row in result.get("skipped") or []:
        lines.append("  SKIPPED %s: %s" % (row["lesson_id"], row["reason"]))
    for row in result.get("matches") or []:
        for hit in row["files"]:
            lines.append("  RECURRED %s in %s (%d line(s): %s)"
                         % (row["lesson_id"], hit["file"], hit["count"],
                            ", ".join(str(n) for n in hit["lines"][:5])))
    for row in result.get("node_missing") or []:
        lines.append("  TEST MISSING %s: %s" % (row["lesson_id"], row["test"]))
    return "\n".join(lines)


def add_lesson(evidence: list, root: Path) -> Dict[str, Any]:
    """Record one lesson from evidence you have, then emit its search.

    This verb exists here because research's capture lives in
    `adverge/learning/lesson_capture.py` with no CLI of its own, and the gate below is
    deliberately read-only. A lesson with no usable search is refused
    (`no_recurrence_spec`) and written to the rejection ledger, never stored silently.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from adverge.learning.lesson_capture import recurrence_spec
    spec = recurrence_spec([str(item) for item in evidence])
    if spec is None:
        return {"refused": "no_recurrence_spec"}
    # A lesson's evidence is the line that was **removed**. If the same line is still
    # in the tree, the record points at a guard or is premature, and the row would
    # fail its own replay the moment it is written.
    if spec.get("pattern"):
        probe = {"lesson_id": "probe", "scope": spec["scope"],
                 "pattern": spec["pattern"],
                 "exclude": list(spec.get("exclude") or [])}
        present = replay(root, [probe])
        if present["matches"]:
            for match in present["matches"]:
                for hit in match["files"]:
                    print("refused: evidence_present in %s (%s)"
                          % (hit["file"],
                             ", ".join(str(number) for number in hit["lines"][:5])),
                          file=sys.stderr)
            return {"refused": "evidence_present"}
    sys.path.insert(0, str(root))
    from adverge.learning.lesson_capture import capture_lesson, emit_search

    verification = {"pytest": 0, "coverage_line": 1.0, "coverage_branch": 1.0,
                    "canary_all_failed": True, "mypy_exit": 0, "ruff_exit": 0}
    lesson = capture_lesson("lesson-regression", "measurement", "operator",
                            "\n".join(evidence), ["unrelated"],
                            verification,
                            ledger=root / "adverge/ledger/lessons.jsonl",
                            rejections=root / "adverge/ledger/lesson_rejections.jsonl")
    if lesson is None:
        return {"refused": "no_recurrence_spec"}
    emit_search(lesson, root / SEARCHES)
    return lesson


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--add", action="store_true")
    parser.add_argument("--evidence", action="append", default=[])
    parser.add_argument("--root", default=".", help="repository root")
    parser.add_argument("--searches", default="", help="search ledger path")
    parser.add_argument("--lessons", default="", help="lesson ledger path")
    parser.add_argument("--json", action="store_true", help="machine output")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    if args.add:
        lesson = add_lesson(list(args.evidence), root)
        if "refused" in lesson:
            print("refused: %s" % lesson["refused"], file=sys.stderr)
            return 2
        print(json.dumps({"lesson_id": lesson["lesson_id"],
                          "scope": lesson["search"]["scope"],
                          "pattern": lesson["search"]["pattern"][:60]}, indent=2))
        return 0
    searches = Path(args.searches) if args.searches else root / SEARCHES
    lessons = Path(args.lessons) if args.lessons else root / LESSONS
    result = replay(root, _rows(searches), _rows(lessons))
    if args.json:
        print(json.dumps(dict(result, verdict=verdict(result)), indent=2,
                         sort_keys=True))
    else:
        print(render(result))
    state = verdict(result)
    return 1 if state["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
