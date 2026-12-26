#!/usr/bin/env python3
"""Compare a neutral run against its opposing-hypothesis twin (RES-07).

Two runs, two task directories, one delta. The comparison refuses to state a
delta when the arms searched different queries: that difference would be the
queries, not the framing (INV-RES-18).

    python3 scripts/framing_compare.py <neutral-task-dir> <opposing-task-dir> [--into DIR]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adverge.retrieval.framing import read_arm, record_pair, render  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("neutral", help="task directory of the neutral arm")
    parser.add_argument("opposing", help="task directory of the opposing arm")
    parser.add_argument("--into", default="", help="directory to record the pair in")
    args = parser.parse_args(argv)

    for label, path in (("neutral", args.neutral), ("opposing", args.opposing)):
        if read_arm(Path(path)) is None:
            print("%s arm: no %s in %s" % (label, "framing_arm.json", path),
                  file=sys.stderr)
            return 2
    target = Path(args.into) if args.into else Path(args.neutral)
    block = record_pair(target, args.neutral, args.opposing)
    print(json.dumps(block, indent=2, sort_keys=True))
    print()
    print(render(block).strip())
    return 0 if block.get("framing_delta") is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
