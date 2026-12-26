#!/usr/bin/env python3
"""P6 — the long-context measurement: what spills, when, and how much.

The gate for P6 is a long-context run that reports the counters, not a promise
that a threshold exists. This script feeds a synthetic multi-turn transcript
through :class:`adverge.runner.context_spill.ContextSpill` and prints the numbers
the policy is judged on:

    python3 scripts/context_measurement.py                       # 8192 window, 200 turns
    python3 scripts/context_measurement.py --window 32768 --turns 400 --json
    python3 scripts/context_measurement.py --compare             # 0.85 vs 0.70

``--compare`` runs the same stream twice — once at INV-5133's 85% and once at the
0.70 default — and reports when the first spill fired in each. The point of the
default is that difference: at 85% the window is already past the observed
quality knee when anything moves.

The script writes nothing outside a temporary spill directory unless ``--spill
DIR`` is given, and it exits non-zero only when a spill was *blocked by
carriers* (a real finding, not a formatting problem).
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.runner import context_spill  # noqa: E402

#: One turn of the synthetic conversation, in words. ~40 words ≈ 55 tokens, so a
#: 200-turn run is a real multi-thousand-token transcript rather than a toy.
TURN_WORDS = 40


def transcript(turns: int) -> List[Dict[str, Any]]:
    """A transcript whose turns are big enough to matter and distinct enough to count."""
    words = ("the plan names the evidence, the objection and the next action; "
             "each step carries its own receipt and the ledger keeps the order. ").split()
    messages: List[Dict[str, Any]] = [{
        "role": "system",
        "content": "You are the adversarial planner. " + " ".join(words * 3),
    }]
    for index in range(turns):
        body = " ".join(words) * (TURN_WORDS * 4 // len(words))
        messages.append({
            "role": "user" if index % 2 == 0 else "assistant",
            "content": "turn %d: %s" % (index, body),
        })
    return messages


def measure(window: int, turns: int, threshold: float, block_tokens: int,
            spill_dir: str | None) -> Dict[str, Any]:
    directory = spill_dir or tempfile.mkdtemp(prefix="p6-spill-")
    return context_spill.spill_session(
        transcript(turns), window=window, threshold=threshold,
        block_tokens=block_tokens, spill_dir=directory,
        session="p6-measurement-%d" % window)


def _line(label: str, value: Any) -> str:
    return "  %-22s %s" % (label, value)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--window", type=int, default=8192,
                        help="context window in tokens (default 8192)")
    parser.add_argument("--turns", type=int, default=200,
                        help="synthetic turns to feed (default 200)")
    parser.add_argument("--threshold", type=float, default=context_spill.DEFAULT_THRESHOLD,
                        help="spill threshold as a fraction of the window (default 0.70)")
    parser.add_argument("--block-tokens", type=int,
                        default=context_spill.DEFAULT_BLOCK_TOKENS,
                        help="tokens moved per spill block (default 2048)")
    parser.add_argument("--spill", default="",
                        help="spill directory (default: a temporary directory)")
    parser.add_argument("--compare", action="store_true",
                        help="run the stream at 0.85 and 0.70 and report the difference")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)

    if args.compare:
        reports = {rate: measure(args.window, args.turns, rate,
                                 args.block_tokens, args.spill or None)
                   for rate in (0.85, context_spill.DEFAULT_THRESHOLD)}
        payload = {"window": args.window, "turns": args.turns,
                   "reports": {str(rate): report for rate, report in reports.items()}}
        if args.json:
            print(json.dumps(payload, indent=2, sort_keys=True))
            return 0
        print("P6 context spill — %d-turn transcript, window %d" % (args.turns, args.window))
        for rate in sorted(reports):
            report = reports[rate]
            print("  threshold %.2f" % rate)
            print(_line("first spill at", "%.1f%% of window" % (
                100.0 * (report["first_spill_ratio"] or 0.0))))
            print(_line("peak held", "%.1f%%" % (100.0 * report["peak_ratio"])))
            print(_line("blocks spilled", report["blocks_spilled"]))
            print(_line("tokens spilled", report["tokens_spilled"]))
            print(_line("tokens held at end", report["tokens_held"]))
        low, high = reports[context_spill.DEFAULT_THRESHOLD], reports[0.85]
        gain = (high["first_spill_ratio"] or 0.0) - (low["first_spill_ratio"] or 0.0)
        print("  headroom kept by the 0.70 default: %.1f points of the window" % (100.0 * gain))
        return 0

    report = measure(args.window, args.turns, args.threshold, args.block_tokens,
                     args.spill or None)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("P6 context spill — window %d, threshold %.2f, block %d tokens"
              % (report["window"], report["threshold"], report["block_tokens"]))
        for key in ("turns_offered", "tokens_offered", "turns_held", "tokens_held",
                    "spill_events", "blocks_spilled", "tokens_spilled",
                    "first_spill_ratio", "peak_ratio", "blocked_by_carriers",
                    "spilled_bytes", "spill_dir"):
            value = report[key]
            if key in ("first_spill_ratio", "peak_ratio") and value is not None:
                value = "%.1f%%" % (100.0 * value)
            print(_line(key, value))
    # A blocked spill is a real finding: nothing could move without dropping a
    # ref or a constraint, so the window stayed over the threshold.
    return 2 if report["blocked_by_carriers"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
