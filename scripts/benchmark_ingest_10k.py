#!/usr/bin/env python3
"""A9: 10,000 identical uploads through the real shelf path.

Runs in a temporary root and prints p50/p95, item/blob counts and bytes. It never
touches the operator's shelf.
"""
from __future__ import annotations

import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_APP_ROOT = next((parent for parent in Path(__file__).resolve().parents
                   if (parent / "adverge").is_dir()), Path(__file__).resolve().parent.parent)
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from adverge.references.curated import CuratedStore

N = 10_000
PAYLOAD = b"same bytes for the A9 benchmark"


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="a9-research-") as tmp:
        store = CuratedStore(tmp)
        path = Path(tmp) / "same.txt"
        path.write_bytes(PAYLOAD)
        latencies = []
        started = time.perf_counter()
        for _ in range(N):
            begin = time.perf_counter()
            store.add_file(path)
            latencies.append(time.perf_counter() - begin)
        elapsed = time.perf_counter() - started
        rows = store.list(include_removed=True)
        stats = store.stats()
        result = {
            "repo": "research",
            "n": N,
            "items": len(rows),
            "blobs": len(list((Path(tmp) / "blobs").glob("*"))),
            "bytes": stats.get("bytes"),
            "p50_ms": round(statistics.median(latencies) * 1000, 3),
            "p95_ms": round(sorted(latencies)[int(N * 0.95) - 1] * 1000, 3),
            "elapsed_s": round(elapsed, 3),
        }
        print(json.dumps(result, sort_keys=True))
        # A storage/time bound, not a benchmark claim: the same content must
        # stay one item and one blob, and 10,000 repeats must not degrade into
        # quadratic work. The thresholds are deliberately generous.
        return 0 if (len(rows) == 1 and result["blobs"] == 1
                     and result["p95_ms"] < 500
                     and result["elapsed_s"] < 300) else 1


if __name__ == "__main__":
    raise SystemExit(main())
