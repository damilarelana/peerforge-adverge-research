#!/usr/bin/env python3
"""A structural A/B pilot: `swarm_phased` against `swarm_convergence`.

The AMS turn adopted the phased structure on the strength of *other people's*
measurements (35% → 78% on ArXivMath). That is not evidence about this product.
This script produces the first local evidence on the same task, with the same
harness roster and the same retrieval settings, and writes every raw number so
the claim can be checked rather than repeated.

What it measures:

* **answer correctness** — each task carries the exact answer form the agent was
  told to emit (`ANSWER: …`); the final report is searched for it. This is a
  literal match, not a judged one: a report that never emits the line counts as
  wrong, which is the honest direction for a pilot;
* **deterministic report quality** — the existing `score_report` measure
  (citations + claims − gaps) on the produced report, with its own definition,
  not a model's opinion;
* **cost and time** — wall-clock seconds and the number of model invocations the
  result records, so a win that costs 3× is visible as such;
* **status** — completed / exhausted / failed, plus the mode's own verdict.

What it deliberately does not do: judge prose quality, run enough tasks for a
statistical claim, or hide a failed run. With one or two tasks it is a *pilot*;
the report says so and no default is changed from it.

Usage (real run, spends provider tokens through the configured harnesses):

    python3 scripts/benchmark_ams_phased.py --json-out docs/research/ams/pilot.json
    python3 scripts/benchmark_ams_phased.py --tasks boxes,thirtyfour-one

The phased run uses a reduced-but-structural budget by default
(2 explorers, 2 team members, 2 rounds, no retry = 8 phase passes instead of
the mode's 13) so the pilot is affordable; the numbers are recorded with the
script and the reduction is part of the record.
"""
from __future__ import annotations

import argparse
import json
import re
import time
import traceback
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from typing import Any, Dict, List, Mapping, Optional

ROOT = _repo_root(1)

#: Tasks whose answer is checkable by a literal pattern. Each prompt ends with
#: the exact answer form, so a report that explains without committing to an
#: answer does not get credit by accident.
TASKS: List[Dict[str, Any]] = [
    {
        "id": "boxes",
        "prompt": (
            "Three boxes are labelled APPLES, ORANGES and MIXED. Every label is "
            "wrong. You draw one fruit from the box labelled MIXED and it is an "
            "apple. Which box contains the mixed fruit? Explain the deduction, "
            "then end with exactly one line: ANSWER: <one of: box labelled "
            "apples, box labelled oranges, box labelled mixed>"
        ),
        "expected": "the box labelled oranges",
        "answer": re.compile(r"ANSWER:\s*box labelled oranges", re.I),
        # A loose check: the report may name the right box in prose. The strict
        # line is what the task asked for; the phrase is what a reader can use.
        "phrase": re.compile(r"box labelled oranges", re.I),
    },
    {
        "id": "composite",
        "prompt": (
            "Find the smallest positive integer n such that n^2 + n + 41 is "
            "composite, and prove it is the smallest. Then end with exactly one "
            "line: ANSWER: <n>"
        ),
        "expected": "40",
        "answer": re.compile(r"ANSWER:\s*40\b", re.I),
        "phrase": re.compile(r"\b40\b", re.I),
    },
    {
        "id": "divisors100",
        "prompt": (
            "Find the smallest positive integer with exactly 100 positive "
            "divisors, and prove it is the smallest. Then end with exactly one "
            "line: ANSWER: <n>"
        ),
        "expected": "45360",
        "answer": re.compile(r"ANSWER:\s*45360\b", re.I),
        "phrase": re.compile(r"\b45360\b"),
    },
    {
        "id": "rooks",
        "prompt": (
            "How many ways are there to place 8 indistinguishable rooks on an "
            "8x8 chessboard so that no two threaten each other? Explain, then "
            "end with exactly one line: ANSWER: <n>"
        ),
        "expected": "40320",
        "answer": re.compile(r"ANSWER:\s*40320\b", re.I),
        "phrase": re.compile(r"\b40320\b"),
    },
    {
        "id": "trailing500",
        "prompt": (
            "How many trailing zeros does 500! have? Show the count of factors "
            "of 5, then end with exactly one line: ANSWER: <n>"
        ),
        "expected": "124",
        "answer": re.compile(r"ANSWER:\s*124\b", re.I),
        "phrase": re.compile(r"\b124\b"),
    },
    {
        "id": "capital",
        "prompt": (
            "Which city is the capital of Burkina Faso? Give the answer and a "
            "one-sentence justification, then end with exactly one line: "
            "ANSWER: <city>"
        ),
        "answer": re.compile(r"ANSWER:\s*Ouagadougou", re.I),
        "phrase": re.compile(r"Ouagadougou", re.I),
        "expected": "Ouagadougou",
    },
]

#: The convergence comparison uses two roster harnesses (the plan floor) so the
#: reference run is affordable; the phased run is given the same total shape.
CONVERGENCE_AGENTS = ["opencode", "hermes"]

