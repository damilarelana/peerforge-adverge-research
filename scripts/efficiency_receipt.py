#!/usr/bin/env python3
"""Print (and optionally write) a quality-gated efficiency receipt.

    python3 scripts/efficiency_receipt.py tasks/<id>
    python3 scripts/efficiency_receipt.py tasks/<id> --write
    python3 scripts/efficiency_receipt.py tasks/<candidate> --baseline tasks/<baseline>

The receipt reads the task's call ledger, result and final output; it never
changes a run.  See ``docs/EFFICIENCY_GATE.md``.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.efficiency_receipt import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
