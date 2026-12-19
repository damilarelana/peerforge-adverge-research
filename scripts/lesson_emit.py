#!/usr/bin/env python3
"""Emit recurrence searches for every captured lesson (SHR-05).

A capture that produces no search produces no gate. This reads the lesson ledger
and writes `lesson_searches.jsonl`, asserting two things on the way:

* a lesson with no usable search is refused with `no_recurrence_spec` — it is not
  written to the search ledger, and the refusal is counted (INV-SHR-10);
* a non-null `test` must name a test that exists; a missing node is reported and
  the run exits 1, because a gate that points at nothing is worse than none
  (INV-SHR-11).

    python3 scripts/lesson_emit.py [--lessons FILE] [--searches FILE] [--json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adverge.learning.lesson_capture import (  # noqa: E402
    LEDGER, SEARCHES, _node_exists, _read, emit_search)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lessons", default=str(LEDGER))
    parser.add_argument("--searches", default=str(SEARCHES))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    errors = []
    written = 0
    for row in _read(Path(args.lessons)):
        if str(row.get("state") or "") == "retired":
            continue
        if not isinstance(row.get("search"), dict) or not row["search"]:
            errors.append({"lesson_id": row.get("lesson_id"),
                           "code": "no_recurrence_spec"})
            continue
        test = row.get("test")
        if test and not _node_exists(str(test)):
            errors.append({"lesson_id": row.get("lesson_id"),
                           "code": "test_node_missing", "test": str(test)})
        if emit_search(row, Path(args.searches)) is not None:
            written += 1
    block = {"written": written, "errors": errors}
    if args.json:
        print(json.dumps(block, indent=2, sort_keys=True))
    else:
        print("searches emitted: %d" % written)
        for error in errors:
            print("  REFUSED %s: %s" % (error["lesson_id"], error["code"]))
    return 1 if any(e["code"] == "test_node_missing" for e in errors) else 0


if __name__ == "__main__":
    raise SystemExit(main())
