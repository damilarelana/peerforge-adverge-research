#!/usr/bin/env python3
"""Group recorded failures into classes (RES-05).

    python3 scripts/failure_triage.py --root tasks
    python3 scripts/failure_triage.py --root tasks --kind claim --json

Ten thousand identical failures are one bug. A run's failures are read from the
artefacts it wrote — `retrieval_trace.jsonl` for retrieval failures and
`verification_result.json` for claims the gate did not accept — and grouped by a
fingerprint derived only from fields the record carries.

A failure that could not be fingerprinted is counted with its reason: a failure
that could not be placed is not evidence that the failure did not happen.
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

from adverge.retrieval import fingerprints as F  # noqa: E402


def _rows(path: Path) -> list:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            document = json.loads(line)
        except ValueError:
            continue
        if isinstance(document, dict):
            rows.append(document)
    return rows


def _collect(root: Path, kind: str):
    """`(failures, task_of)` for one kind, from the task directories under root."""
    failures = []
    owner = {}
    for task in sorted(path for path in root.iterdir() if path.is_dir()):
        if kind == "trace":
            for row in F.load_trace_failures(_rows(task / "retrieval_trace.jsonl")):
                owner[id(row)] = task.name
                failures.append(row)
        else:
            try:
                document = json.loads(
                    (task / "verification_result.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for row in F.load_claim_failures(document):
                owner[id(row)] = task.name
                failures.append(row)
    return failures, (lambda row, index: owner.get(id(row), ""))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path("tasks"))
    parser.add_argument("--kind", choices=F.KINDS, default="trace")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.root.is_dir():
        print("cannot triage: %s is not a directory" % args.root)
        return 1
    failures, task_of = _collect(args.root, args.kind)
    report = F.triage(args.kind, failures, task_of)
    report["root"] = str(args.root)
    if args.json:
        print(json.dumps(report, indent=2))
    elif not report["failures"]:
        print("no %s failure recorded under %s" % (args.kind, args.root))
    else:
        print("%d %s failure(s) in %d class(es)"
              % (report["failures"], args.kind, report["classes"]))
        for group in report["groups"]:
            print("  %4d  %-46s %s"
                  % (group["count"], group["fingerprint"],
                     ",".join(group["tasks"][:2])))
        if report["unfingerprintable"]:
            print("  %d unfingerprintable: %s"
                  % (report["unfingerprintable"],
                     report["unfingerprintable_reasons"]))
    return 0 if report["failures"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