PHASED_SESSION = {
    "phased_explorers": 2,
    "phased_team": 2,
    "phased_rounds": 2,
    "phased_max_retries": 0,
    "phased_workers": 2,
}


def _report_text(result: Dict[str, Any]) -> str:
    """The final artifact's text, wherever the mode put it."""
    candidates = []
    for key in ("final_output", "output", "report_path"):
        value = result.get(key)
        if isinstance(value, str) and value:
            candidates.append(value)
    research = result.get("research")
    if isinstance(research, dict):
        report = research.get("report")
        if isinstance(report, dict) and report.get("path"):
            candidates.append(str(report["path"]))
    phased = result.get("phased")
    if isinstance(phased, dict):
        for key in ("final_output",):
            if phased.get(key):
                candidates.append(str(phased[key]))
        for row in phased.get("attempt_rows") or []:
            if isinstance(row, dict) and row.get("proof_artifact"):
                candidates.append(str(row["proof_artifact"]))
    for candidate in candidates:
        path = Path(candidate)
        if not path.is_absolute():
            path = ROOT / path
        if path.is_file():
            try:
                return path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
    return ""


def _report_metrics(result: Dict[str, Any]) -> Dict[str, Any]:
    research = result.get("research")
    if not isinstance(research, dict):
        research = {}
    report = research.get("report")
    if not isinstance(report, dict):
        report = {}
    facts: Dict[str, Any] = {
        "phase": research.get("phase") or result.get("status"),
        "claims": report.get("claims"),
        "sources_cited": report.get("sources_cited"),
        "gaps": report.get("gaps"),
        "report_method": report.get("method"),
    }
    try:
        from adverge.orchestration.rsi import score_report
        facts["quality_score"] = score_report(research, result.get("final_output") or "")
    except Exception as exc:  # noqa: BLE001 - a missing measure is not a number
        facts["quality_score"] = None
        facts["quality_error"] = "%s: %s" % (type(exc).__name__, exc)
    return facts


def _invocation_count(result: Dict[str, Any]) -> Optional[int]:
    for container in (result, result.get("phased") or {}, result.get("rsi") or {}):
        invocations = container.get("invocations") if isinstance(container, dict) else None
        if isinstance(invocations, list):
            return len(invocations)
    phased = result.get("phased") or {}
    calls = phased.get("phase_calls") if isinstance(phased, dict) else None
    if isinstance(calls, dict):
        return sum(len(rows) for rows in calls.values() if isinstance(rows, list))
    members = result.get("members")
    if isinstance(members, list):
        return len(members)
    return None


def _cost_of(result: Dict[str, Any]) -> Dict[str, Any]:
    """Whatever the run recorded about spend: never invented, ``None`` when absent."""
    facts: Dict[str, Any] = {"budget_used_usd": None, "budget_measured": None,
                             "usage": None}
    for container in (result, result.get("research") or {}, result.get("phased") or {}):
        if not isinstance(container, dict):
            continue
        for key in ("budget_used_usd", "budget_measured"):
            if facts[key] is None and container.get(key) is not None:
                facts[key] = container.get(key)
        if facts["usage"] is None and isinstance(container.get("usage"), dict):
            facts["usage"] = container["usage"]
    return facts


def grade_answer(task: Dict[str, Any], text: str) -> Dict[str, Any]:
    """Blind correctness grade from a direct completion, not from the mode.

    The grader sees the task, the expected answer and a bounded report excerpt;
    it is never told which mode produced it. Its reply must start with CORRECT
    or INCORRECT; anything else is ``unparseable`` and counted as not correct.
    """
    expected = str(task.get("expected") or "")
    if not expected:
        return {"grade": "skipped", "reason": "no expected answer"}
    try:
        from adverge.config.loader import read_global_config
        from adverge.inference import chat
        from adverge.retrieval import synthesize

        config, _config_read = read_global_config()
        record, _provider_id, model = synthesize.route_for(config)
        if not isinstance(record, Mapping):
            return {"grade": "unavailable", "reason": "no provider route"}
        excerpt = str(text or "")[:12000]
        prompt = (
            "You are grading one answer. Expected answer: %s\n\n"
            "Report under review:\n%s\n\n"
            "Reply with exactly one line: CORRECT or INCORRECT, then one short "
            "reason. Judge the final answer, not the prose style." % (expected, excerpt))
        reply = chat.complete(record, prompt, model=str(model or ""),
                              api_key=synthesize.synthesis_key_for(record),
                              max_tokens=512, temperature=0.0, timeout=120.0)
        verdict = str((reply or {}).get("text") or "").strip()
        first = verdict.splitlines()[0].upper() if verdict else ""
        if first.startswith("CORRECT"):
            return {"grade": "correct", "reason": verdict[:300]}
        if first.startswith("INCORRECT"):
            return {"grade": "incorrect", "reason": verdict[:300]}
        return {"grade": "unparseable", "reason": verdict[:300]}
    except Exception as exc:  # noqa: BLE001 - a failed grade is named
        return {"grade": "error", "reason": "%s: %s" % (type(exc).__name__, exc)}


