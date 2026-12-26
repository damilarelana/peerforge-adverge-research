#!/usr/bin/env python3
"""Review refusals: which of them were wrong? (RES-03)

    python3 scripts/refusal_audit.py --root tasks
    python3 scripts/refusal_audit.py --root tasks --review <task> <refusal_id> \
        --verdict wrong --basis would_have_answered --checker operator
    python3 scripts/refusal_audit.py --root tasks --json

A refusal is a decision, and a decision can be reviewed. The register is written
by the pipeline (`adverge/retrieval/refusals.py`); the review is written here by a
person or an independent checker. The rate is `wrong / reviewed`, and it is `null`
until something has been reviewed: "nobody looked" is not "none were wrong".

Exit 0 when an audit was produced, 1 when it could not be made.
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

ROOT = _repo_root(1)
_APP_ROOT = next((parent for parent in Path(__file__).resolve().parents
                   if (parent / "adverge").is_dir()), Path(__file__).resolve().parent.parent)
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from adverge.retrieval import refusals  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path("tasks"))
    parser.add_argument("--review", nargs=2, metavar=("TASK", "REFUSAL_ID"),
                        default=None)
    parser.add_argument("--verdict", choices=("correct", "wrong"), default=None)
    parser.add_argument("--basis", choices=refusals.BASES, default=None)
    parser.add_argument("--checker", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.review:
        if not (args.verdict and args.basis and args.checker):
            print("cannot review: --verdict, --basis and --checker are required")
            return 1
        task_dir = args.root / args.review[0]
        try:
            row = refusals.adjudicate(task_dir, args.review[1], args.verdict,
                                      args.basis, args.checker)
        except refusals.RefusalError as exc:
            print("cannot review: %s" % exc)
            return 1
        print("reviewed %s as %s" % (row["refusal_id"], row["verdict"]))
        return 0

    if not args.root.is_dir():
        print("cannot audit: %s is not a directory" % args.root)
        return 1
    report = refusals.audit(sorted(path for path in args.root.iterdir()
                                   if path.is_dir()))
    report["root"] = str(args.root)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("%d refusal(s): %s" % (report["refusals"],
                                     report["by_kind"] or "none"))
        print("  reviewed=%d  unreviewed=%d  post_terminal=%d  foreign=%d"
              % (report["reviewed"], report["unreviewed"],
                 report["post_terminal"], report["foreign_ids"]))
        rate = report["false_refusal_rate"]
        print("  false_refusal_rate=%s" % ("not measured" if rate is None
                                           else "%.3f (%d of %d)"
                                           % (rate, report["wrong"],
                                              report["reviewed"])))
        for code, count in report["by_code"].items():
            print("  %-28s %d" % (code, count))
    return 0 if report["refusals"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
