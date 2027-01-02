#!/usr/bin/env python3
"""Re-score saved pattern-benchmark outputs with the paraphrase-tolerant rubric.

The keyword benchmark measured exact wording; §61/§65 found that the review
pattern's misses were partly phrasing, not substance. This script applies the
rubric in `benchmark_patterns.RUBRIC` to the **already stored** outputs (no
provider calls), and prints both measures side by side so the difference between
"the fact is absent" and "the fact is worded differently" is visible.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from typing import Any, Dict, List

ROOT = _repo_root(1)
BENCH_PATH = ROOT / "development" / "code" / "scripts" / "benchmark_patterns.py"

_spec = importlib.util.spec_from_file_location("benchmark_patterns", BENCH_PATH)
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)  # type: ignore[union-attr]

TASKS = {task["id"]: task
         for task in (bench.REVIEW_TASKS + bench.MINUTES_TASKS + bench.HARD_TASKS
                      + bench.HARD2_TASKS + bench.IMAGE_TASKS + bench.STORY_TASKS)}


def score_file(path: Path) -> List[Dict[str, Any]]:
    try:
        rows = json.loads(path.read_text(encoding="utf-8")).get("rows") or []
    except (OSError, ValueError):
        return []
    scored = []
    for row in rows:
        task = TASKS.get(str(row.get("task") or ""))
        if task is None:
            continue
        text = (row.get("run") or {}).get("text") or ""
        if not row.get("strategy") or not text.strip():
            continue
        keyword = bench.coverage(task, text)
        rubric = bench.rubric_coverage(task, text)
        if rubric["total"] == 0:
            # A task with no rubric phrases (media, story, some basic minutes)
            # is not "uncovered" — it is out of this measure's scope.
            continue
        scored.append({
            "file": path.name, "task": task["id"],
            "strategy": row.get("strategy"), "repeat": row.get("repeat", 1),
            "status": (row.get("run") or {}).get("status"),
            "keyword": keyword["coverage"], "rubric": rubric["coverage"],
            "keyword_passed": keyword["passed"], "rubric_passed": rubric["passed"],
            "total": rubric["total"],
        })
    return scored


def summarise(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    groups: Dict[tuple, List[Dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault((row["file"], row["strategy"]), []).append(row)
    for (name, strategy), subset in sorted(
            groups.items(), key=lambda item: (str(item[0][0]), str(item[0][1]))):
        out.append({
            "file": name, "strategy": strategy, "runs": len(subset),
            "keyword_mean": round(sum(r["keyword"] for r in subset) / len(subset), 3),
            "rubric_mean": round(sum(r["rubric"] for r in subset) / len(subset), 3),
        })
    return out


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--glob", default="2026-12-04-*.json")
    parser.add_argument("--json-out", default="")
    args = parser.parse_args(argv)
    paths = sorted((ROOT / "development" / "code" / "docs" / "research" / "ams").glob(args.glob))
    rows: List[Dict[str, Any]] = []
    for path in paths:
        rows.extend(score_file(path))
    summary = summarise(rows)
    print("\n| file | strategy | runs | keyword | rubric |")
    print("|---|---|---|---|---|")
    for row in summary:
        print("| %s | %s | %d | %.3f | %.3f |" % (
            row["file"], row["strategy"], row["runs"],
            row["keyword_mean"], row["rubric_mean"]))
    payload = {"rows": rows, "summary": summary}
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print("\nwrote %s" % out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
