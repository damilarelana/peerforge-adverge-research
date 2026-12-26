#!/usr/bin/env python3
"""Validate a program/simulation artifact without executing it.

    python3 scripts/program_artifact.py validate artifacts/<id>
    python3 scripts/program_artifact.py validate artifacts/<id> --write
    python3 scripts/program_artifact.py validate artifacts/<id> --require-ready

See ``docs/PROGRAM_ARTIFACT.md``. The validator never imports or runs the
candidate; a declared metric is labelled as declared, not reproduced.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.program_artifact import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