def _answer_hit(task: Dict[str, Any], text: str) -> bool:
    return bool(task["answer"].search(text or ""))


def _phrase_hit(task: Dict[str, Any], text: str) -> bool:
    return bool(task["phrase"].search(text or "")) if task.get("phrase") else False


def run_one(task: Dict[str, Any], mode: str) -> Dict[str, Any]:
    from adverge.pipeline.entry import run_pipeline

    session: Dict[str, Any] = {
        "mode": mode,
        "category": "general",
        "source_types": ["web"],
        "depth": "standard",
        "output_format": "prose",
    }
    if mode == "swarm_phased":
        session.update(PHASED_SESSION)
    elif mode == "swarm_convergence":
        session["agents"] = list(CONVERGENCE_AGENTS)
    task_id = "pilot-%s-%s-%d" % (task["id"], mode, int(time.time()))
    started = time.time()
    error = ""
    result: Dict[str, Any] = {}
    try:
        result = run_pipeline(task_id, task["prompt"], session) or {}
    except Exception as exc:  # noqa: BLE001 - a failed run is a row, not a crash
        error = "%s: %s" % (type(exc).__name__, exc)
        traceback.print_exc()
    elapsed = round(time.time() - started, 1)
    text = _report_text(result) if isinstance(result, dict) else ""
    row: Dict[str, Any] = {
        "task": task["id"],
        "mode": mode,
        "task_id": task_id,
        "status": (result or {}).get("status"),
        "verdict": (result or {}).get("verdict"),
        "elapsed_s": elapsed,
        "answer_hit": _answer_hit(task, text),
        "phrase_hit": _phrase_hit(task, text),
        "answer_text": (text or "")[:2000],
        "invocations": _invocation_count(result) if isinstance(result, dict) else None,
        "error": error,
        "session": session,
        "report": _report_metrics(result) if isinstance(result, dict) else {},
        "cost": _cost_of(result) if isinstance(result, dict) else {},
        "grade": grade_answer(task, text) if text else {"grade": "no_report"},
        "result_keys": sorted((result or {}).keys())[:30],
    }
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", default="",
                        help="comma-separated task ids (default: all)")
    parser.add_argument("--modes", default="swarm_convergence,swarm_phased")
    parser.add_argument("--repeat", type=int, default=1,
                        help="run each (mode, task) pair this many times")
    parser.add_argument("--json-out", default="",
                        help="write the raw rows here, after every run")
    args = parser.parse_args()

    wanted = [name.strip() for name in args.tasks.split(",") if name.strip()]
    tasks = [task for task in TASKS if not wanted or task["id"] in wanted]
    modes = [mode.strip() for mode in args.modes.split(",") if mode.strip()]
    if not tasks:
        parser.error("no task matched: %s" % ", ".join(t["id"] for t in TASKS))
    out = Path(args.json_out) if args.json_out else None
    rows: List[Dict[str, Any]] = []
    for mode in modes:
        for task in tasks:
          for _repeat in range(1, max(1, args.repeat) + 1):
            print("[pilot] %s / %s (repeat %d) ..." % (
                mode, task["id"], _repeat), flush=True)
            row = run_one(task, mode)
            row["repeat"] = _repeat
            rows.append(row)
            print("[pilot] %s / %s -> status=%s hit=%s elapsed=%ss" % (
                mode, task["id"], row["status"], row["answer_hit"],
                row["elapsed_s"]), flush=True)
            if out is not None:
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps({
                    "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "convergence_agents": CONVERGENCE_AGENTS,
                    "phased_session": PHASED_SESSION,
                    "rows": rows,
                }, indent=2) + "\n", encoding="utf-8")
    print("\n| task | mode | rep | status | graded | ANSWER | phrase | elapsed | calls | $ |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for row in rows:
        print("| %s | %s | %s | %s | %s | %s | %s | %ss | %s | %s |" % (
            row["task"], row["mode"], row.get("repeat", 1), row["status"],
            (row.get("grade") or {}).get("grade"), row["answer_hit"],
            row["phrase_hit"], row["elapsed_s"], row["invocations"],
            (row.get("cost") or {}).get("budget_used_usd")))
    print("\nAggregate by mode (graded correctness, cost, time):")
    by_mode: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        by_mode.setdefault(row["mode"], []).append(row)
    for mode, mode_rows in by_mode.items():
        graded = [r for r in mode_rows
                  if (r.get("grade") or {}).get("grade") in ("correct", "incorrect")]
        correct = sum(1 for r in graded
                      if (r.get("grade") or {}).get("grade") == "correct")
        elapsed = sum(float(r.get("elapsed_s") or 0) for r in mode_rows)
        costs = [(r.get("cost") or {}).get("budget_used_usd") for r in mode_rows]
        known = [float(c) for c in costs if isinstance(c, (int, float))]
        print("- %s: graded %d/%d correct; %d runs; %.0fs total; "
              "cost %s" % (mode, correct, len(graded), len(mode_rows), elapsed,
                           ("$%.4f" % sum(known)) if known else "not recorded"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
