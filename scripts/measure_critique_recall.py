#!/usr/bin/env python3
"""Measure critique recall: do the review pattern's three critics see what one pass sees?

OPEN_GAPS §54 found the review pattern's end-to-end planted-keyword coverage
bounded by the critics, not by the synthesis gate. This script measures that
input directly: the catalogue's three critic prompts for the two dense review
tasks, three repetitions each, and the fraction of the task's planted facts that
appear in **any** critic output (plus the declared ``ITEM:`` line count).

Usage:
    python3 scripts/measure_critique_recall.py --repeat 3 \\
        --json-out docs/research/ams/2026-12-04-critique-recall.json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import time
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

_bench_spec = importlib.util.spec_from_file_location(
    "benchmark_patterns", ROOT / "development" / "code" / "scripts" / "benchmark_patterns.py")
_bench = importlib.util.module_from_spec(_bench_spec)
_bench_spec.loader.exec_module(_bench)

REVIEW_TASKS: List[Dict[str, Any]] = [
    task for task in (_bench.HARD_TASKS + _bench.HARD2_TASKS)
    if task["kind"] == "review"
]


def _critic_prompts(task: Dict[str, Any]) -> List[str]:
    from adverge.orchestration.patterns import PATTERNS

    critics = [step for step in PATTERNS["review_a_draft"].steps
               if step.id == "critics"][0]
    prompts = []
    for lens in critics.lenses:
        prompts.append("%s\n\nInput — draft:\n%s\n\nYour lens: %s" % (
            critics.task, task["input"], lens))
    return prompts


def run_one(task: Dict[str, Any]) -> Dict[str, Any]:
    started = time.time()
    texts: List[str] = []
    error = ""
    for prompt in _critic_prompts(task):
        try:
            texts.append(_bench._complete(
                prompt, system="You are one critic in a three-angle review."))
        except Exception as exc:  # noqa: BLE001 - a failed critic is a result
            error = "%s: %s" % (type(exc).__name__, exc)
    union = "\n\n".join(texts)
    items = re.findall(r"(?im)^\s*ITEM\s*:\s*(.+)$", union)
    coverage = _bench.coverage(task, union)
    row = {"task": task["id"], "critic_calls": len(texts),
           "item_lines": len(items),
           "coverage": coverage,
           "elapsed_s": round(time.time() - started, 1), "error": error,
           "head": union[:1200]}
    print("[critique] %s -> coverage %d/%d, ITEM lines %d, %ss" % (
        task["id"], coverage["passed"], coverage["total"], len(items),
        row["elapsed_s"]), flush=True)
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--json-out", default="")
    args = parser.parse_args()
    out = Path(args.json_out) if args.json_out else None
    rows: List[Dict[str, Any]] = []
    for task in REVIEW_TASKS:
        for repeat in range(1, max(1, args.repeat) + 1):
            row = run_one(task)
            row["repeat"] = repeat
            rows.append(row)
            if out is not None:
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps({"rows": rows}, indent=2) + "\n",
                               encoding="utf-8")
    print("\n| task | rep | planted facts found by any critic | ITEM lines |")
    print("|---|---|---|---|")
    for row in rows:
        print("| %s | %s | %d/%d | %d |" % (
            row["task"], row["repeat"], row["coverage"]["passed"],
            row["coverage"]["total"], row["item_lines"]))
    if rows:
        mean = sum(row["coverage"]["coverage"] for row in rows) / len(rows)
        print("\nMean critique recall: %.3f over %d runs" % (mean, len(rows)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
